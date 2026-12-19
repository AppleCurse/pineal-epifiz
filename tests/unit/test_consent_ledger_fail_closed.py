"""Task dispatch must stop if its consent record cannot be written."""
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from backend import api
from agent_core.services import consent_ledger


@pytest.fixture
def gated_room(monkeypatch):
    room = {"mission_tasks": {}, "vault": {}}
    monkeypatch.setattr(api, "_require_minor_clearance", lambda *a, **kw: None)
    monkeypatch.setattr(api, "_require_vault_open", lambda *a, **kw: None)
    monkeypatch.setattr(api, "get_room", lambda *a: room)
    monkeypatch.setattr(api, "get_executor", lambda *a: MagicMock())
    monkeypatch.setattr(api, "_active_tasks_full", lambda *a: False)
    monkeypatch.setattr(api, "_record_task_owner", MagicMock())
    monkeypatch.setattr(api, "_lifecycle", MagicMock())
    monkeypatch.setattr(api, "HAS_AGENT_RACK", False)
    monkeypatch.setattr(api, "run_mission", AsyncMock())
    return room


def test_http_initiate_rejects_ledger_write_failure(monkeypatch, gated_room):
    def fail(**kwargs):
        raise OSError("disk unavailable")
    monkeypatch.setattr(consent_ledger, "record_consent_entry", fail)
    with TestClient(api.app) as client:
        response = client.post("/api/initiate", json={"client_id": "ledger_test", "url": "https://example.com", "subject_consent": True})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "CONSENT_LEDGER_UNAVAILABLE"
    assert not gated_room["mission_tasks"]
    api.run_mission.assert_not_called()
    api._record_task_owner.assert_not_called()
    api._lifecycle.assert_not_called()


def test_aspasia_dispatch_rejects_ledger_write_failure(monkeypatch, gated_room):
    def fail(**kwargs):
        raise OSError("disk unavailable")
    monkeypatch.setattr(consent_ledger, "record_consent_entry", fail)
    result = api._aspasia_command_dispatch({"client_id": "ledger_test", "target_url": "https://example.com", "subject_consent": True})
    assert result is None
    assert not gated_room["mission_tasks"]
    api.run_mission.assert_not_called()
    api._record_task_owner.assert_not_called()
    api._lifecycle.assert_not_called()


def test_http_initiate_dispatches_after_successful_ledger_write(monkeypatch, gated_room):
    record = MagicMock(return_value={})
    monkeypatch.setattr(consent_ledger, "record_consent_entry", record)
    with TestClient(api.app) as client:
        response = client.post("/api/initiate", json={"client_id": "ledger_test", "url": "https://example.com", "subject_consent": True})
    assert response.status_code == 200
    assert response.json()["status"] == "started"
    record.assert_called_once()
    api.run_mission.assert_called_once()
    api._record_task_owner.assert_called_once()


def test_http_initiate_stops_if_task_ownership_cannot_be_recorded(monkeypatch, gated_room):
    monkeypatch.setattr(consent_ledger, "record_consent_entry", MagicMock())
    api._record_task_owner.return_value = False
    with TestClient(api.app) as client:
        response = client.post("/api/initiate", json={"client_id": "ledger_test", "url": "https://example.com", "subject_consent": True})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "TASK_OWNERSHIP_UNAVAILABLE"
    assert not gated_room["mission_tasks"]
    api.run_mission.assert_not_called()
    api._lifecycle.assert_not_called()


def test_aspasia_dispatch_stops_if_task_ownership_cannot_be_recorded(monkeypatch, gated_room):
    monkeypatch.setattr(consent_ledger, "record_consent_entry", MagicMock())
    api._record_task_owner.return_value = False
    assert api._aspasia_command_dispatch({"client_id": "ledger_test", "target_url": "https://example.com", "subject_consent": True}) is None
    api.run_mission.assert_not_called()
    api._lifecycle.assert_not_called()
