"""Optional independent observer for experiments; facts are never returned to the planner."""

import hashlib
import json
from urllib.parse import urlsplit

from .qairline import domain_facts, inspect_environment


class QAirlineObserver:
    def __init__(self, directory, environment_id):
        self.directory, self.environment_id = directory, environment_id
        self.before, self.facts = {}, {}

    def __call__(self, phase, context):
        key = context["case_id"]
        snapshot = inspect_environment(self.directory, self.environment_id)["collections"]
        if phase == "before":
            self.before[key] = snapshot
            return
        before = self.before.pop(key)
        request = context["trace"]["request"]
        template = {
            "body": request.get("body"),
            "query": request.get("query", {}),
            "path": {"id": urlsplit(request["url"]).path.rsplit("/", 1)[-1]},
        }
        response = context["trace"].get("response") or {}
        try:
            body = json.loads(response.get("body", "null"))
        except ValueError:
            body = None
        facts = domain_facts(before, snapshot, template, body)
        body_request = template.get("body") or {}
        references = []
        for field, collection in (
            ("userID", "users"),
            ("flightID", "flights"),
            ("passengerIDs", "passengers"),
        ):
            if field not in body_request:
                continue
            values = (
                body_request[field]
                if isinstance(body_request[field], list)
                else [body_request[field]]
            )
            known = {row["_id"] for row in before[collection]}
            references.extend(
                value in known if isinstance(value, str) else False for value in values
            )
        facts["references_valid"] = all(references)
        facts["fixtures"] = ["seeded"]
        facts["provenance"] = {
            "environment_id": self.environment_id,
            "run_id": context["run_id"],
            "snapshots_sha256": hashlib.sha256(
                json.dumps([before, snapshot], sort_keys=True).encode()
            ).hexdigest(),
        }
        self.facts[key] = facts
        folder = self.directory / "observations"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / (context["run_id"] + ".json")).write_text(json.dumps(self.facts, indent=2))
