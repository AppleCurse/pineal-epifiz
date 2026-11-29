"""Verify USE_LOCAL_LLM routes cloud model aliases to LOCAL_LLM_MODEL."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from agent_core.services.llm_gateway import LLMGateway


def test_use_local_llm_maps_cloud_models_to_local_model(monkeypatch):
    """When USE_LOCAL_LLM=true and route is None, cloud IDs map to LOCAL_LLM_MODEL."""
    monkeypatch.setenv("USE_LOCAL_LLM", "true")
    monkeypatch.setenv("LOCAL_LLM_MODEL", "qwen2.5:1.5b")
    monkeypatch.setenv("LOCAL_LLM_URL", "http://127.0.0.1:11434/v1")

    gw = LLMGateway()
    assert gw.use_local is True
    assert gw.local_model == "qwen2.5:1.5b"

    captured: list[str] = []

    class _FakeCompletions:
        async def create(self, **kwargs):
            captured.append(kwargs["model"])
            return SimpleNamespace(
                id="local-test-1",
                model=kwargs["model"],
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content='{"ok": true}', tool_calls=None),
                        finish_reason="stop",
                    )
                ],
                usage=SimpleNamespace(prompt_tokens=5, completion_tokens=3, total_tokens=8),
            )

    gw.local_client = SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))

    result = asyncio.run(
        gw.chat_completion(
            model="deepseek/deepseek-v4-pro",
            messages=[{"role": "user", "content": "test"}],
        )
    )
    assert captured == ["qwen2.5:1.5b"]
    assert result.response.choices[0].message.content == '{"ok": true}'


def test_use_local_llm_query_maps_cloud_models_to_local_model(monkeypatch):
    """When USE_LOCAL_LLM=true, LLMGateway.query() also routes cloud aliases to LOCAL_LLM_MODEL."""
    monkeypatch.setenv("USE_LOCAL_LLM", "true")
    monkeypatch.setenv("LOCAL_LLM_MODEL", "qwen2.5:1.5b")
    monkeypatch.setenv("LOCAL_LLM_URL", "http://127.0.0.1:11434/v1")

    gw = LLMGateway()
    gw.set_key("local", unlock_live=True)
    captured: list[str] = []

    class _FakeCompletions:
        async def create(self, **kwargs):
            captured.append(kwargs["model"])
            return SimpleNamespace(
                id="local-query-1",
                model=kwargs["model"],
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content='{"ok": true}', tool_calls=None),
                        finish_reason="stop",
                    )
                ],
                usage=SimpleNamespace(prompt_tokens=5, completion_tokens=3, total_tokens=8),
            )

    gw.local_client = SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))

    result = asyncio.run(
        gw.query(
            prompt="hello",
            model="openai/gpt-oss-120b",
        )
    )
    assert captured == ["qwen2.5:1.5b"]
    assert result == '{"ok": true}'
