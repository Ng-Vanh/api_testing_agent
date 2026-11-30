import hashlib
import json


def analyze_defects(cases, *, spec_digest, seed):
    result = {}
    for case in cases:
        for assertion in case.get("assertions", []):
            oracle = assertion.get("oracle") or {}
            if assertion["verdict"] != "FAIL" or not (
                oracle.get("basis") == "contract"
                or (oracle.get("basis") == "business_rule" and oracle.get("approved"))
            ):
                continue
            # Ignore random attempt prefix. The oracle, check and operation identify the defect.
            check = assertion["assertion_id"].split(".", 1)[-1]
            operation_id = assertion.get("operation_id") or case["operation_id"]
            content = [
                spec_digest,
                operation_id,
                check,
                oracle.get("source"),
                assertion.get("expected"),
                assertion.get("actual") if check == "schema" else None,
            ]
            signature = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()[
                :24
            ]
            defect = result.setdefault(
                signature,
                {
                    "defect_id": signature,
                    "signature": signature,
                    "operation_id": operation_id,
                    "check": check,
                    "status": "candidate",
                    "spec_digest": spec_digest,
                    "seed": seed,
                    "oracle": oracle,
                    "evidence": [],
                    "replay_reason": "Requires an explicitly resettable isolated environment",
                },
            )
            evidence = {
                "case_id": case["case_id"],
                "assertion_id": assertion["assertion_id"],
                "attempt_ids": case.get("attempt_ids", []),
            }
            if evidence not in defect["evidence"]:
                defect["evidence"].append(evidence)
    return list(result.values())


def oracle_executed(defect, cases):
    """A completed HTTP request alone cannot show that the original check ran."""
    case_ids = {e["case_id"] for e in defect["evidence"]}
    for case in cases:
        if case["case_id"] not in case_ids:
            continue
        attempts = {
            t["attempt_id"]
            for t in case.get("traces", [])
            if t["delivery"] == "response_received" and not t.get("error")
        }
        for assertion in case.get("assertions", []):
            attempt_id, _, check = assertion["assertion_id"].partition(".")
            oracle = assertion.get("oracle") or {}
            if (
                attempt_id in attempts
                and check == defect["check"]
                and assertion["verdict"] in ("PASS", "FAIL")
                and (assertion.get("operation_id") or case["operation_id"])
                == defect["operation_id"]
                and oracle.get("source") == defect["oracle"]["source"]
            ):
                return True
    return False


def confirm_replay(
    defect, replay_defects, *, initial_snapshot, replay_snapshot, target_executed=True
):
    if not initial_snapshot or initial_snapshot != replay_snapshot:
        return {**defect, "replay_reason": "Reset snapshot is missing or differs from original"}
    if not target_executed:
        return {
            **defect,
            "status": "candidate",
            "replay_reason": "Original target/oracle was not executed reliably during replay",
        }
    reproduced = any(d["signature"] == defect["signature"] for d in replay_defects)
    return {
        **defect,
        "status": "confirmed" if reproduced else "unreproduced",
        "replay_reason": "Same seed/spec and equivalent reset snapshot; signature "
        + ("reproduced" if reproduced else "not observed"),
        "initial_snapshot": initial_snapshot,
        "replay_snapshot": replay_snapshot,
    }
