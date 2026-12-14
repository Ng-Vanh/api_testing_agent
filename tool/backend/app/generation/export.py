import csv
import io
import json
from urllib.parse import quote

from app.generation.review import postman_tests


def csv_text(cases):
    buf = io.StringIO()
    fields = [
        "case_id",
        "method",
        "path",
        "intent",
        "objective",
        "request",
        "variables",
        "expected",
        "readiness",
        "warnings",
        "source",
    ]
    writer = csv.writer(buf)
    writer.writerow(fields)
    for c in cases:
        cells = [
            c[f] if isinstance(c[f], str) else json.dumps(c[f], ensure_ascii=False) for f in fields
        ]
        writer.writerow(
            [
                "'" + v
                if v.lstrip().startswith(("=", "+", "-", "@")) or v.startswith(("\t", "\r", "\n"))
                else v
                for v in cells
            ]
        )
    return buf.getvalue()


def auth_parameters(case):
    """Choose the first fully representable security alternative, preserving AND groups."""
    for alternative in case["security"] or [{}]:
        params = []
        for name in alternative:
            scheme = case.get("security_schemes", {}).get(name, {})
            variable = "auth_" + name
            if scheme.get("type") == "http" and scheme.get("scheme", "").lower() == "bearer":
                params.append(("header", "Authorization", "Bearer {{" + variable + "}}", variable))
            elif scheme.get("type") == "apiKey" and scheme.get("in") in ("header", "query"):
                params.append((scheme["in"], scheme["name"], "{{" + variable + "}}", variable))
            else:
                break
        else:
            return params
    return None


def scalar(value):
    return json.dumps(value) if isinstance(value, bool) or value is None else str(value)


def collection(suite):
    items = []
    omitted = []
    variables = {"baseUrl"}
    for c in suite["cases"]:
        auth = auth_parameters(c)
        if c["readiness"] == "unsupported" or auth is None:
            omitted.append(c["case_id"])
            continue
        req = c["request"]
        path = c["path"]
        for k, v in req.get("path", {}).items():
            rendered = str(v) if k in c["variables"] else quote(scalar(v), safe="")
            path = path.replace("{" + k + "}", rendered)
        variables.update(c["variables"])
        query = [{"key": k, "value": scalar(v)} for k, v in req.get("query", {}).items()]
        headers = [{"key": k, "value": scalar(v)} for k, v in req.get("headers", {}).items()]
        for location, name, value, variable in auth:
            (headers if location == "header" else query).append({"key": name, "value": value})
            variables.add(variable)
        url = {
            "raw": "{{baseUrl}}" + path,
            "host": ["{{baseUrl}}"],
            "path": path.strip("/").split("/"),
            "query": query,
        }
        request = {
            "method": c["method"],
            "url": url,
            "header": headers,
            "description": json.dumps(c["expected"], ensure_ascii=False),
        }
        if "body" in req:
            body = json.dumps(req["body"], ensure_ascii=False)
            for k, kind in c["variables"].items():
                if kind == "integer":
                    body = body.replace(json.dumps("{{" + k + "}}"), "{{" + k + "}}")
            request["body"] = {"mode": "raw", "raw": body}
            headers.append({"key": "Content-Type", "value": "application/json"})
        needed = json.dumps(["baseUrl", *c["variables"], *(v for _, _, _, v in auth)])
        review = c.get("review", {})
        if review.get("review_status") == "approved":
            request["description"] = json.dumps(review, ensure_ascii=False)
        items.append(
            {
                "name": c["case_id"] + " " + c["objective"],
                "request": request,
                "event": [
                    {
                        "listen": "prerequest",
                        "script": {
                            "type": "text/javascript",
                            "exec": [
                                "if ("
                                + needed
                                + ".some(k => !String(pm.variables.get(k) ?? '').trim())) pm.execution.skipRequest();"
                            ],
                        },
                    }
                ],
            }
        )
        if review.get("review_status") == "approved":
            items[-1]["event"].append(
                {
                    "listen": "test",
                    "script": {
                        "type": "text/javascript",
                        "exec": postman_tests(review["assertions"]),
                    },
                }
            )
    return {
        "info": {
            "name": "OpenAPI " + suite["id"],
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
            "description": "Cases requiring manual setup or unsupported serialization: "
            + ", ".join(omitted),
        },
        "variable": [{"key": k, "value": ""} for k in sorted(variables)],
        "item": items,
    }
