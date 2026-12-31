"""The reviewed-obligation workflow: propose, try, review, run, compare."""

import json
from collections import Counter

import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr

from app.adapters.environment_reset import reset_function
from app.adapters.llm import LLMClient, LLMConfig
from app.config import TargetProfile
from app.contracts import Oracle, ValidationResult
from app.engine.dependency.resources import find_resources, id_type
from app.obligations.model import Obligation
from app.obligations.propose import OUTPUT_LIMIT, client_settings, propose, used_fixtures
from app.obligations.store import ObligationStore
from app.obligations.templates import derive
from app.obligations.triage import triage
from app.obligations.trial import TrialSession
from app.runtime.profiles import IDENTIFIER
from app.storage import redact
from app.storage.locking import ProcessLock

CHECK_VERDICTS = {
    "holds": "PASS",
    "violated": "FAIL",
    "not_triggered": "UNKNOWN",
    "inconclusive": "UNKNOWN",
}
VERDICTS = {
    "consistent": "PASS",
    "conflict": "FAIL",
    "not_triggered": "UNKNOWN",
    "inconclusive": "UNKNOWN",
    "not_run": "BLOCKED",
}


def blind(trial):
    if (trial.get("sensitivity") or {}).get("level") == "vacuous":
        return "Phép kiểm không nhận ra response sai nào, nên không dùng làm test được"
    return ""


class SetInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spec_id: str = Field(pattern="^[0-9a-f]{64}$")
    use_model: bool = False
    llm_max_calls: int = Field(default=30, ge=1, le=100)
    llm_token_budget: int = Field(default=200_000, ge=1000, le=1_000_000)


class Execution(BaseModel):
    """Where to run, with what records, and how much may be sent."""

    model_config = ConfigDict(extra="forbid")
    environment: str = Field(pattern=IDENTIFIER)
    fixtures: dict[str, StrictStr | StrictInt] = Field(default_factory=dict, max_length=200)
    max_requests: int = Field(default=1000, ge=2, le=5000)
    max_seconds: int = Field(default=900, ge=5, le=3600)


class ObligationService:
    def __init__(self, library, runner, *, model=None):
        self.library, self.runner = library, runner
        self.store = ObligationStore(library)
        self.model = model or self._model

    @staticmethod
    def _model(options):
        config = LLMConfig.from_env().model_copy(update={"output_limit": OUTPUT_LIMIT})
        return LLMClient(
            config,
            max_calls=options["llm_max_calls"],
            token_budget=options["llm_token_budget"],
            **client_settings(),
        )

    # Requests from the UI

    def create(self, request):
        self.library.endpoints(request.spec_id)
        if request.use_model:
            LLMConfig.from_env()
        return self.store.create(request.spec_id, request.model_dump())

    def detail(self, key):
        record = self.store.set(key)
        documents = self.store.obligations(key)
        trials = self.store.trials(key)
        needed = sorted({n for d in documents for n in self._fixtures(d)})
        report = {k: v for k, v in record["report"].items() if k != "raw"}
        return {
            **{k: record[k] for k in ("id", "spec", "stage", "status", "error", "created")},
            "use_model": record["options"]["use_model"],
            "environment": record["options"].get("execution", {}).get("environment"),
            "total": len(documents),
            "sources": dict(Counter(d["source"] for d in documents)),
            "requests_per_round": sum(len(d["obligation"]["steps"]) for d in documents),
            "fixtures": needed,
            "fixture_values": record["options"].get("execution", {}).get("fixtures", {}),
            "tried": len(trials),
            "outcomes": dict(Counter(t["outcome"] for t in trials.values())),
            "report": report,
        }

    @staticmethod
    def _fixtures(document):
        return set(used_fixtures(Obligation.model_validate(document["obligation"])))

    def start_trial(self, key, execution):
        record = self.store.set(key)
        self._check(execution)
        self.store.queue_trial(key, {**record["options"], "execution": execution.model_dump()})
        return {"id": key, "stage": "trial", "status": "queued"}

    def _check(self, execution):
        self.runner.profile(execution.environment)  # Unknown or invalid profiles fail here.
        named = {name.rpartition(".")[2]: value for name, value in execution.fixtures.items()}
        if redact(execution.fixtures) != execution.fixtures or redact(named) != named:
            raise ValueError("Dùng profile cho xác thực. Không nhập token hoặc mật khẩu ở đây.")

    def queue(self, key):
        """Groups in the order they should be asked, with what a reviewer needs to answer."""
        record = self.store.set(key)
        documents = {d["obligation"]["id"]: d for d in self.store.obligations(key)}
        trials, history = self.store.trials(key), self.store.decisions(key)
        items = [
            (Obligation.model_validate(d["obligation"]), trials[i])
            for i, d in documents.items()
            if i in trials
        ]
        groups, waiting = triage(items, self.library.endpoints(record["spec"]))

        def member(identifier):
            document, trial = documents[identifier], trials[identifier]
            made = history.get(identifier, [])
            run = next(
                (r for r in trial["runs"] if r["outcome"] == trial["outcome"]),
                trial["runs"][0] if trial["runs"] else {"checks": []},
            )
            return {
                "id": identifier,
                "title": document["obligation"]["title"],
                "source": document["source"],
                "evidence": document["obligation"]["evidence"],
                "warnings": document["warnings"],
                "outcome": trial["outcome"],
                "reason": trial["reason"] or blind(trial),
                "sensitivity": (trial.get("sensitivity") or {}).get("level"),
                "repeat": trial["repeat"],
                "server_errors": trial["server_errors"],
                "checks": run["checks"],
                "revision": len(made),
                "decision": made[-1] if made else None,
            }

        batches = {d["batch"]: d["seconds"] for made in history.values() for d in made}
        latest = [made[-1]["decision"] for made in history.values()]
        return {
            "groups": [{**g.model_dump(), "members": list(map(member, g.members))} for g in groups],
            "waiting": list(map(member, waiting)),
            "review": {
                "answers": len(batches),
                "seconds": round(sum(batches.values()), 1),
                "decisions": dict(Counter(latest)),
            },
        }

    def obligation(self, key, identifier):
        self.store.set(key)
        document = next(
            (d for d in self.store.obligations(key) if d["obligation"]["id"] == identifier), None
        )
        if document is None:
            raise KeyError(identifier)
        return {
            **document,
            "trial": self.store.trials(key).get(identifier),
            "decisions": self.store.decisions(key).get(identifier, []),
        }

    def decide(self, key, answer):
        self.store.set(key)
        return self.store.decide(key, answer)

    def start_run(self, key, execution):
        self.store.set(key)
        self._check(execution)
        documents = {d["obligation"]["id"]: d for d in self.store.obligations(key)}
        items = [
            {"obligation": documents[i]["obligation"], "decision": made[-1]}
            for i, made in self.store.decisions(key).items()
            if made[-1]["decision"] == "accepted"
        ]
        if not items:
            raise ValueError("Chưa có nghĩa vụ nào được chấp nhận")
        order = {identifier: n for n, identifier in enumerate(documents)}
        items.sort(key=lambda item: order[item["obligation"]["id"]])
        return self.store.create_run(key, execution.environment, execution.model_dump(), items)

    def replay(self, key, environment):
        """Same obligations and decisions as the original run, whatever was decided since."""
        old = self.store.run(key)
        if old["status"] != "done":
            raise ValueError("Chỉ chạy lại run đã hoàn tất")
        execution = Execution.model_validate({**old["options"], "environment": environment})
        self._check(execution)
        return self.store.create_run(
            old["set_id"], environment, execution.model_dump(), old["items"], baseline=key
        )

    def run_detail(self, key):
        run = self.store.run(key)
        results = self.store.attempts(key)
        changes = []
        if run["baseline"]:
            before = {r["obligation_id"]: r for r in self.store.attempts(run["baseline"])}
            for result in results:
                old = before.get(result["obligation_id"])
                if old is None:
                    continue
                was = {a["assertion_id"]: a["verdict"] for a in old["assertions"]}
                now = {a["assertion_id"]: a["verdict"] for a in result["assertions"]}
                changed = sorted(n for n in was.keys() | now.keys() if was.get(n) != now.get(n))
                if changed or old["verdict"] != result["verdict"]:
                    changes.append(
                        {
                            "obligation_id": result["obligation_id"],
                            "before": old["verdict"],
                            "after": result["verdict"],
                            "assertions": changed,
                        }
                    )
        return {
            **{k: run[k] for k in ("id", "set_id", "environment", "status", "baseline", "error")},
            "total": len(run["items"]),
            "summary": dict(Counter(r["verdict"] for r in results)),
            "results": results,
            "changes": changes,
        }

    # Worker

    def work_once(self):
        """One job. Shares the runtime lock: two sequences must never interleave on a target."""
        with ProcessLock(self.library.root / "runtime.lock"):
            job = self.store.claim()
            if job is None:
                return False
            kind, key = job
            try:
                if kind == "run":
                    self._formal(key)
                    self.store.finish_run(key, "done")
                else:
                    stage = self.store.set(key)["stage"]
                    (self._propose if stage == "propose" else self._try)(key)
                    self.store.update(key, status="done", error=None)
            except Exception as exc:
                # Validation messages are ours; anything else may quote a target or provider.
                reason = str(exc)[:300] if type(exc) is ValueError else type(exc).__name__
                if kind == "run":
                    self.store.finish_run(key, "error", reason)
                else:
                    self.store.update(key, status="error", error=reason)
        return True

    def _propose(self, key):
        record = self.store.set(key)
        endpoints = self.library.endpoints(record["spec"])
        rules, skipped = derive(endpoints)
        documents = [
            {"source": "rule", "warnings": [], "obligation": json.loads(o.canonical())}
            for o in rules
        ]
        report = {"skipped": [s.model_dump() for s in skipped]}
        report["fixture_kinds"] = {
            f"{r.noun}{number}.id": id_type(r.read, r.id_param)
            for r in find_resources(endpoints)
            if r.read
            for number in ("", "2", "3")
        }
        if record["options"]["use_model"]:
            document = yaml.safe_load(self.library.content(record["spec"]))
            result = propose(endpoints, document, client=self.model(record["options"]), known=rules)
            documents += [
                {
                    "source": "model",
                    "warnings": [w.message for w in a.warnings],
                    "obligation": json.loads(a.obligation.canonical()),
                }
                for a in result.accepted
            ]
            report["model"] = result.model_dump(
                include={"rejected", "duplicates", "failed_groups", "unsupported", "usage"}
            )
            report["raw"] = result.raw
        if not documents:
            raise ValueError("Không tạo được nghĩa vụ nào từ đặc tả này")
        self.store.save_obligations(key, documents)
        self.store.update(key, report=report)

    def _session(self, spec, execution, repeats=2):
        name = execution["environment"]
        snapshot = self.runner.profile(name)
        managed = snapshot.pop("managed_bearer", False)
        profile = TargetProfile.model_validate(snapshot)
        authorization = self.runner.profiles.authorization(name, profile, managed)
        profile = profile.model_copy(
            update={
                "fixtures": {**profile.fixtures, **execution["fixtures"]},
                "request_budget": execution["max_requests"],
                "time_budget_seconds": execution["max_seconds"],
            }
        )
        return TrialSession(
            self.library.endpoints(spec),
            profile,
            reset=reset_function(self.library.root.parent, profile),
            authorization=authorization,
            repeats=repeats,
        )

    def _try(self, key):
        record = self.store.set(key)
        session = self._session(record["spec"], record["options"]["execution"])
        for document in self.store.obligations(key):
            obligation = Obligation.model_validate(document["obligation"])
            self.store.save_trial(
                key, obligation.id, session.run(obligation).model_dump(mode="json")
            )
            self.library.touch()

    def _formal(self, key):
        run = self.store.run(key)
        session = self._session(self.store.set(run["set_id"])["spec"], run["options"])
        for item in run["items"]:
            obligation = Obligation.model_validate(item["obligation"])
            result = session.run(obligation).model_dump(mode="json")
            self.store.save_attempt(key, obligation.id, judged(obligation, item, result))
            self.library.touch()


def judged(obligation, item, result):
    """Turn an observation into verdicts. Only an accepted obligation may be an oracle."""
    decision = item["decision"]
    if decision["decision"] != "accepted":
        raise ValueError("Chỉ nghĩa vụ đã duyệt mới được chấm chính thức")
    oracle = Oracle(
        basis="business_rule",
        source=f"{obligation.title}; người duyệt={decision['reviewer']}; {decision['reason']}",
        approved=True,
    )
    steps = {step.id: step.operation_id for step in obligation.steps}
    assertions = []
    observed = next((r for r in result["runs"] if r["outcome"] == result["outcome"]), None)
    observed = observed or (result["runs"][0] if result["runs"] else None)
    for check in observed["checks"] if observed else []:
        definition = obligation.checks[check["index"]]
        verdict = CHECK_VERDICTS[check["outcome"]]
        if result["repeat"] == "unstable":
            verdict = "UNKNOWN"
        assertions.append(
            ValidationResult(
                assertion_id=f"{check['index'] + 1}.{check['kind']}",
                verdict=verdict,
                expected=check["expected"],
                actual=check["actual"],
                oracle=oracle,
                reason=check["reason"],
                operation_id=steps.get(getattr(definition, "step", None)),
            ).model_dump(mode="json")
        )
    verdict = "ERROR" if result["delivery_unknown"] else VERDICTS[result["outcome"]]
    return {
        "obligation_id": obligation.id,
        "title": obligation.title,
        "revision": decision["revision"],
        "reviewer": decision["reviewer"],
        "verdict": verdict,
        "reason": result["reason"],
        "repeat": result["repeat"],
        "server_errors": result["server_errors"],
        "assertions": assertions,
        "traces": observed["traces"] if observed else [],
    }
