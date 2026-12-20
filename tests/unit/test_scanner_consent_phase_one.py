"""Personal-data scanners require an explicit consent declaration."""
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from backend import api


@pytest.mark.parametrize("path,subject,module,func", [
    ("/api/experimental/maigret/scan", {"username": "example"}, "agent_core.services.maigret_scanner", "scan_username"),
    ("/api/experimental/holehe/scan", {"email": "example@example.org"}, "agent_core.services.holehe_scanner", "scan_email"),
])
def test_scanner_consent_http_gate(monkeypatch, tmp_path, path, subject, module, func):
    import importlib
    from agent_core.services.consent_ledger import hash_subject, read_consent_entries
    monkeypatch.setenv("PINEAL_CONSENT_LEDGER_PATH", str(tmp_path / "consent.jsonl"))
    monkeypatch.setattr(api, "_require_minor_clearance", lambda *args, **kwargs: None)
    monkeypatch.setattr(api, "_require_vault_open", lambda *args, **kwargs: None)
    scanner = AsyncMock(return_value=MagicMock(available=True, model_dump=lambda: {"available": True}))
    monkeypatch.setattr(importlib.import_module(module), func, scanner)
    with TestClient(api.app) as client:
        for declaration in ({}, {"subject_consent": False}):
            response = client.post(path, json={**subject, **declaration})
            assert response.status_code == 423
            assert response.json()["error"]["code"] == "CONSENT_REQUIRED"
            scanner.assert_not_awaited()
        invalid = client.post(path, json={**subject, "subject_consent": "true"})
        assert invalid.status_code == 422
        scanner.assert_not_awaited()
        allowed = client.post(path, json={**subject, "subject_consent": True})
        assert allowed.status_code == 200
        assert allowed.json()["available"] is True
        scanner.assert_awaited_once()
        entries = read_consent_entries()
        assert len(entries) == 1
        assert entries[0]["subject_sha256"] == hash_subject(next(iter(subject.values())))
        assert entries[0]["channel"] in ("maigret_scan", "holehe_scan")
        assert next(iter(subject.values())) not in (tmp_path / "consent.jsonl").read_text()


@pytest.mark.parametrize("path,subject,module,func", [
    ("/api/experimental/maigret/scan", {"username": "example"}, "agent_core.services.maigret_scanner", "scan_username"),
    ("/api/experimental/holehe/scan", {"email": "example@example.org"}, "agent_core.services.holehe_scanner", "scan_email"),
])
def test_scanner_does_not_run_when_ledger_unavailable(monkeypatch, tmp_path, path, subject, module, func):
    import importlib
    blocked = tmp_path / "file"
    blocked.write_text("not a directory")
    monkeypatch.setenv("PINEAL_CONSENT_LEDGER_PATH", str(blocked / "consent.jsonl"))
    monkeypatch.setattr(api, "_require_minor_clearance", lambda *args, **kwargs: None)
    monkeypatch.setattr(api, "_require_vault_open", lambda *args, **kwargs: None)
    scanner = AsyncMock()
    monkeypatch.setattr(importlib.import_module(module), func, scanner)
    with TestClient(api.app) as client:
        response = client.post(path, json={**subject, "subject_consent": True})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "CONSENT_LEDGER_UNAVAILABLE"
    scanner.assert_not_awaited()


def test_scanner_consent_helper_fails_closed_if_room_unavailable():
    from backend.security.scanner_consent import record_scanner_consent

    def unavailable(_client_id):
        raise OSError("room unavailable")

    result = record_scanner_consent("room", "target", "maigret_scan", unavailable, lambda: None, lambda: "task")
    assert result is not None and result.status_code == 503
