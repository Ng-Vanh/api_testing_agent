import copy
import os
from urllib.parse import quote

from app.contracts import ConcreteRequest


def request_for(step, endpoint, profile, registry):
    template = registry.render(copy.deepcopy(step.request_template))
    if set(template) - {"path", "query", "headers", "body"}:
        raise ValueError("Request template may contain path/query/headers/body only")
    for destination, source in step.bindings.items():
        keys = destination.split(".")
        if keys[0] not in {"path", "query", "headers", "body"}:
            raise ValueError("Invalid binding destination")
        if len(keys) == 1:
            template[keys[0]] = registry.resolve(source)
        else:
            node = template
            for key in keys[:-1]:
                node = node.setdefault(key, {})
            node[keys[-1]] = registry.resolve(source)
    path = endpoint.path
    for key, value in template.get("path", {}).items():
        path = path.replace("{" + key + "}", quote(str(value), safe=""))
    if "{" in path:
        raise ValueError("Path parameter is unresolved")
    headers = {"Accept": "application/json", **template.get("headers", {})}
    if profile.auth_env:
        secret = os.getenv(profile.auth_env)
        if secret:
            headers["Authorization"] = secret
    return ConcreteRequest(
        method=endpoint.method,
        url=profile.base_url.rstrip("/") + path,
        query=template.get("query", {}),
        body=template.get("body"),
        headers=headers,
    )
