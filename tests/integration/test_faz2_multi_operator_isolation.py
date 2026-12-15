"""[FAZ 2] Çoklu operatör (Alice vs Bob) HTTP ve WebSocket izolasyon testleri.

Mevcut ``test_room_ownership_idor.py`` ve ``test_task_ownership.py`` üzerine:
  1. WebSocket ``/ws/{client_id}`` çoklu operatör izolasyonu (1008 reddi).
  2. MemoryCrystal HTTP uçları (``/api/memory/{target}``, ``/recall``) izolasyonu.
  3. Rapor uçları (``/api/report/list``, ``/api/report/file/{filename}``) IDOR koruması.
  4. ``/api/scraper/authorize-alternative`` çapraz operatör ele geçirme koruması.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from agent_core.services import memory_crystal
from backend import api

ROOT_TOKEN = "prod-root-token-value-faz2"
ALICE_TOKEN = "alice-operator-token-faz2"
BOB_TOKEN = "bob-operator-token-faz2"
OPERATOR_TOKENS = f"alice:{ALICE_TOKEN},bob:{BOB_TOKEN}"


@pytest.fixture()
def multi_op(monkeypatch, tmp_path):
    monkeypatch.setenv("PINEAL_ENV", "production")
    monkeypatch.setenv("PINEAL_TOKEN", ROOT_TOKEN)
    monkeypatch.setenv("PINEAL_OPERATOR_TOKENS", OPERATOR_TOKENS)
    monkeypatch.setenv("OPENROUTER_MAX_SPEND_USD", "50")
    monkeypatch.setenv("PINEAL_MAX_SPEND_USD", "50")
    monkeypatch.setenv("PINEAL_CRYSTAL_DIR", str(tmp_path / "crystals"))
    monkeypatch.setenv("PINEAL_REPORT_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("PINEAL_TASK_OWNER_PATH", str(tmp_path / "task_owners.json"))
    monkeypatch.setenv("ENABLE_REPORT_FACTORY", "1")
    api.app.state.rooms.clear()
    yield tmp_path
    api.app.state.rooms.clear()


def _headers(token: str) -> dict[str, str]:
    return {"X-API-Key": token}


def _open_vault_for(room: dict) -> None:
    room["vault"] = {"or_key": "sk-or-test-faz2", "use_local": True}
    room["minor_cleared"] = True


def test_websocket_room_is_isolated_between_operators(multi_op):
    with TestClient(api.app) as client:
        with client.websocket_connect("/ws/faz2_ws_room") as ws_alice:
            ws_alice.send_json({"type": "auth", "token": ALICE_TOKEN})
            assert ws_alice.receive_json() == {"type": "auth_ok"}

            with pytest.raises(WebSocketDisconnect) as exc:
                with client.websocket_connect("/ws/faz2_ws_room") as ws_bob:
                    ws_bob.send_json({"type": "auth", "token": BOB_TOKEN})
                    ws_bob.receive_json()
            assert exc.value.code == 1008


def test_memory_crystal_http_endpoints_isolate_operators(multi_op):
    memory_crystal.crystallize(
        target="hedef_faz2",
        task_id="task_alice_01",
        evidence=[{
            "evidence_id": "ev_" + "a" * 20,
            "epistemic_type": "observation",
            "source_engine": "twscrape",
            "content": "Alice gizli gozlem verisi",
            "provenance_refs": ["https://x.com/hedef_faz2/status/1"],
        }],
        operator="alice",
    )

    with TestClient(api.app) as client:
        r_alice = client.get("/api/memory/hedef_faz2", headers=_headers(ALICE_TOKEN))
        assert r_alice.status_code == 200
        assert r_alice.json()["available"] is True
        assert r_alice.json()["fragment_count"] == 1

        r_alice_rec = client.get(
            "/api/memory/hedef_faz2/recall?query=gizli", headers=_headers(ALICE_TOKEN)
        )
        assert r_alice_rec.status_code == 200
        assert len(r_alice_rec.json()["hits"]) == 1

        r_bob = client.get("/api/memory/hedef_faz2", headers=_headers(BOB_TOKEN))
        assert r_bob.status_code == 200
        assert r_bob.json()["available"] is False
        assert r_bob.json()["fragment_count"] == 0

        r_bob_rec = client.get(
            "/api/memory/hedef_faz2/recall?query=gizli", headers=_headers(BOB_TOKEN)
        )
        assert r_bob_rec.status_code == 200
        assert r_bob_rec.json()["hits"] == []


def test_report_list_and_download_isolate_operators(multi_op):
    with TestClient(api.app) as client:
        # Alice odasını mühürle ve kasa/rıza aç
        assert client.get("/api/tasks?client_id=alice_rep", headers=_headers(ALICE_TOKEN)).status_code == 200
        assert client.get("/api/tasks?client_id=bob_rep", headers=_headers(BOB_TOKEN)).status_code == 200
        _open_vault_for(api.get_room("alice_rep"))
        _open_vault_for(api.get_room("bob_rep"))

        build = client.post(
            "/api/report/build",
            headers=_headers(ALICE_TOKEN),
            json={
                "title": "Alice Gizli Raporu",
                "subject": "hedef_faz2",
                "client_id": "alice_rep",
                "evidence": [{
                    "evidence_id": "ev_" + "b" * 20,
                    "epistemic_type": "observation",
                    "source_engine": "twscrape",
                    "content": "Alice kaniti",
                    "provenance_refs": ["https://x.com/hedef_faz2/status/2"],
                }],
                "formats": ["diagram"],
            },
        )
        assert build.status_code == 200, build.text

        alice_list = client.get("/api/report/list?client_id=alice_rep", headers=_headers(ALICE_TOKEN))
        assert alice_list.status_code == 200
        reports = alice_list.json()["reports"]
        assert len(reports) == 1
        manifest_url = reports[0]["manifest_url"]
        assert manifest_url.startswith("/api/report/file/")

        alice_file = client.get(f"{manifest_url}?client_id=alice_rep", headers=_headers(ALICE_TOKEN))
        assert alice_file.status_code == 200

        bob_list = client.get("/api/report/list?client_id=bob_rep", headers=_headers(BOB_TOKEN))
        assert bob_list.status_code == 200
        assert bob_list.json()["reports"] == []

        bob_file = client.get(f"{manifest_url}?client_id=bob_rep", headers=_headers(BOB_TOKEN))
        assert bob_file.status_code == 403


def test_alternative_authorization_blocks_cross_operator_hijack(multi_op):
    with TestClient(api.app) as client:
        assert client.get("/api/tasks?client_id=alice_auth", headers=_headers(ALICE_TOKEN)).status_code == 200
        assert client.get("/api/tasks?client_id=bob_auth", headers=_headers(BOB_TOKEN)).status_code == 200
        alice_room = api.get_room("alice_auth")
        bob_room = api.get_room("bob_auth")
        _open_vault_for(alice_room)
        _open_vault_for(bob_room)

        pending = {
            "url": "https://ornekblog.org/hedef",
            "task_id": "task-alice-99",
            "operator_id": "alice",
            "requested_at": datetime.now(timezone.utc).isoformat(),
            "alternatives": ["public_web_search", "cross_platform"],
        }
        alice_room["pending_alternative_authorization"] = dict(pending)
        bob_room["pending_alternative_authorization"] = dict(pending)

        # 1) Bob cannot enter Alice's sealed room (403 or fail-closed 423)
        r1 = client.post(
            "/api/scraper/authorize-alternative",
            headers=_headers(BOB_TOKEN),
            json={"client_id": "alice_auth", "alternative": "cross_platform", "approved": True},
        )
        assert r1.status_code in (403, 423)

        # 2) Even if a pending offer owned by Alice were in Bob's room, Bob gets 403
        r2 = client.post(
            "/api/scraper/authorize-alternative",
            headers=_headers(BOB_TOKEN),
            json={"client_id": "bob_auth", "alternative": "cross_platform", "approved": True},
        )
        assert r2.status_code == 403
        assert r2.json()["error"]["code"] == "AUTHORIZATION_OPERATOR_MISMATCH"
        assert "authorized_alternatives" not in bob_room
