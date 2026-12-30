import React, { useEffect, useRef, useState } from "react";
import { api } from "../api/client";

const environmentsPath = "/testing/environments";

function ProfileForm({ profile, onSaved }) {
  const [name, setName] = useState(profile?.name ?? "");
  const [baseUrl, setBaseUrl] = useState(profile?.base_url ?? "");
  const [health, setHealth] = useState(profile?.probe_path ?? "/health");
  const [ips, setIps] = useState(profile?.allowed_ips.join(", ") ?? "");
  const [writes, setWrites] = useState(profile?.allow_writes ?? false);
  const [authHealth, setAuthHealth] = useState(profile?.auth_probe_path ?? "");
  const [token, setToken] = useState("");
  const [clearAuth, setClearAuth] = useState(false);
  const [probe, setProbe] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function update(setValue, value) {
    setValue(value);
    setProbe(null);
    setError("");
  }

  async function submit(testing) {
    setBusy(true);
    setError("");
    setProbe(null);
    const draft = {
      base_url: baseUrl.trim(),
      probe_path: health.trim(),
      allowed_ips: ips.split(/[\s,]+/).filter(Boolean),
      allow_writes: writes,
      auth_probe_path: authHealth.trim() || null,
      bearer_token: token.trim() || null,
      clear_auth: clearAuth,
    };
    try {
      if (testing) {
        setProbe(await api(environmentsPath + "/test", {
          method: "POST",
          body: JSON.stringify({ ...draft, existing_name: profile?.name ?? null }),
        }));
        return;
      }
      const saved = await api(profile ? `${environmentsPath}/${encodeURIComponent(profile.name)}` : environmentsPath, {
        method: profile ? "PUT" : "POST",
        body: JSON.stringify(profile ? draft : { ...draft, name }),
      });
      setToken("");
      setClearAuth(false);
      onSaved(saved);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="profile-form" onSubmit={(event) => { event.preventDefault(); submit(false); }}>
      <fieldset disabled={busy}>
        <label>
          Tên profile
          <input value={name} onChange={(event) => setName(event.target.value)} readOnly={!!profile}
            required maxLength={64} pattern="[a-zA-Z0-9][a-zA-Z0-9_\-]{0,63}" placeholder="qairline-local" />
        </label>
        <label>
          Base URL
          <input type="url" value={baseUrl} onChange={(event) => update(setBaseUrl, event.target.value)}
            required placeholder="http://127.0.0.1:5000" />
        </label>
        <label>
          Đường dẫn kiểm tra kết nối
          <input value={health} onChange={(event) => update(setHealth, event.target.value)}
            required placeholder="/health" />
        </label>
        <label>
          IP được phép
          <input value={ips} onChange={(event) => update(setIps, event.target.value)} placeholder="127.0.0.1" />
        </label>
        <p className="field-hint">Tự điền theo Base URL khi dùng địa chỉ IP hoặc localhost. Với tên miền khác, phân cách các IP bằng dấu phẩy.</p>
        <label className="check-option">
          <input type="checkbox" checked={writes} onChange={(event) => setWrites(event.target.checked)} />
          Cho phép request ghi dữ liệu
        </label>
        <label>
          Bearer token
          <input
            type="password" autoComplete="new-password" disabled={clearAuth} value={token}
            onChange={(event) => update(setToken, event.target.value)}
            placeholder={profile?.auth_mode === "bearer" ? "Giữ nguyên token đã lưu" : "Nhập token nếu API cần xác thực"}
          />
        </label>
        {profile?.auth_mode === "worker-env" && <p className="field-hint">Profile đang lấy xác thực từ biến môi trường của worker.</p>}
        {profile?.auth_mode && profile.auth_mode !== "none" && (
          <label className="check-option">
            <input type="checkbox" checked={clearAuth} onChange={(event) => {
              setToken("");
              update(setClearAuth, event.target.checked);
            }} />
            Xóa cấu hình xác thực hiện có
          </label>
        )}
        <label>
          Đường dẫn kiểm tra xác thực (tùy chọn)
          <input value={authHealth} onChange={(event) => update(setAuthHealth, event.target.value)} placeholder="/api/me" />
        </label>
        <div className="actions">
          <button type="button" onClick={() => submit(true)}>Kiểm tra kết nối</button>
          <button type="submit" className="primary workflow-action">Lưu profile</button>
        </div>
      </fieldset>
      {busy && <p role="status">Đang xử lý profile…</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {probe && (
        <div role="status">
          <p>
            {probe.ready ? "Kết nối thành công" : "Kiểm tra kết nối thất bại"}
            {probe.status_code != null && ` · HTTP ${probe.status_code}`}
            {probe.auth_status_code != null && ` · Auth HTTP ${probe.auth_status_code}`}
            {probe.auth === "verified" && " · Đã xác minh auth"}
          </p>
          {!!probe.issues.length && <ul>{probe.issues.map((issue) => <li key={issue}>{issue}</li>)}</ul>}
        </div>
      )}
    </form>
  );
}

export default function EnvironmentProfiles({ onClose, onSaved }) {
  const dialog = useRef(null);
  const [names, setNames] = useState(null);
  const [selected, setSelected] = useState("");
  const [profile, setProfile] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => { dialog.current.showModal(); }, []);

  useEffect(() => {
    const controller = new AbortController();
    api(environmentsPath, { signal: controller.signal })
      .then((available) => {
        if (!controller.signal.aborted) setNames((previous) => [...new Set([...(previous ?? []), ...available])].sort());
      })
      .catch((err) => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!selected || profile?.name === selected) return;
    const controller = new AbortController();
    api(`${environmentsPath}/${encodeURIComponent(selected)}`, { signal: controller.signal })
      .then((loaded) => { if (!controller.signal.aborted) setProfile(loaded); })
      .catch((err) => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [selected, profile?.name]);

  function save(updated) {
    setNames((previous) => [...new Set([...(previous ?? []), updated.name])].sort());
    setProfile(updated);
    setSelected(updated.name);
    setNotice(`Đã lưu profile ${updated.name}.`);
    onSaved();
  }

  return (
    <dialog className="profile-dialog panel" ref={dialog} onClose={onClose} aria-labelledby="environment-title">
      <div className="workflow-heading">
        <h2 id="environment-title">Cấu hình môi trường</h2>
        <button type="button" onClick={() => dialog.current.close()}>Đóng</button>
      </div>
      <label>
        Profile cần cấu hình
        <select value={selected} onChange={(event) => {
          setError("");
          setNotice("");
          setSelected(event.target.value);
        }}>
          <option value="">Tạo profile mới</option>
          {names?.map((name) => <option key={name}>{name}</option>)}
        </select>
      </label>
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert" className="error">{error}</p>}
      {selected && profile?.name !== selected ? (
        !error && <p role="status">Đang tải profile…</p>
      ) : (
        <ProfileForm key={selected} profile={selected ? profile : null} onSaved={save} />
      )}
    </dialog>
  );
}
