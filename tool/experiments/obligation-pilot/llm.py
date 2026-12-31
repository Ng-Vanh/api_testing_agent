"""Stage 4: ask the configured model for obligations on QAirline and run what gate 1 accepts.

Usage (from tool/backend):
  PYTHONPATH=. python ../experiments/obligation-pilot/llm.py propose NAME   # calls the model
  PYTHONPATH=. python ../experiments/obligation-pilot/llm.py run NAME       # no model

`propose` stores the replies in proposals-NAME.json, so `run` can be repeated without a model.
Only the OpenAPI document is sent. Development data: not evidence for the research questions.
"""

import collections
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from engine import WORKERS, run, run_faults, shard  # noqa: E402
from harness import EXTRA, ORIG, REPO, SCR  # noqa: E402
from rules import explain  # noqa: E402

from app.adapters.llm import LLMClient, LLMConfig  # noqa: E402
from app.engine.spec import analyze  # noqa: E402
from app.obligations.propose import OUTPUT_LIMIT, client_settings, propose  # noqa: E402
from app.obligations.templates import derive  # noqa: E402

SPEC = REPO / "QAirline/specs/qairline_openapi.json"
# QAirline's seed has no content records, so the model is not offered a fixture for them.
KINDS = ("aircraft", "airport", "booking", "flight", "passenger", "user")
FIXTURES = [f"{kind}{number}.id" for kind in KINDS for number in ("", "2")]


def stored(name):
    return HERE / f"proposals-{name}.json"


def replay(name):
    endpoints = analyze(SPEC)
    rules, _ = derive(endpoints)
    saved = json.loads(stored(name).read_text())
    return propose(
        endpoints,
        json.loads(SPEC.read_text()),
        saved=saved["raw"],
        fixtures=FIXTURES,
        known=rules,
    ), saved


def report(result):
    received = sum(len(r["first"]) for r in result.raw.values())
    repaired = sum(item.repaired for item in result.accepted)
    first = received - len({(r.group, r.id) for r in result.rejected}) - repaired
    return {
        "received": received,
        "passed_first_time": first,
        "of_which_brackets_mended": sum(
            item.mended and not item.repaired for item in result.accepted
        ),
        "passed_after_repair": repaired,
        "duplicates": result.duplicates,
        "accepted": len(result.accepted),
        "levels": dict(collections.Counter(a.obligation.evidence.level for a in result.accepted)),
        "rejected": [
            {"group": r.group, "id": r.id, "problems": [p.message for p in r.problems]}
            for r in result.rejected
        ],
        "failed_groups": result.failed_groups,
    }


def request(config, **options):
    """One round of proposals. `options` go to the client: a recorder, or a recorded transport."""
    started = time.monotonic()
    config = config.model_copy(update={"output_limit": OUTPUT_LIMIT})
    client = LLMClient(config, max_calls=30, token_budget=400_000, **client_settings(), **options)
    endpoints = analyze(SPEC)
    rules, _ = derive(endpoints)
    result = propose(
        endpoints, json.loads(SPEC.read_text()), client=client, fixtures=FIXTURES, known=rules
    )
    return {
        "model": config.model,
        "reasoning_effort": config.reasoning_effort,
        "prompt_version": result.prompt_version,
        "usage": result.usage,
        "seconds": round(time.monotonic() - started),
        "errors": [e["error"] for e in client.events if e["phase"] == "error"],
        "gate1": report(result),
        "raw": result.raw,
    }


def ask(name):
    from dotenv import load_dotenv

    load_dotenv(REPO / "tool/backend/.env")
    document = request(LLMConfig.from_env())
    stored(name).write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n")
    print(
        json.dumps({k: v for k, v in document.items() if k != "raw"}, ensure_ascii=False, indent=1)
    )


def execute(name):
    started = time.monotonic()
    result, _ = replay(name)
    items = {a.obligation.id: json.loads(a.obligation.canonical()) for a in result.accepted}
    results = run([("control", shard(items, i, WORKERS), 2) for i in range(WORKERS)])["control"]
    control = {key: results[key]["outcome"] for key in items}
    found = run_faults(items, control)
    detected = {
        variant: sorted(k for k, r in found[variant].items() if r["outcome"] == "conflict")
        for variant in [*ORIG, *EXTRA]
    }
    level = {a.obligation.id: a.obligation.evidence.level for a in result.accepted}
    summary = {
        "note": "Development data only. Conflicts are not independently reviewed.",
        "gate1": report(result),
        "outcomes": dict(collections.Counter(control.values())),
        "repeat": dict(collections.Counter(r["repeat"] for r in results.values())),
        "server_errors": sorted(k for k, r in results.items() if r["server_errors"]),
        "not_consistent": {
            k: {"outcome": r["outcome"], "level": level[k], "why": explain(r)[:400]}
            for k, r in sorted(results.items())
            if r["outcome"] != "consistent"
        },
        "faults_detected": sum(map(bool, detected.values())),
        "faults": detected,
        "control": control,
    }
    (HERE / f"llm-summary-{name}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1) + "\n"
    )
    (SCR / f"llm-control-{name}.json").write_text(json.dumps(results, ensure_ascii=False))
    print(
        json.dumps(
            {k: v for k, v in summary.items() if k != "control"}, ensure_ascii=False, indent=1
        )
    )
    print(f"{time.monotonic() - started:.0f}s")


if __name__ == "__main__":
    {"propose": ask, "run": execute}[sys.argv[1]](sys.argv[2])
