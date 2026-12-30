"""Operator profiles for the local product UI and worker."""

import json
import os
import re
from ipaddress import ip_address
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from app.config import TargetProfile
from app.engine.preflight import check, origin, probe_path
from app.storage import redact
from app.storage.locking import ProcessLock

IDENTIFIER = r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$"


class ProfileDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    base_url: str = Field(min_length=1, max_length=2048)
    probe_path: str = Field(default="/health", max_length=2048)
    allowed_ips: list[str] = Field(default_factory=list, max_length=32)
    allow_writes: bool = False
    auth_probe_path: str | None = Field(default=None, max_length=2048)
    bearer_token: SecretStr | None = None
    clear_auth: bool = False


class ProfileCreate(ProfileDraft):
    name: str = Field(pattern=IDENTIFIER)


class ProfileProbe(ProfileDraft):
    existing_name: str | None = Field(default=None, pattern=IDENTIFIER)


class ProfileStore:
    def __init__(self, directory):
        self.directory = Path(directory)

    def names(self):
        return [
            path.stem
            for path in sorted(self.directory.glob("*.json"))
            if re.fullmatch(IDENTIFIER, path.stem)
        ]

    def _path(self, name):
        if not re.fullmatch(IDENTIFIER, name):
            raise ValueError("Tên profile chỉ gồm chữ, số, dấu gạch ngang hoặc gạch dưới.")
        return self.directory / f"{name}.json"

    def read(self, name):
        path = self._path(name)
        if not path.is_file():
            raise KeyError(name)
        document = json.loads(path.read_text(encoding="utf-8"))
        token = document.pop("bearer_token", None)
        profile = TargetProfile.model_validate(document)
        if origin(profile.base_url) not in {origin(url) for url in profile.allowed_origins}:
            raise ValueError("URL của môi trường nằm ngoài allowlist")
        if redact(profile.fixtures) != profile.fixtures:
            raise ValueError("Dùng cấu hình xác thực cho credential thay vì đặt trong fixture")
        return profile, token

    @staticmethod
    def summary(name, profile, token):
        return {
            "name": name,
            "base_url": profile.base_url,
            "probe_path": profile.probe_path,
            "allowed_ips": profile.allowed_ips,
            "allow_writes": profile.allow_writes,
            "auth_probe_path": profile.auth_probe_path,
            "auth_mode": "bearer" if token else "worker-env" if profile.auth_env else "none",
            "fixtures": profile.fixtures,
        }

    def detail(self, name):
        return self.summary(name, *self.read(name))

    def _prepare(self, draft, existing_name):
        previous, token = self.read(existing_name) if existing_name else (None, None)
        config = previous.model_dump(mode="json") if previous else {}
        base = draft.base_url.rstrip("/")
        _, host, _ = origin(base)
        health = probe_path(draft.probe_path)
        auth_path = probe_path(draft.auth_probe_path) if draft.auth_probe_path else None
        ips = [str(ip_address(ip)) for ip in draft.allowed_ips]
        if not ips:
            if host == "localhost":
                ips = ["127.0.0.1", "::1"]
            else:
                try:
                    ips = [str(ip_address(host))]
                except ValueError:
                    raise ValueError("Nhập IP được phép khi Base URL dùng tên miền.") from None
        auth_env = config.get("auth_env")
        submitted = draft.bearer_token.get_secret_value().strip() if draft.bearer_token else ""
        if submitted:
            submitted = re.sub(r"^Bearer +", "", submitted, flags=re.IGNORECASE)
            if len(submitted) > 4096 or not re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", submitted):
                raise ValueError("Bearer token có định dạng không hợp lệ.")
            token, auth_env = submitted, None
        elif draft.clear_auth:
            token, auth_env = None, None
        elif (
            previous
            and (token or auth_env)
            and (origin(base) != origin(previous.base_url) or set(ips) != set(previous.allowed_ips))
        ):
            raise ValueError("Khi đổi máy chủ hoặc IP, hãy nhập token mới hoặc xóa xác thực cũ.")
        if auth_path and not (token or auth_env):
            if not draft.clear_auth:
                raise ValueError("Nhập Bearer token để kiểm tra đường dẫn xác thực.")
            auth_path = None
        parsed = urlsplit(base)
        config.update(
            base_url=base,
            allowed_origins=[f"{parsed.scheme}://{parsed.netloc}"],
            allowed_ips=ips,
            probe_path=health,
            allow_writes=draft.allow_writes,
            auth_probe_path=auth_path,
            auth_env=auth_env,
            auth_required=bool(auth_path and (token or auth_env)),
        )
        return TargetProfile.model_validate(config), token

    def save(self, name, draft, *, create):
        path = self._path(name)
        with ProcessLock(self.directory / ".profiles.lock"):
            if create and path.exists():
                raise ValueError("Tên profile đã tồn tại.")
            profile, token = self._prepare(draft, None if create else name)
            document = profile.model_dump(mode="json")
            if token:
                document["bearer_token"] = token
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.directory, delete=False
            ) as temporary:
                temporary_path = Path(temporary.name)
                try:
                    json.dump(document, temporary, ensure_ascii=False, indent=2)
                    temporary.write("\n")
                    temporary.close()
                    temporary_path.replace(path)
                finally:
                    temporary_path.unlink(missing_ok=True)
        return self.summary(name, profile, token)

    def probe(self, draft):
        profile, token = self._prepare(draft, draft.existing_name)
        health_profile = profile.model_copy(
            update={"auth_probe_path": None, "auth_required": False}
        )
        health = check(health_profile, authorization="").model_dump(mode="json")
        if not health["ready"] or not profile.auth_probe_path:
            return health
        authorization = f"Bearer {token}" if token else None
        auth = check(profile, authorization=authorization)
        return {
            **health,
            "auth": auth.auth,
            "auth_status_code": auth.status_code,
            "ready": auth.ready,
            "issues": auth.issues,
        }

    def authorization(self, name, profile, managed_bearer):
        if managed_bearer:
            try:
                saved, token = self.read(name)
            except (KeyError, ValueError, OSError):
                return ""
            if (
                token
                and origin(saved.base_url) == origin(profile.base_url)
                and (set(saved.allowed_ips) == set(profile.allowed_ips))
            ):
                return f"Bearer {token}"
            return ""
        return os.getenv(profile.auth_env, "") if profile.auth_env else ""
