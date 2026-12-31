"""The scoring of the experiment, on small made-up runs. No environment and no model."""

import itertools
import json
import random
import sys
from pathlib import Path

import pytest

EVALUATION = Path(__file__).resolve().parents[2] / "experiments/evaluation"
sys.path.insert(0, str(EVALUATION))

import direct  # noqa: E402
import execute  # noqa: E402
import faults  # noqa: E402
import score  # noqa: E402
import suites  # noqa: E402


def row(requests=1, detects=(), outcome="consistent", **more):
    base = {"key": "k", "kind": "obligation", "sensitivity": "strong"}
    return base | {"requests": requests, "detects": list(detects), "outcome": outcome} | more


def rounds(*suites_of_rows):
    return [{"round": n, "tests": list(rows)} for n, rows in enumerate(suites_of_rows, 1)]


def test_budget_stops_before_the_test_that_does_not_fit():
    tests = [row(3, ["a"]), row(3, ["b"]), row(1, ["c"])]
    assert score.detected(tests, 5) == {"a"}
    assert score.detected(tests, 6) == {"a", "b"}
    assert score.detected(tests) == {"a", "b", "c"}


def test_rates_average_over_rounds_and_compare_pairs():
    arms = {
        "proposed": rounds([row(1, ["a", "b"])], [row(1, ["a"])]),
        "rules": rounds([row(1, ["c"])]),
    }
    found = score.effectiveness(arms, ["a", "b", "c", "d"], dict.fromkeys("abcd", "state"))
    assert found["proposed"]["detection"] == round(1.5 / 4, 3)
    gap = found["rules"]["proposed_minus_this"]
    assert (gap["mean"], gap["only_proposed"], gap["only_this"]) == (0.125, ["a", "b"], ["c"])


def test_no_difference_is_not_significant_and_a_clear_one_is():
    rng = random.Random(1)
    assert score.sign_flip([0, 0, 0], rng) == 1.0
    assert score.sign_flip([1, -1, 1, -1], rng) > 0.5
    assert score.sign_flip([1] * 12, rng) < 0.01


QUESTIONS = {
    "M1": {"level": "explicit", "rank": 1, "server_error": True},
    "M2": {"level": "explicit", "rank": 1, "server_error": False},
    "M3": {"level": "hypothesis", "rank": 2, "server_error": False},
    "M4": {"level": "hypothesis", "rank": 2, "server_error": False},
    "M5": {"level": "structural", "rank": 3, "server_error": False},
}
LABELS = {"M1": True, "M2": False, "M3": True, "M4": False, "M5": None}


def test_policies_trade_questions_for_missed_and_false_reports():
    judged = {"M1": "defect", "M3": "wrong_expectation", "M4": "defect"}
    found = {
        name: (p["real_kept"], p["false_reported"], p["questions"])
        for name, p in score.policies(QUESTIONS, LABELS, judged).items()
    }
    assert found == {
        "drop_all": (0, 0, 0),
        "report_all": (2, 2, 0),
        "model_decides": (1, 1, 0),
        "ask_all": (2, 0, 5),
        "by_evidence": (2, 1, 3),
    }
    assert score.level_table(QUESTIONS, LABELS)["structural"]["unclear"] == 1


def test_ordering_is_compared_with_the_expected_random_order():
    found = score.ordering(QUESTIONS, LABELS)
    assert found["5"] == {"proposed": 2, "random": 2.0, "best_possible": 2}


def test_gate_3_reports_a_lost_detection():
    tests = [row(1, ["a"], sensitivity="vacuous"), row(1, ["b"]), row(1, sensitivity="vacuous")]
    assert score.gate3(rounds(tests)) == [
        {
            "round": 1,
            "agreeing_sequences": 3,
            "vacuous": 2,
            "status_only": 0,
            "faults_lost": ["a"],
        }
    ]


def test_labels_reject_unknown_answers_and_measure_agreement(tmp_path):
    sheet = tmp_path / "nhan.csv"
    sheet.write_text("ma,loi_that\nM1,co\nM2,khong_ro\n", encoding="utf-8-sig")
    assert score.read_labels(sheet) == {"M1": True, "M2": None}
    sheet.write_text("ma,loi_that\nM1,yes\n")
    with pytest.raises(ValueError, match="co, khong"):
        score.read_labels(sheet)
    same = {"M1": True, "M2": False}
    assert score.kappa(same, same)["kappa"] == 1.0
    assert score.kappa(same, {"M1": False, "M2": True})["kappa"] == -1.0


def test_false_alarm_share_ignores_unclear_and_unlabelled():
    arms = {
        "direct": rounds(
            [row(outcome="conflict", key=k) for k in ("a", "b", "c", "x")] + [row(key="a")]
        )
    }
    conflicts = {"M1": {"members": ["a"]}, "M2": {"members": ["b"]}, "M5": {"members": ["c"]}}
    assert score.alarms(arms, conflicts, LABELS)["direct"] == {
        "real": 1,
        "false": 1,
        "unclear": 1,
        "unlabelled": 1,
        "false_share": 0.5,
    }


# Suites and faults


def test_every_public_fault_has_a_valid_reference_and_was_proven():
    from app.obligations.grounding import ground
    from app.obligations.model import Obligation

    endpoints, document = suites.spec(), json.loads(suites.SPEC.read_text())
    proven = json.loads((EVALUATION / "faults.json").read_text())
    assert proven.keys() == faults.FAULTS.keys() and len(proven) == 33
    for name, fault in faults.FAULTS.items():
        obligation = Obligation.model_validate(fault.reference(name))
        assert not ground(obligation, endpoints, document).errors, name
        assert fault.operation in {s.operation_id for s in obligation.steps}, name
        assert (proven[name]["control"], proven[name]["faulty"]) == ("consistent", "conflict")


def test_random_suite_is_repeatable_and_type_correct():
    first, second = suites.random_suite(3, 60), suites.random_suite(3, 60)
    assert first == second != suites.random_suite(4, 60)
    assert all(500 not in t["doc"]["statuses"] for t in first)


def test_suites_share_tests_by_content_not_by_name():
    a = {"kind": "obligation", "doc": {"id": "x", "title": "X", "steps": [1], "checks": []}}
    b = {"kind": "obligation", "doc": {"id": "y", "title": "Y", "steps": [1], "checks": []}}
    assert execute.key(a) == execute.key(b)


def test_direct_prompt_keeps_the_format_and_leaves_out_the_method():
    text = direct.system()
    assert '{"kind":"status"' in text and '{"fixture":"name"}' in text
    for idea in ("evidence", "hypothesis", "OTHER resources", "help desk"):
        assert idea not in text


def test_direct_replies_are_not_refused_for_an_empty_body():
    get = {"id": "s1", "operation_id": "listAirports", "role": "action", "request": {"body": {}}}
    item = {"id": "a", "title": "A", "steps": [get]}
    item["checks"] = [{"kind": "status", "step": "s1", "in": [200]}]
    found, unusable = direct.accepted([item, {"id": "broken"}])
    assert (len(found), unusable) == (1, 1)


def test_a_sealed_patch_changes_only_a_throwaway_copy(tmp_path):
    controller = "QAirline/backend/controllers/StatisticsController.js"
    original = (suites.SPEC.parents[2] / controller).read_text()
    line = "    const totalUsers = await User.countDocuments();\n"
    lines = original.splitlines(keepends=True)
    number = lines.index(line) + 1
    before, after = lines[number - 2], lines[number]
    patch = tmp_path / "H99.patch"
    patch.write_text(
        f"diff --git a/{controller} b/{controller}\n--- a/{controller}\n+++ b/{controller}\n"
        f"@@ -{number - 1},3 +{number - 1},3 @@\n {before}-{line}+    const totalUsers = 0;\n {after}"
    )
    root = execute.patched_backend(patch, tmp_path)
    assert "const totalUsers = 0;" in (root / controller).read_text()
    assert (root / "QAirline/backend/node_modules").is_symlink()
    assert (suites.SPEC.parents[2] / controller).read_text() == original


# Logs


def test_replaying_the_log_gives_the_same_round_without_a_network(tmp_path, monkeypatch):
    import httpx
    import record
    import rounds

    from app.adapters.llm import LLMConfig

    monkeypatch.setattr(record, "CALLS", tmp_path / "calls")
    monkeypatch.setattr(rounds, "PROPOSALS", tmp_path)
    monkeypatch.setenv("APITEST_LLM_API_KEY", "not-a-real-key")
    asked = []

    def model(request):
        number = next(numbers)  # Threads share this handler; next() is atomic.
        asked.append(request)
        sent = json.loads(json.loads(request.content)["messages"][1]["content"])
        if number == 5:
            return httpx.Response(429)
        operation = sent["focus"][0]["operation_id"]
        step = {"id": "s", "operation_id": operation, "role": "action", "request": {}}
        item = {"id": f"t-{number}", "title": operation, "steps": [step]}
        item["evidence"] = {"level": "hypothesis"}
        item["checks"] = [{"kind": "status", "step": "s", "in": [200]}]
        reply = {"content": json.dumps({"obligations": [item]})}
        usage = {"prompt_tokens": 900, "completion_tokens": 100}
        return httpx.Response(200, json={"choices": [{"message": reply}], "usage": usage})

    config = LLMConfig(base_url="http://localhost", model="m", token_field="max_tokens")
    for arm in rounds.ARMS:
        asked.clear()
        numbers = itertools.count(1)
        recorder = record.Recorder(f"{arm}-1")
        document = rounds.request(
            arm, config, budget=20_000, on_exchange=recorder, transport=httpx.MockTransport(model)
        )
        recorder.close()
        assert rounds.failures(document)
        document["log"] = recorder.packed.name
        (tmp_path / f"{arm}-1.json").write_text(json.dumps(document))
        logged = record.calls(f"{arm}-1")
        assert len(logged) == len(asked)
        assert "not-a-real-key" not in json.dumps(logged)
        assert [c["status"] for c in logged].count(429) == 1
        assert rounds.replay(f"{arm}-1")

    # A changed answer must be noticed, otherwise the comparison proves nothing.
    document["raw"] = document["raw"][1:]
    (tmp_path / "direct-1.json").write_text(json.dumps(document))
    assert not rounds.replay("direct-1")


def test_every_command_records_code_and_outcome(tmp_path, monkeypatch):
    import record

    monkeypatch.setattr(record, "LOGS", tmp_path)
    with pytest.raises(RuntimeError), record.run("demo", budget=1):
        raise RuntimeError
    with record.run("demo"):
        pass
    lines = [json.loads(x) for x in (tmp_path / "runs.jsonl").read_text().splitlines()]
    assert [x["outcome"] for x in lines] == ["stopped", "done"]
    state = lines[0]["environment"]["sources_sha256"]
    listed = json.loads((tmp_path / f"sources-{state[:12]}.json").read_text())
    assert "tool/backend/app/obligations/propose.py" in listed


def test_refused_calls_wait_and_are_sent_again(tmp_path, monkeypatch):
    import httpx
    import record

    monkeypatch.setattr(record, "DATA", tmp_path)
    slept, answers = [], [429, 429, 200]
    monkeypatch.setattr(record.time, "sleep", slept.append)
    inner = httpx.MockTransport(lambda request: httpx.Response(answers.pop(0)))
    with httpx.Client(transport=record.paced(inner)) as client:
        assert client.get("http://localhost").status_code == 200
    assert answers == [] and [s for s in slept if s >= 1] == [2, 4]
