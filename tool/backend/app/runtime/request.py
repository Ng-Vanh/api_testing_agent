"""Turn validated request data into the single HTTP request that will be sent."""

from urllib.parse import quote

from app.contracts import ConcreteRequest
from app.generation.export import scalar


def concrete_request(
    *, method, path, request, base_url, security=(), security_schemes=None, authorization=""
):
    if not path.startswith("/") or path.startswith("//") or any(c in path for c in "\r\n?#"):
        raise ValueError("Invalid operation path")
    for name, value in request.get("path", {}).items():
        rendered = scalar(value)
        if rendered in ("", ".", ".."):
            raise ValueError("Path parameter must be a resource segment")
        path = path.replace("{" + name + "}", quote(rendered, safe=""))
    if "{" in path or "}" in path:
        raise ValueError("Unresolved path parameter")
    if "body" in request and request["body"] is None:
        raise ValueError("Explicit null request body is outside the executor's scope")
    headers = {key: scalar(value) for key, value in request.get("headers", {}).items()}
    if security and {} not in security:
        schemes = security_schemes or {}
        bearer = any(
            len(group) == 1
            and all(schemes.get(name, {}).get("scheme", "").lower() == "bearer" for name in group)
            for group in security
        )
        if not bearer or not authorization.lower().startswith("bearer "):
            raise ValueError("Ca này cần Bearer token đã cấu hình trong profile")
        headers = {key: value for key, value in headers.items() if key.lower() != "authorization"}
        headers["Authorization"] = authorization
    return ConcreteRequest(
        method=method,
        url=base_url.rstrip("/") + path,
        headers=headers,
        query={key: scalar(value) for key, value in request.get("query", {}).items()},
        body=request.get("body"),
    )
