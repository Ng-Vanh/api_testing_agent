"""Tentative producer/consumer edges from spec names; no business guard is inferred as truth."""

import re


def dependency_edges(endpoints, configured=None):
    producers = {}
    for endpoint in endpoints:
        match = re.match(r"create(.+)", endpoint.operation_id, re.IGNORECASE)
        if match:
            key = match[1].lower().rstrip("s")
            producers[key] = endpoint
    edges = []
    for endpoint in endpoints:
        body = endpoint.request_body or {}
        schema = body.get("content", {}).get("application/json", {}).get("schema", {})
        for name in schema.get("properties", {}):
            key = re.sub(r"_?ids?$", "", name, flags=re.IGNORECASE).lower().rstrip("s")
            if key == name.lower() or key not in producers:
                continue
            producer = producers[key]
            edges.append(
                {
                    "producer": producer.operation_id,
                    "consumer": endpoint.operation_id,
                    "target": "body." + name,
                    "source": "heuristic",
                    "confidence": 0.5,
                    "provenance": [producer.provenance, endpoint.provenance],
                    "note": "Candidate binding; verify with fixture or captured response before use",
                }
            )
    return edges + (configured or [])
