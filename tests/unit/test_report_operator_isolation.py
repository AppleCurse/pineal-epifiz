"""Report files and discovery stay inside the authenticated operator scope."""
from pathlib import Path

from fastapi.testclient import TestClient

from agent_core.services import report_factory
from backend import api
from backend.security.principal import bind_principal, reset_principal
from backend.security.task_ownership import record_owner


def test_two_operator_reports_are_separate_over_http(monkeypatch, tmp_path):
    monkeypatch.setenv("PINEAL_ENV", "production")
    monkeypatch.setenv("PINEAL_TOKEN", "root-token-value")
    monkeypatch.setenv("PINEAL_OPERATOR_TOKENS", "alice:alice-token-value,bob:bob-token-value")
    monkeypatch.setenv("OPENROUTER_MAX_SPEND_USD", "50")
    monkeypatch.setenv("PINEAL_MAX_SPEND_USD", "50")
    monkeypatch.setenv("PINEAL_REPORT_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("PINEAL_TASK_OWNERS_DB", str(tmp_path / "owners.db"))
    api.app.state.rooms.clear()
    token = bind_principal("alice")
    try:
        package = report_factory.build_report([], title="Alice özel raporu", subject="alice-only", formats=("markdown",))
        assert package.available
        manifest = Path(package.manifest_path).name
        artifact = Path(package.artifact("markdown").path).name
        assert Path(package.manifest_path).parent == tmp_path / "reports" / "ops" / "alice"
        record_owner(f"report:{manifest}", "alice")
        record_owner(f"report_file:{artifact}", "alice")
    finally:
        reset_principal(token)
    alice = {"X-API-Key": "alice-token-value"}
    bob = {"X-API-Key": "bob-token-value"}
    with TestClient(api.app) as client:
        a_list = client.get("/api/report/list?client_id=alice-report-room", headers=alice)
        b_list = client.get("/api/report/list?client_id=bob-report-room", headers=bob)
        assert a_list.status_code == 200
        assert any(r["manifest_name"] == manifest for r in a_list.json()["reports"])
        assert b_list.status_code == 200
        assert all(r["manifest_name"] != manifest for r in b_list.json()["reports"])
        a_file = client.get(f"/api/report/file/{artifact}?client_id=alice-report-room", headers=alice)
        b_file = client.get(f"/api/report/file/{artifact}?client_id=bob-report-room", headers=bob)
        assert a_file.status_code == 200 and "alice-only" in a_file.text
        assert b_file.status_code in (403, 404) and "alice-only" not in b_file.text
    api.app.state.rooms.clear()
