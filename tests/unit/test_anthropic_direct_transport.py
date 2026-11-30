"""Unit tests for direct Anthropic (/v1/messages) transport in LLMGateway."""

from __future__ import annotations

import httpx
import pytest
from pydantic import BaseModel

from agent_core.services.llm_gateway import LLMGateway


class _SampleSchema(BaseModel):
    verdict: str
    score: int


@pytest.mark.asyncio
async def test_anthropic_direct_route_offered_and_executes_messages_api(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-direct-0001")
    monkeypatch.setenv("PINEAL_ALLOW_PAID_ESCALATION", "1")
    monkeypatch.setenv("LIVE_LLM_E2E", "1")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("NINEROUTER_API_KEY", raising=False)

    gw = LLMGateway()
    variants = gw.agent_route_variants("claude-sonnet-4-6")
    anthropic_routes = [r for r in variants if r is not None and r.provider_id == "anthropic"]
    assert len(anthropic_routes) == 1
    route = anthropic_routes[0]
    assert route.protocol == "anthropic_messages"
    assert route.model == "claude-sonnet-4-6"

    captured: dict = {}

    class _MockAsyncClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, *, json=None, headers=None, timeout=None):
            captured["url"] = url
            captured["json"] = json
            captured["headers"] = headers
            req = httpx.Request("POST", url)
            return httpx.Response(
                200,
                request=req,
                json={
                    "id": "msg_test_1",
                    "type": "message",
                    "role": "assistant",
                    "model": "claude-sonnet-4-6",
                    "content": [{"type": "text", "text": "ANTHROPIC_DIRECT_OK"}],
                    "stop_reason": "end_turn",
                    "usage": {"input_tokens": 12, "output_tokens": 4},
                },
            )

    monkeypatch.setattr("agent_core.services.llm_gateway.open_client", lambda **_: _MockAsyncClient())

    out = await gw.query(
        "Merhaba test",
        model="claude-sonnet-4-6",
        system_prompt="Kisa cevap ver.",
        route=route,
    )
    assert out == "ANTHROPIC_DIRECT_OK"
    assert captured["url"] == "https://api.anthropic.com/v1/messages"
    assert captured["headers"]["x-api-key"] == "sk-ant-test-direct-0001"
    assert captured["headers"]["anthropic-version"] == "2023-06-01"
    assert captured["json"]["system"] == "Kisa cevap ver."
    assert captured["json"]["model"] == "claude-sonnet-4-6"
    assert captured["json"]["messages"] == [{"role": "user", "content": [{"type": "text", "text": "Merhaba test"}]}]

    rec = gw.call_log[-1]
    assert rec["provider"] == "anthropic"
    assert rec["model"] == "claude-sonnet-4-6"
    assert rec["prompt_tokens"] == 12
    assert rec["completion_tokens"] == 4


@pytest.mark.asyncio
async def test_anthropic_direct_query_json(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-direct-0002")
    monkeypatch.setenv("PINEAL_ALLOW_PAID_ESCALATION", "1")
    monkeypatch.setenv("LIVE_LLM_E2E", "1")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("NINEROUTER_API_KEY", raising=False)

    gw = LLMGateway()
    route = [r for r in gw.agent_route_variants("claude-sonnet-4-6") if r is not None and r.provider_id == "anthropic"][0]

    class _MockAsyncClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, *, json=None, headers=None, timeout=None):
            req = httpx.Request("POST", url)
            return httpx.Response(
                200,
                request=req,
                json={
                    "id": "msg_test_2",
                    "type": "message",
                    "role": "assistant",
                    "model": "claude-sonnet-4-6",
                    "content": [{"type": "text", "text": '{"verdict": "ok", "score": 9}'}],
                    "stop_reason": "end_turn",
                    "usage": {"input_tokens": 20, "output_tokens": 10},
                },
            )

    monkeypatch.setattr("agent_core.services.llm_gateway.open_client", lambda **_: _MockAsyncClient())

    parsed = await gw.query_json("Analiz et", _SampleSchema, model="claude-sonnet-4-6", route=route)
    assert parsed.verdict == "ok"
    assert parsed.score == 9


def test_arena_direct_route_and_router_substitution_allowed(monkeypatch):
    from agent_core.services.final_routing_policy import model_substitution_allowed

    monkeypatch.setenv("ARENA_API_KEY", "sk-arena-test-0001")
    monkeypatch.setenv("PINEAL_ALLOW_PAID_ESCALATION", "1")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("NINEROUTER_API_KEY", raising=False)

    gw = LLMGateway()
    variants = gw.agent_route_variants("claude-coding-router-preview")
    arena_routes = [r for r in variants if r is not None and r.provider_id == "arena"]
    assert len(arena_routes) == 1
    assert arena_routes[0].base_url == "https://api.arena.ai/v1"
    assert arena_routes[0].protocol == "openai_chat"
    assert model_substitution_allowed("claude-coding-router-preview", "arena-router") is True
    assert model_substitution_allowed("coding-router-preview", "arena-router") is True
    assert model_substitution_allowed("gpt-6.2-astra", "arena-router") is False

