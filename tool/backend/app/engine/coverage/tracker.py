from copy import deepcopy

from app.contracts import CoverageSnapshot


class CoverageTracker:
    def __init__(self, targets):
        self.targets = {t.target_id: t for t in targets}
        self.generated, self.executed, self.verified = set(), set(), set()
        self.evidence = {}

    def record(self, evidence):
        target_id = evidence["target_id"]
        if target_id not in self.targets:
            return
        self.generated.add(target_id)
        if (
            evidence.get("intent_valid")
            and evidence.get("attempt_ids")
            and evidence["verdict"] not in ("BLOCKED", "SKIPPED", "ERROR")
        ):
            self.executed.add(target_id)
            # A FAIL is still a verified target: the trusted check was performed and failed.
            if evidence.get("trusted_assertions"):
                self.verified.add(target_id)
        rows = self.evidence.setdefault(target_id, [])
        if evidence not in rows:
            rows.append(deepcopy(evidence))

    def snapshot(self):
        payload = CoverageSnapshot(
            generated=sorted(self.generated),
            executed=sorted(self.executed),
            verified=sorted(self.verified),
            total_targets=len(self.targets),
        ).model_dump()
        return {
            **payload,
            "targets": [t.model_dump() for t in self.targets.values()],
            "evidence": self.evidence,
            "semantics": "verified means a trusted check ran, including a discovered violation; not benchmark accuracy",
        }
