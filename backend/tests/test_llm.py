"""Claude client behaviour against a mock transport; no network."""

import json

import anthropic
import pytest

import advisor.llm
from advisor.contracts import Review

try:
    import httpx2 as httpx
except ImportError:
    import httpx

VALID = '{"verdicts":[],"summary_supported":true,"summary_reason":"r"}'


def stream(text, stop):
    message = {"id": "m", "type": "message", "role": "assistant", "model": "claude-opus-5-5", "content": [],
               "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 0}}
    events = [
        {"type": "message_start", "message": message},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
         "usage": {"output_tokens": 1}},
        {"type": "message_stop"},
    ]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)


def call(monkeypatch, text, stop):
    sent = {}

    def handler(request):
        sent.update(json.loads(request.content))
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=stream(text, stop))

    real = anthropic.Anthropic
    monkeypatch.setattr(advisor.llm.anthropic, "Anthropic", lambda **kw: real(
        api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw))
    return advisor.llm.ClaudeLLM("claude-opus-5-5").complete("system", {}, Review), sent


def test_requests_strict_schema(monkeypatch):
    result, sent = call(monkeypatch, VALID, "end_turn")
    assert result.summary_supported
    assert sent["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert sent["model"] == "claude-opus-5-5" and sent["fallbacks"] == "default"


@pytest.mark.parametrize("text,stop,error", [
    ("", "refusal", advisor.llm.AgentRefusal),
    ('{"verdicts":[', "max_tokens", advisor.llm.AgentOutputError),
    ('{"extra":1}', "end_turn", advisor.llm.AgentOutputError),
])
def test_bad_responses(monkeypatch, text, stop, error):
    with pytest.raises(error):
        call(monkeypatch, text, stop)
