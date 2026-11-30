import copy
import hashlib
import json
from pathlib import Path


def approved(oracle):
    return bool(
        oracle.get("review") == "approved"
        and oracle.get("approved_by")
        and oracle.get("approved_at")
        and oracle.get("verification_evidence")
    )


def definition_digest(item, operation):
    document = copy.deepcopy(item)
    document.pop("readiness", None)
    for name in (
        "review",
        "approved_by",
        "approved_at",
        "verification_evidence",
        "definition_sha256",
    ):
        document.get("oracle", {}).pop(name, None)
    return hashlib.sha256(json.dumps([operation, document], sort_keys=True).encode()).hexdigest()


def load_catalog(directory, scope="core"):
    directory = Path(directory)
    result = []
    for path in sorted((directory / "datasets").glob("*/*.json")):
        document = json.loads(path.read_text())
        operation = document["operation"]
        if scope != "all" and operation.get("scope") != scope:
            continue
        for obligation in document["obligations"]:
            oracle = obligation.get("oracle", {})
            if (
                oracle.get("review") == "approved"
                and oracle.get("definition_sha256")
                and oracle["definition_sha256"] != definition_digest(obligation, operation)
            ):
                raise ValueError(
                    "Approved benchmark definition changed; independent re-review required"
                )
            result.append(
                {
                    **obligation,
                    "_operation": operation,
                    "_file": str(path.relative_to(directory)),
                    "_digest": hashlib.sha256(
                        json.dumps(obligation, sort_keys=True).encode()
                    ).hexdigest(),
                }
            )
    if not result:
        raise ValueError("Benchmark catalog is empty")
    if len({o["id"] for o in result}) != len(result):
        raise ValueError("Benchmark has duplicate obligation IDs")
    return result
