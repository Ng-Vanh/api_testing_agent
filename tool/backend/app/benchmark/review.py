"""Explicit reviewer action; collecting observations never calls approve()."""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from .catalog import definition_digest, load_catalog


def approve(directory, obligation_id, *, reviewer, evidence_path, authority, rationale):
    if not reviewer.strip() or not authority.strip() or not rationale.strip():
        raise ValueError("Reviewer, independent authority and rationale are required")
    evidence = json.loads(Path(evidence_path).read_text())
    if reviewer.casefold() == evidence.get("author", "Codex").casefold():
        raise ValueError("Verification author cannot perform independent approval")
    item = next((o for o in load_catalog(directory, "all") if o["id"] == obligation_id), None)
    scenario_item = False
    if item is None:
        for path in (Path(directory) / "scenarios").glob("*.json"):
            document = json.loads(path.read_text())
            if document.get("scenario_id") == obligation_id:
                item = {
                    "_file": str(path.relative_to(directory)),
                    "_digest": hashlib.sha256(
                        json.dumps(document, sort_keys=True).encode()
                    ).hexdigest(),
                }
                scenario_item = True
                break
    if (
        item is None
        or evidence.get("id") != obligation_id
        or evidence.get("sample_sha256") != item["_digest"]
    ):
        raise ValueError("Evidence does not bind to the current benchmark sample")
    if evidence.get("observation") not in ("PASS", "FAIL") or not (
        evidence.get("trace") or evidence.get("traces")
    ):
        raise ValueError("Resolve missing fixtures/oracle evidence before approval")
    folder = Path(directory) / "evidence"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / (obligation_id + ".json")
    review = {
        **evidence,
        "independent_review": {
            "reviewer": reviewer,
            "authority": authority,
            "rationale": rationale,
        },
    }
    target.write_text(json.dumps(review, ensure_ascii=False, indent=2))
    path = Path(directory) / item["_file"]
    document = json.loads(path.read_text())
    original = (
        document
        if scenario_item
        else next(o for o in document["obligations"] if o["id"] == obligation_id)
    )
    original["oracle"].update(
        definition_sha256=definition_digest(
            original, document.get("operation", {"scenario_id": obligation_id})
        ),
        review="approved",
        approved_by=reviewer,
        approved_at=datetime.now(UTC).isoformat(),
        verification_evidence=[
            {
                "path": f"evidence/{target.name}",
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                "authority": authority,
            }
        ],
    )
    original["readiness"] = "ready"
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
    return {"id": obligation_id, "review": "approved", "approved_by": reviewer}


def main():
    parser = argparse.ArgumentParser(description="Apply an explicit independent benchmark review")
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--id", required=True)
    parser.add_argument("--reviewer", required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--authority", required=True)
    parser.add_argument("--rationale", required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            approve(
                args.catalog,
                args.id,
                reviewer=args.reviewer,
                evidence_path=args.evidence,
                authority=args.authority,
                rationale=args.rationale,
            )
        )
    )


if __name__ == "__main__":
    main()
