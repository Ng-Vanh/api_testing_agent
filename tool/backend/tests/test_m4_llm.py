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


def reply(content, finish="stop"):
    return httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={"choices": [{"message": {"content": content}, "finish_reason": finish}]},
        )
    )


def test_reasoning_effort_is_sent_only_when_configured(monkeypatch):
    monkeypatch.setenv("TEST_MODEL_KEY", "private-key")
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    for effort in (None, "low"):
        client = LLMClient(
            config().model_copy(update={"reasoning_effort": effort}),
            transport=httpx.MockTransport(handler),
        )
        client.complete({}, lambda text, finished: text)
    assert "reasoning_effort" not in seen[0]
    assert seen[1]["reasoning_effort"] == "low"


@pytest.mark.parametrize("text", ['{"a":1}', '```json\n{"a":1}\n```', '```\n{"a":1}```  '])
def test_a_markdown_fence_around_the_reply_is_removed(monkeypatch, text):
    monkeypatch.setenv("TEST_MODEL_KEY", "private-key")
    client = LLMClient(config(), transport=reply(text))
    assert client.complete({}, lambda body, finished: json.loads(body)) == {"a": 1}


def test_truncated_replies_are_rejected_unless_the_caller_can_use_them(monkeypatch):
    monkeypatch.setenv("TEST_MODEL_KEY", "private-key")
    client = LLMClient(config(), transport=reply('{"a":', "length"))
    with pytest.raises(ValueError, match="complete proposal"):
        client.complete({}, lambda text, finished: text)
    assert client.complete({}, lambda *args: args, accept_truncated=True) == ('{"a":', False)


def test_secrets_in_the_context_are_redacted_before_sending(monkeypatch):
    monkeypatch.setenv("TEST_MODEL_KEY", "private-key")
    seen = []

    def handler(request):
        seen.append(request.content.decode())
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    client = LLMClient(config(), transport=httpx.MockTransport(handler))
    client.complete({"password": "hunter2-value"}, lambda text, finished: text)
    assert "hunter2-value" not in seen[0]
