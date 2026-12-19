"""Personal-data scanners require an explicit consent declaration."""
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from backend import api


@pytest.mark.parametrize("path,subject,module,func", [
    ("/api/experimental/maigret/scan", {"username": "example"}, "agent_core.services.maigret_scanner", "scan_username"),
    ("/api/experimental/holehe/scan", {"email": "example@example.org"}, "agent_core.services.holehe_scanner", "scan_email"),
])
def test_scanner_consent_http_gate(monkeypatch, path, subject, module, func):
    import importlib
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
