"""[P0 · PREFLIGHT] Çağrı/görev bazlı token ve maliyet tavanı.

Kilitlenen sözleşme:
  * Tahmini girdi token'ı ``PINEAL_MAX_PROMPT_TOKENS_PER_CALL``'u aşan çağrı
    AĞA HİÇ ÇIKMAZ (650k-token sıçraması), rezervasyon bırakmaz, telemetriye
    ``PROMPT_TOKEN_CAP_EXCEEDED`` yazar ve zincir bir sonraki modele düşmez.
  * En kötü durum rezervasyonu ``PINEAL_MAX_COST_PER_CALL_USD``'u aşan çağrı
    reddedilir (``CALL_COST_CAP_EXCEEDED``).
  * Aynı ``capture_calls(task_id=...)`` altında harcanan + rezerve maliyet
    ``PINEAL_MAX_COST_PER_TASK_USD``'u aşamaz (``TASK_COST_CAP_EXCEEDED``);
    başka bir görev etkilenmez.
"""

from __future__ import annotations

import httpx
import pytest
from openai import AsyncOpenAI

from agent_core.services.llm_gateway import (
    CallCostCapExceeded,
    LLMGateway,
    PromptTokenCapExceeded,
    SpendCapExceeded,
    TaskCostCapExceeded,
    _is_fallback_allowed,
    estimate_prompt_tokens,
)

MODEL = "upstage/solar-pro4"


def _gateway(handler, monkeypatch, **env) -> LLMGateway:
    monkeypatch.setenv("LIVE_LLM_E2E", "1")
    monkeypatch.setenv("PINEAL_RESPONSE_CACHE", "0")
    monkeypatch.delenv("USE_LOCAL_LLM", raising=False)
    for key in (
        "PINEAL_MAX_PROMPT_TOKENS_PER_CALL",
        "PINEAL_MAX_COST_PER_CALL_USD",
        "PINEAL_MAX_COST_PER_TASK_USD",
    ):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, str(value))
    gw = LLMGateway()
    gw.set_key("sk-or-v1-test", unlock_live=True)
    gw.client = AsyncOpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key="sk-or-v1-test",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        max_retries=0,
    )
    return gw


def _counting_handler(calls, usage=None):
    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        body = {"choices": [{"message": {"content": "ok"}}]}
        if usage is not None:
            body["usage"] = usage
        return httpx.Response(200, json=body)

    return handler


def test_estimate_is_upward_biased_and_counts_images():
    assert estimate_prompt_tokens("") == 64
    assert estimate_prompt_tokens("abcdef") == 2 + 64
    assert estimate_prompt_tokens("a" * 7) == 3 + 64  # ceil
    assert estimate_prompt_tokens("x", image_count=2, image_token_reserve=100) == 1 + 64 + 200


def test_defaults_are_enabled_and_reported(monkeypatch):
    gw = _gateway(_counting_handler({"n": 0}), monkeypatch)
    status = gw.budget_status()
    assert status["max_prompt_tokens_per_call"] == LLMGateway.DEFAULT_MAX_PROMPT_TOKENS_PER_CALL > 0
    assert status["call_cost_cap_usd"] == LLMGateway.DEFAULT_MAX_COST_PER_CALL_USD > 0
    assert status["task_cost_cap_usd"] == LLMGateway.DEFAULT_MAX_COST_PER_TASK_USD > 0


@pytest.mark.asyncio
async def test_oversized_prompt_never_reaches_network(monkeypatch):
    calls = {"n": 0}
    gw = _gateway(_counting_handler(calls), monkeypatch, PINEAL_MAX_PROMPT_TOKENS_PER_CALL=1000)
    with pytest.raises(PromptTokenCapExceeded, match="PROMPT_TOKEN_CAP_EXCEEDED"):
        await gw.query("ğ" * 10_000, model=MODEL)
    assert calls["n"] == 0
    status = gw.budget_status()
    assert status["active_reservations"] == 0 and status["reserved_usd"] == 0
    assert gw.call_log[-1]["error"] == "PROMPT_TOKEN_CAP_EXCEEDED"
    # Zincir aynı devasa prompt'u başka modele taşımaz.
    assert _is_fallback_allowed(PromptTokenCapExceeded("x"), json_mode=True) is False
    assert isinstance(PromptTokenCapExceeded("x"), SpendCapExceeded)


@pytest.mark.asyncio
async def test_prompt_cap_can_be_disabled(monkeypatch):
    calls = {"n": 0}
    gw = _gateway(_counting_handler(calls), monkeypatch, PINEAL_MAX_PROMPT_TOKENS_PER_CALL=0)
    assert await gw.query("a" * 9_000, model=MODEL) == "ok"
    assert calls["n"] == 1


@pytest.mark.asyncio
async def test_chat_completion_prompt_cap(monkeypatch):
    calls = {"n": 0}
    gw = _gateway(_counting_handler(calls), monkeypatch, PINEAL_MAX_PROMPT_TOKENS_PER_CALL=500)
    with pytest.raises(PromptTokenCapExceeded):
        await gw.chat_completion(
            messages=[{"role": "user", "content": [{"type": "text", "text": "z" * 5_000}]}],
            model=MODEL,
        )
    assert calls["n"] == 0
    assert gw.budget_status()["active_reservations"] == 0


@pytest.mark.asyncio
async def test_call_cost_cap_rejects_before_dispatch(monkeypatch):
    calls = {"n": 0}
    gw = _gateway(_counting_handler(calls), monkeypatch, PINEAL_MAX_COST_PER_CALL_USD="0.000001")
    with pytest.raises(CallCostCapExceeded, match="CALL_COST_CAP_EXCEEDED"):
        await gw.query("ping", model=MODEL)
    assert calls["n"] == 0
    assert gw.budget_status()["active_reservations"] == 0
    assert gw.call_log[-1]["error"] == "CALL_COST_CAP_EXCEEDED"


@pytest.mark.asyncio
async def test_task_cost_cap_is_scoped_per_task(monkeypatch):
    calls = {"n": 0}
    # Her çağrı gözlenen kullanımla ~1M girdi token'ı = tablo "in" fiyatı kadar.
    rate_in = LLMGateway.MODEL_PRICING[MODEL]["in"]
    gw = _gateway(
        _counting_handler(calls, usage={"prompt_tokens": 1_000_000, "completion_tokens": 0}),
        monkeypatch,
        PINEAL_MAX_COST_PER_TASK_USD=str(rate_in * 1.0001),
    )
    with gw.capture_calls("task-A", "depth_analyst"):
        assert await gw.query("ping", model=MODEL) == "ok"
        assert gw.task_spend_usd("task-A") == pytest.approx(rate_in)
        with pytest.raises(TaskCostCapExceeded, match="TASK_COST_CAP_EXCEEDED"):
            await gw.query("ping-2", model=MODEL)
    assert calls["n"] == 1, "tavanı aşan ikinci çağrı ağa çıkmamalı"
    assert gw.budget_status()["active_reservations"] == 0

    # Başka görev kendi bütçesiyle çalışır.
    with gw.capture_calls("task-B", "depth_analyst"):
        assert await gw.query("ping-3", model=MODEL) == "ok"
    assert calls["n"] == 2
    assert gw.task_spend_usd("task-B") == pytest.approx(rate_in)


@pytest.mark.asyncio
async def test_calls_without_task_scope_ignore_task_cap(monkeypatch):
    calls = {"n": 0}
    gw = _gateway(
        _counting_handler(calls, usage={"prompt_tokens": 1_000_000, "completion_tokens": 0}),
        monkeypatch,
        PINEAL_MAX_COST_PER_TASK_USD="0.000001",
    )
    assert await gw.query("ping", model=MODEL) == "ok"
    assert calls["n"] == 1
