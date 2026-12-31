"""Keep the pilot's recorded proposals and outcomes stable for the obligation engine."""

import json
from collections import Counter
from pathlib import Path

from app.engine.spec import analyze
from app.obligations.propose import propose

PILOT = Path(__file__).resolve().parents[2] / "experiments/obligation-pilot"


def proposals():
    return {
        f"{run}:{item['id']}": item
        for run in (1, 2, 3)
        for item in json.loads((PILOT / f"run{run}.json").read_text())
    }


def test_every_recorded_proposal_has_one_control_outcome():
    summary = json.loads((PILOT / "results-summary.json").read_text())
    outcomes = summary["control"]
    assert len(proposals()) == 111
    assert proposals().keys() == outcomes.keys()
    assert Counter(o["verdict"] for o in outcomes.values()) == {
        "PASS": 81,
        "FAIL": 29,
        "BLOCKED": 1,
    }


def test_development_faults_are_the_twelve_already_seen():
    faults = json.loads((PILOT / "results-summary.json").read_text())["faults"]
    assert len(faults) == 12
    assert sum(bool(f["detected_by"]) for f in faults.values()) == 9


def test_product_engine_reproduces_the_harness():
    """engine-summary.json is written by engine.py from live runs of app.obligations."""
    harness = json.loads((PILOT / "results-summary.json").read_text())
    engine = json.loads((PILOT / "engine-summary.json").read_text())
    names = {"PASS": "consistent", "FAIL": "conflict", "BLOCKED": "not_run"}
    assert engine["control"] == {k: names[v["verdict"]] for k, v in harness["control"].items()}
    for fault, result in harness["faults"].items():
        assert engine["faults"][fault]["detected_by"] == sorted(result["detected_by"]), fault


def test_rule_templates_meet_milestone_a():
    """rules-summary.json is written by rules.py from live runs; no model is involved."""
    summary = json.loads((PILOT / "rules-summary.json").read_text())
    assert summary["faults"]["update-aircraft-lost"]
    assert summary["faults"]["delete-airport-noop"]
    orphan = "create-booking-unchanged-unknown-resource-body-user-id"
    assert summary["control"][orphan] == "conflict"
    assert set(summary["repeat"]) == {"verified"}


def test_saved_model_replies_replay_through_gate_1_without_a_model():
    repo = PILOT.parents[2]
    spec = repo / "QAirline/specs/qairline_openapi.json"
    saved = json.loads((PILOT / "proposals-glm-1.json").read_text())
    kinds = ("aircraft", "airport", "booking", "flight", "passenger", "user")
    result = propose(
        analyze(spec),
        json.loads(spec.read_text()),
        saved=saved["raw"],
        fixtures=[f"{kind}{number}.id" for kind in kinds for number in ("", "2")],
    )
    assert (len(result.accepted), len(result.rejected)) == (75, 1)
    summary = json.loads((PILOT / "llm-summary-glm-1.json").read_text())
    assert {a.obligation.id for a in result.accepted} == summary["control"].keys()
