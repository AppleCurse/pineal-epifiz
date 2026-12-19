"""Real Chromium browser smoke test for the built UnifiedPinealCockpit UI."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DIST_INDEX = REPO_ROOT / "frontend" / "dist" / "index.html"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_health(url: str, proc: subprocess.Popen[bytes], timeout_s: float = 20.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"uvicorn exited early with code {proc.returncode}")
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise TimeoutError(f"uvicorn did not become healthy at {url} within {timeout_s}s")


def test_cockpit_renders_and_interacts_cleanly_in_chromium():
    """Serve built frontend/dist via uvicorn and verify live cockpit interactions."""
    if not DIST_INDEX.is_file():
        pytest.skip("frontend/dist/index.html is not built in this environment")

    playwright_sync = pytest.importorskip("playwright.sync_api")
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    env = dict(os.environ)
    env["PINEAL_ENV"] = "development"

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.api:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_health(f"{base_url}/health", proc)

        with playwright_sync.sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception as exc:
                pytest.skip(f"Chromium binary unavailable: {exc}")
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 960})
                console_errors: list[str] = []
                page_errors: list[str] = []
                server_errors: list[str] = []

                page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
                page.on("pageerror", lambda err: page_errors.append(str(err)))
                page.on(
                    "response",
                    lambda res: server_errors.append(f"{res.status} {res.url}")
                    if "/api/" in res.url and res.status >= 500
                    else None,
                )

                response = page.goto(base_url, wait_until="networkidle", timeout=20000)
                assert response is not None
                assert "script-src 'self'" in response.headers["content-security-policy"]
                # An injected inline script must not execute under the delivered CSP.
                page.evaluate("""() => {
                  const script = document.createElement('script');
                  script.textContent = 'window.__csp_injected = true';
                  document.head.appendChild(script);
                }""")
                assert page.evaluate("window.__csp_injected === undefined")
                # The expected CSP violation logs an error; later UI errors remain failures.
                console_errors.clear()
                assert "PINEAL" in page.title()
                root_text = page.locator("#app").inner_text().strip()
                assert len(root_text) > 100

                # Interactive controls on the current UnifiedPinealCockpit
                page.get_by_role("button", name="TELEMETRİYİ GÖSTER").click()
                page.locator("button[data-tab='cross']").click()
                page.get_by_role("button", name="Kullanım Koşulları & KVKK").click()

                assert console_errors == [], f"Console errors: {console_errors}"
                assert page_errors == [], f"Page errors: {page_errors}"
                assert server_errors == [], f"API 5xx responses: {server_errors}"
            finally:
                browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
