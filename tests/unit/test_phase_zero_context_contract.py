"""Separate unverified subject notes from operator data throughout task launch."""
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError

from backend.api import InitiatePayload, InvestigationContext, run_mission


@pytest.mark.asyncio
async def test_contexts_reach_executor_separately_without_becoming_evidence():
    captured = {}

    async def fake_execute(payload, task_id):
        captured.update(payload)
        return MagicMock(status="completed")

    executor = MagicMock()
    executor.execute_task = fake_execute
    operator = {"rituals": "  kitap, müzik  ", "playlist": "caz", "envies": "öğrenmek"}
    subject = {"rituals": " yürüyüş ", "playlist": "rock", "envies": "bilinmiyor"}
    request = InitiatePayload(
        client_id="context_test", url="", rituals="legacy must not override",
        operator_context=operator, subject_context=subject,
    )
    with patch("backend.api.get_room", return_value={}), \
         patch("backend.api.get_vault", return_value={}), \
         patch("backend.api.get_executor", return_value=executor), \
         patch("backend.api.broadcast_log"), \
         patch("backend.api.broadcast_result"):
        await run_mission(request, "context_task")

    assert captured["operator_context"] == operator
    assert captured["subject_context"] == subject
    assert captured["user_profile"]["private_rituals"] == ["kitap", "müzik"]
    assert captured["user_profile"]["late_night_playlist"] == ["caz"]
    assert captured["user_profile"]["secret_envies"] == ["öğrenmek"]
    assert captured["target_profile"] == {"bio": "", "posts": [], "post_times": [], "images": []}
    assert "yürüyüş" not in str(captured["user_profile"])


@pytest.mark.asyncio
async def test_legacy_fields_remain_operator_context_without_subject_notes():
    captured = {}

    async def fake_execute(payload, task_id):
        captured.update(payload)
        return MagicMock(status="completed")

    executor = MagicMock()
    executor.execute_task = fake_execute
    with patch("backend.api.get_room", return_value={}), \
         patch("backend.api.get_vault", return_value={}), \
         patch("backend.api.get_executor", return_value=executor), \
         patch("backend.api.broadcast_log"), \
         patch("backend.api.broadcast_result"):
        await run_mission(InitiatePayload(client_id="legacy_test", url="", rituals="kitap"))
    assert captured["operator_context"]["rituals"] == "kitap"
    assert captured["subject_context"] is None
    assert captured["user_profile"]["private_rituals"] == ["kitap"]


def test_context_length_bounds_are_not_bypassed():
    with pytest.raises(ValidationError):
        InvestigationContext(rituals="x" * 32_001)
    with pytest.raises(ValidationError):
        InitiatePayload(client_id="x", url="", subject_context={"playlist": "x" * 32_001})


def test_initiate_http_validates_context_and_keeps_consent_gate(monkeypatch):
    """Real HTTP deserialization must not bypass consent or field limits."""
    from fastapi.testclient import TestClient
    from backend import api

    monkeypatch.setattr(api, "_require_minor_clearance", lambda *args, **kwargs: None)
    client = TestClient(api.app)
    payload = {
        "client_id": "phase_zero_http", "url": "",
        "operator_context": {"rituals": "operator data"},
        "subject_context": {"rituals": "subject data"},
    }
    denied = client.post("/api/initiate", json=payload)
    assert denied.status_code == 423
    assert denied.json()["error"]["code"] == "CONSENT_REQUIRED"
    oversized = client.post("/api/initiate", json={
        **payload, "subject_consent": True,
        "subject_context": {"rituals": "x" * 32_001},
    })
    assert oversized.status_code == 422
