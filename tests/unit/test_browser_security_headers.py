"""The backend and static edge distribution share a restrictive browser policy."""
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api import BROWSER_CONTENT_SECURITY_POLICY, app


def test_security_policy_on_success_and_auth_rejection(monkeypatch):
    monkeypatch.setenv("PINEAL_TOKEN", "test-key")
    with TestClient(app) as client:
        for response in (client.get("/health"), client.get("/api/vault/status?client_id=csp_test")):
            assert response.headers["content-security-policy"] == BROWSER_CONTENT_SECURITY_POLICY
            assert response.headers["x-content-type-options"] == "nosniff"
            assert response.headers["referrer-policy"] == "no-referrer"
        assert client.get("/api/vault/status?client_id=csp_test").status_code == 401
    directives = dict(part.strip().split(" ", 1) for part in BROWSER_CONTENT_SECURITY_POLICY.split(";"))
    assert directives["script-src"] == "'self'"
    assert directives["object-src"] == "'none'"
    assert directives["connect-src"] == "'self'"
    assert directives["frame-ancestors"] == "'none'"
    assert "blob:" in directives["img-src"]
    assert "'unsafe-inline'" not in directives["script-src"]
    assert "'unsafe-eval'" not in BROWSER_CONTENT_SECURITY_POLICY


def test_cloudflare_static_policy_matches_backend():
    headers = Path("frontend/public/_headers").read_text(encoding="utf-8")
    assert f"Content-Security-Policy: {BROWSER_CONTENT_SECURITY_POLICY}" in headers
    assert "X-Content-Type-Options: nosniff" in headers
    assert "Referrer-Policy: no-referrer" in headers
