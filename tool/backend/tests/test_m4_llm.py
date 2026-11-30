import json

import httpx
import pytest

from app.adapters.llm import LLMClient, LLMConfig


def config():
    return LLMConfig(
        base_url="https://api.openai.com/v1",
        model="configured-test-model",
        api_key_env="TEST_MODEL_KEY",
    )


def test_model_output_validated_allowlisted_and_budgeted(monkeypatch):
    monkeypatch.setenv("TEST_MODEL_KEY", "private-key")
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "target_ids": ["t1"],
                                    "reason": "uncovered target",
                                    "request_template": None,
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 20, "completion_tokens": 10},
            },
        )

    client = LLMClient(
        config(), max_calls=1, token_budget=5000, transport=httpx.MockTransport(handler)
    )
    result = client.propose({"targets": [{"target_id": "t1"}]}, allowed_ids={"t1"})
    assert result.target_ids == ["t1"]
    assert client.usage["calls"] == 1 and client.usage["tokens"] == 30
    assert "private-key" not in json.dumps(seen)
    with pytest.raises(ValueError, match="budget"):
        client.propose({}, allowed_ids={"t1"})


@pytest.mark.parametrize(
    "content",
    [
        '{"target_ids":["hidden"],"reason":"x","request_template":null}',
        '{"target_ids":["t1"],"oracle":{"approved":true}}',
        "not json",
    ],
)
def test_invalid_or_privileged_model_output_is_rejected(content, monkeypatch):
    monkeypatch.setenv("TEST_MODEL_KEY", "private-key")
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"choices": [{"message": {"content": content}}]})
    )
    client = LLMClient(config(), transport=transport)
    with pytest.raises(ValueError):
        client.propose({}, allowed_ids={"t1"})


def test_timeout_is_recorded_without_retries_or_secret_leak(monkeypatch):
    monkeypatch.setenv("TEST_MODEL_KEY", "private-key")

    def fail(request):
        raise httpx.ReadTimeout("private-key", request=request)

    client = LLMClient(config(), transport=httpx.MockTransport(fail))
    with pytest.raises(ValueError, match="ReadTimeout"):
        client.propose({}, allowed_ids={"t1"})
    assert client.usage["calls"] == 1
    assert "private-key" not in json.dumps(client.events)
