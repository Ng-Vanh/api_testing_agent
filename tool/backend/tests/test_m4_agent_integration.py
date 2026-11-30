import json

import httpx
import pytest
from test_m3_suite import state_spec

from app.adapters.llm import LLMClient, LLMConfig
from app.contracts import RunManifest
from app.runs.suite import run_suite
from app.storage import Store


@pytest.mark.parametrize("mode", ["agent-assisted", "one-shot-llm"])
def test_llm_mode_uses_public_targets_and_durable_usage(inventory, tmp_path, monkeypatch, mode):
    profile, _, _ = inventory
    monkeypatch.setenv("FIXTURE_MODEL_KEY", "never-persist-this")
    prompts = []

    def handler(request):
        data = json.loads(request.content)
        context = json.loads(data["messages"][1]["content"])
        prompts.append(context)
        content = {
            "target_ids": [t["target_id"] for t in context["targets"]],
            "reason": "fixture decision",
            "request_template": None,
        }
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(content)}}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 10},
            },
        )

    client = LLMClient(
        LLMConfig(model="test-fixture", api_key_env="FIXTURE_MODEL_KEY"),
        transport=httpx.MockTransport(handler),
    )
    directory = tmp_path / "data"
    store = Store(directory)
    store.save_run(
        RunManifest(run_id="agent", mode=mode, spec_digest="test", base_url=profile.base_url)
    )
    result = run_suite(
        state_spec(tmp_path), profile, {"mode": mode}, directory, "agent", model_client=client
    )
    assert result["verdict"] == "PASS"
    assert result["metrics"]["llm_calls"] == 1
    assert len(store.records("agent", "llm")) == 2
    assert "never-persist-this" not in json.dumps(result)
    assert "benchmark" not in json.dumps(prompts).lower()
    assert all(a["oracle"]["basis"] != "llm" for a in result["assertions"])
    if mode == "one-shot-llm":
        assert "feedback" not in prompts[0]


def test_negative_request_cannot_be_repaired_by_model(tmp_path):
    from test_m3_generation import endpoint, profile

    from app.engine.coverage.targets import targets_for
    from app.engine.generation.case_generator import generate_case
    from app.orchestration.assistance import Assistance

    target = next(t for t in targets_for([endpoint()]) if t.selector.get("mutation") == "missing")
    plan = generate_case(target, endpoint(), profile())["plan"]
    assistance = Assistance(Store(tmp_path), "unused", {})
    patched, reason = assistance.apply(
        plan, target, endpoint(), {"body": {"name": "small", "count": 1}}
    )
    assert patched == plan
    assert "preserved" in reason
