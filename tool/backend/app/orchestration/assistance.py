"""Bounded model advice over public targets. Deterministic execution/oracles retain authority."""

import copy

from app.adapters.llm import LLMClient, LLMConfig
from app.engine.generation.intent_validator import validate_intent
from app.storage import redact


class Assistance:
    def __init__(self, store, run_id, options, *, client=None, model_config=None):
        self.store, self.run_id, self.mode = store, run_id, options.get("mode", "schema-only")
        self.client = None
        if self.mode != "schema-only":
            self.client = client or LLMClient(
                LLMConfig.model_validate(model_config) if model_config else LLMConfig.from_env(),
                max_calls=1 if self.mode == "one-shot-llm" else options.get("llm_max_calls", 10),
                token_budget=options.get("llm_token_budget", 16000),
                history=store.records(run_id, "llm"),
            )
            self.client.on_event = lambda event: store.append(
                run_id, "llm", event["call_id"] + "." + event["phase"], event
            )

    def select(self, candidates, cases, definitions, remaining_seconds):
        if self.client is None:
            return None
        if self.mode == "one-shot-llm":
            queue = next(
                (
                    d
                    for d in self.store.records(self.run_id, "decision")
                    if d.get("action") == "one_shot_plan"
                ),
                None,
            )
            if queue:
                seen = {c["target_id"] for c in cases}
                target = next((key for key in queue["target_ids"] if key not in seen), None)
                return {
                    "target_id": target,
                    "reason": "Frozen one-shot plan; no execution feedback",
                    "request_template": None,
                }
        if remaining_seconds <= 0.1:
            return {
                "target_id": None,
                "reason": "No remaining time for model advice",
                "request_template": None,
            }
        self.client.timeout = min(self.client.timeout, remaining_seconds)
        targets = candidates[:20]
        operations = {t.operation_id for t in targets}
        context = {
            "task": "one-shot" if self.mode == "one-shot-llm" else "adaptive",
            "targets": [t.model_dump() for t in targets],
            "operations": [
                {
                    "operation_id": definitions[op].operation_id,
                    "method": definitions[op].method,
                    "path": definitions[op].path,
                    "request_body": definitions[op].request_body,
                    "parameters": definitions[op].parameters,
                }
                for op in sorted(operations)
            ],
        }
        if self.mode == "agent-assisted":
            context["feedback"] = [
                {
                    "operation_id": c["operation_id"],
                    "intent": c["intent"],
                    "verdict": c.get("verdict"),
                    "reasons": c.get("reasons", [])[:2],
                }
                for c in cases[-6:]
            ]
        while len(targets) > 1 and not self.client.context_fits(context):
            targets = targets[:-1]
            context["targets"] = [t.model_dump() for t in targets]
            operations = {t.operation_id for t in targets}
            context["operations"] = [
                e for e in context["operations"] if e["operation_id"] in operations
            ]
        proposal = self.client.propose(context, allowed_ids={t.target_id for t in targets})
        if self.mode == "one-shot-llm":
            self.store.append(
                self.run_id,
                "decision",
                "one-shot-plan",
                {
                    "action": "one_shot_plan",
                    "index": -1,
                    "seed": self.store.get_run(self.run_id).get("seed", 0),
                    "target_ids": proposal.target_ids,
                    "reason": "Frozen model proposal before execution feedback",
                },
            )
        return {
            "target_id": proposal.target_ids[0],
            "reason": "Validated model selection",
            "request_template": proposal.request_template,
        }

    def apply(self, plan, target, endpoint, template):
        if not template:
            return plan, "No model request patch"
        if target.intent == "invalid":
            return plan, "Intentional negative request preserved"
        if redact(template) != template:
            raise ValueError("Model cannot introduce inline credentials")
        copied = plan.model_copy(deep=True)
        primary = next(
            s for s in copied.steps if s.role == "action" and s.operation_id == target.operation_id
        )
        original = primary.request_template

        def check_references(old, new):
            if isinstance(old, dict):
                for key, value in old.items():
                    if key.lower() in ("id", "ids") or key.endswith(("ID", "IDs", "_id", "_ids")):
                        if not isinstance(new, dict) or new.get(key) != value:
                            raise ValueError("Model cannot replace known resource references")
                    elif isinstance(new, dict) and key in new:
                        check_references(value, new[key])

        check_references(original, template)
        checked = validate_intent(target, endpoint, template, reference=original)
        if not checked["valid"]:
            raise ValueError("Model request does not express the chosen intent")
        primary.request_template = copy.deepcopy(template)
        return copied, "Model data passed independent intent guard"

    def metrics(self):
        if self.client is None:
            return {"llm_calls": 0, "llm_tokens": 0, "llm_cost": 0, "llm_provider": None}
        usage = self.client.usage
        return {
            "llm_calls": usage["calls"],
            "llm_tokens": usage["tokens"],
            "llm_cost": usage["cost_usd"],
            "llm_provider": {"model": usage["model"], "prompt_version": usage["prompt_version"]},
            "llm_errors": usage["errors"],
        }
