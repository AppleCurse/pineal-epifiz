"""[OPERATION GENESIS · AK-1] Faz G0 P0 Güvenlik, İzolasyon ve Kapı Kabul Testleri."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from agent_core.safety.minor_gate import MinorCaseContext, MinorCaseLedger, MinorDecision
from agent_core.services import media_forensics as mf
from agent_core.services import speech as speech_svc
from agent_core.services.consent_ledger import record_consent_entry, verify_consent_ledger
from agent_core.utils.vault_path import read_vault_dict, seal_vault_file
from backend import api
from backend.security.principal import bind_principal as bind_operator_principal
from backend.security.principal import reset_principal as reset_operator_principal
from backend.security.task_ownership import MinorCaseStore, record_owner

ROOT_TOKEN = "genesis-root-token-value-123456"
ALICE_TOKEN = "genesis-alice-token-value-123456"
BOB_TOKEN = "genesis-bob-token-value-123456"


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    mem_dir = tmp_path / "memory"
    media_root = tmp_path / "media"
    vault_file = tmp_path / ".pineal_vault.json"
    mem_dir.mkdir(parents=True, exist_ok=True)
    media_root.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("PINEAL_MEMORY_PATH", str(mem_dir))
    monkeypatch.setenv("PINEAL_REPORT_DIR", str(mem_dir / "reports"))
    monkeypatch.setenv("PINEAL_MEDIA_DIR", str(media_root))
    monkeypatch.setenv("PINEAL_VAULT_FILE", str(vault_file))
    monkeypatch.setenv("PINEAL_LEDGER_HMAC_KEY", "genesis-test-hmac-secret-key-32b")
    monkeypatch.delenv("PINEAL_MEDIA_LOCAL_ROOTS", raising=False)
    monkeypatch.delenv("ENABLE_CLOUD_EDGE_TTS", raising=False)

    api._rate_buckets.clear()
    api.app.state.rooms.clear()
    api.app.state.minor_cases.clear()
    yield {
        "tmp_path": tmp_path,
        "mem_dir": mem_dir,
        "media_root": media_root,
        "vault_file": vault_file,
    }
    api._rate_buckets.clear()
    api.app.state.rooms.clear()
    api.app.state.minor_cases.clear()


@pytest.mark.asyncio
async def test_media_forensics_confines_local_paths_and_blocks_cross_operator(
    isolated_env,
):
    # 1) Arbitrary host file (/etc/passwd) rejected
    res_passwd = await mf.fetch_media("/etc/passwd")
    assert res_passwd.available is False
    assert res_passwd.reason == "local_path_forbidden"

    # 2) Operator bob stages a file inside bob's operator-scoped media_dir
    tok_bob = bind_operator_principal("bob")
    try:
        bob_file = mf.media_dir() / "secret_bob.jpg"
        bob_file.parent.mkdir(parents=True, exist_ok=True)
        bob_file.write_bytes(b"\xff\xd8\xff\xd9")
        res_bob = await mf.fetch_media(str(bob_file))
        assert res_bob.available is True
    finally:
        reset_operator_principal(tok_bob)

    # 3) Operator alice tries to read bob's media path -> rejected
    tok_alice = bind_operator_principal("alice")
    try:
        res_cross = await mf.fetch_media(str(bob_file))
        assert res_cross.available is False
        assert res_cross.reason == "local_path_forbidden"
    finally:
        reset_operator_principal(tok_alice)


@pytest.mark.asyncio
async def test_media_forensics_blocks_302_redirect_to_loopback_ssrf(isolated_env):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "public.example.com":
            return httpx.Response(302, headers={"Location": "http://127.0.0.1:8080/internal"})
        return httpx.Response(200, content=b"secret")

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient

    def patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_async_client(*args, **kwargs)

    with (
        patch.object(
            mf,
            "_url_rejection",
            side_effect=lambda u: "private_address_rejected" if "127.0.0.1" in u else None,
        ),
        patch.object(mf.httpx, "AsyncClient", side_effect=patched_client),
    ):
        fetched = await mf.fetch_media("https://public.example.com/photo.jpg")
    assert fetched.available is False
    assert "private_address_rejected" in fetched.reason


def test_minor_declaration_empty_case_type_locks_room_persistently_across_endpoints(
    isolated_env, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("PINEAL_TOKEN", ROOT_TOKEN)
    monkeypatch.setenv("PINEAL_MINORS_GATE", "true")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-" + "a" * 48)
    headers = {"X-API-Key": ROOT_TOKEN}
    client = TestClient(api.app)

    # Empty case_type + subject_is_minor=True MUST lock the room (no fail-open)
    resp = client.post(
        "/api/minor/case",
        headers=headers,
        json={
            "client_id": "room-minor-test",
            "subject_is_minor": True,
            "case_type": "",
            "reason": "",
        },
    )
    assert resp.status_code in (200, 451)
    body = resp.json()
    assert body["allowed"] is False
    assert body["declared"] is True

    # Simulate process restart by re-instantiating MinorCaseStore against SQLite
    api.app.state.minor_cases = MinorCaseStore()
    assert "room-minor-test" in api.app.state.minor_cases

    # All downstream endpoints must enforce 451 on this room
    for path, payload in [
        ("/api/media/analyze", {"client_id": "room-minor-test", "source": "https://example.com/a.jpg"}),
        ("/api/jury/vote", {"client_id": "room-minor-test", "claim": "test claim", "evidence": "e1"}),
        ("/api/report/build", {"client_id": "room-minor-test", "target": "subj", "title": "t"}),
        ("/api/company/scan", {"client_id": "room-minor-test", "domain": "example.com"}),
        ("/api/mobile/coach", {"client_id": "room-minor-test", "user_message": "merhaba"}),
    ]:
        r = client.post(path, headers=headers, json=payload)
        assert r.status_code == 451, f"{path} expected 451, got {r.status_code}: {r.text}"


def test_multi_operator_isolation_vault_loopback_memory_idor_and_agent_status(
    isolated_env, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("PINEAL_ENV", "production")
    monkeypatch.setenv("PINEAL_TOKEN", ROOT_TOKEN)
    monkeypatch.setenv(
        "PINEAL_OPERATOR_TOKENS",
        f"alice:{ALICE_TOKEN},bob:{BOB_TOKEN}",
    )
    monkeypatch.setenv("OPENROUTER_MAX_SPEND_USD", "50")
    monkeypatch.setenv("PINEAL_MAX_SPEND_USD", "50")
    monkeypatch.setenv("PINEAL_MAX_ROOMS", "512")
    monkeypatch.setenv("PINEAL_MINORS_GATE", "true")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-" + "b" * 48)

    client = TestClient(api.app)
    h_alice = {"X-API-Key": ALICE_TOKEN}
    h_bob = {"X-API-Key": BOB_TOKEN}

    # 1) Non-loopback local_url rejected with 400 LOCAL_URL_NOT_LOOPBACK
    bad_vault = client.post(
        "/api/vault",
        headers=h_alice,
        json={
            "client_id": "alice-room",
            "local_url": "http://198.51.100.42:11434/v1",
        },
    )
    assert bad_vault.status_code == 400
    assert bad_vault.json()["error"]["code"] == "LOCAL_URL_NOT_LOOPBACK"

    # 2) Stage bob's task memory + learnings file, then verify alice's vault retention_days cannot delete them
    mem_dir: Path = isolated_env["mem_dir"]
    bob_task_id = "task-bob-999"
    assert record_owner(bob_task_id, "bob") is True
    bob_task_file = mem_dir / f"{bob_task_id}.json"
    bob_learnings = mem_dir / "learnings_bob.json"
    bob_task_file.write_text(json.dumps({"task_id": bob_task_id, "facts": ["bob-fact"]}), encoding="utf-8")
    bob_learnings.write_text(json.dumps({"lessons": ["keep"]}), encoding="utf-8")
    old_mtime = 946684800  # year 2000
    os.utime(bob_task_file, (old_mtime, old_mtime))
    os.utime(bob_learnings, (old_mtime, old_mtime))

    orig_aspasia_key = getattr(getattr(api.aspasia_chief, "llm", None), "openrouter_key", None)
    ok_vault = client.post(
        "/api/vault",
        headers=h_alice,
        json={
            "client_id": "alice-room",
            "openrouter": "sk-or-v1-" + "c" * 48,
            "retention_days": 1,
        },
    )
    assert ok_vault.status_code == 200
    assert bob_task_file.exists(), "Alice retention purge must NOT delete Bob's task file"
    assert bob_learnings.exists(), "Retention purge must NEVER delete learnings_*.json"
    assert getattr(getattr(api.aspasia_chief, "llm", None), "openrouter_key", None) == orig_aspasia_key

    # 3) Cross-operator GET /api/tasks/{task_id}/memory IDOR -> 403
    idor_resp = client.get(f"/api/tasks/{bob_task_id}/memory", headers=h_alice)
    assert idor_resp.status_code == 403
    bob_ok = client.get(f"/api/tasks/{bob_task_id}/memory", headers=h_bob)
    assert bob_ok.status_code == 200

    # 4) Non-root operator cannot spoof global POST /api/agents/status/{agent_id}
    spoof_resp = client.post(
        "/api/agents/status/seismos?status=HACKED",
        headers=h_alice,
    )
    assert spoof_resp.status_code == 403

    # 5) Speech state isolated per operator
    t1 = bind_operator_principal("alice")
    try:
        speech_svc._current_state()["last_heard"] = "alice-gizli-not"
    finally:
        reset_operator_principal(t1)
    t2 = bind_operator_principal("bob")
    try:
        assert speech_svc.status()["last_heard"] != "alice-gizli-not"
    finally:
        reset_operator_principal(t2)


def test_speech_tts_blocks_cloud_egress_by_default_and_never_sets_public_cache(
    isolated_env, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("PINEAL_TOKEN", ROOT_TOKEN)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-" + "d" * 48)
    headers = {"X-API-Key": ROOT_TOKEN}
    client = TestClient(api.app)

    # Even with vault open, ENABLE_CLOUD_EDGE_TTS unset -> 423 CLOUD_TTS_DISABLED
    r = client.get("/api/speech/tts?text=merhaba&client_id=default", headers=headers)
    assert r.status_code == 423
    assert "public" not in r.headers.get("Cache-Control", "").lower()

    # With vault locked -> 423 VAULT_LOCKED even if ENABLE_CLOUD_EDGE_TTS=1
    monkeypatch.setenv("ENABLE_CLOUD_EDGE_TTS", "1")
    with patch.object(api, "_check_vault_interlock", return_value=False):
        r2 = client.get("/api/speech/tts?text=merhaba&client_id=default", headers=headers)
    assert r2.status_code == 423


def test_rate_limits_fail_closed_and_cover_brain_lilith_hook(isolated_env):
    assert "brain" in api.RATE_LIMITS
    assert "lilith" in api.RATE_LIMITS
    assert "hook_generate" in api.RATE_LIMITS
    assert "language_peer" in api.RATE_LIMITS

    # Unknown bucket must fail-closed at 10 requests (never 999/s)
    results = [api.rate_limit("probe-unknown", "nonexistent_bucket_xyz") for _ in range(12)]
    assert results[:10] == [True] * 10
    assert results[10] is False


def test_vault_aes_gcm_seal_and_hmac_ledger_tamper_detection_and_task_delete_purge(
    isolated_env, monkeypatch: pytest.MonkeyPatch
):
    tmp_path: Path = isolated_env["tmp_path"]
    mem_dir: Path = isolated_env["mem_dir"]
    media_root: Path = isolated_env["media_root"]

    # 1) AES-256-GCM vault seal + 0o600 + symlink rejection
    enc_vault = tmp_path / "encrypted_vault.json"
    seal_vault_file({"openrouter": "sk-or-v1-secret"}, str(enc_vault), passphrase="strong-passphrase-xyz")
    mode = stat.S_IMODE(enc_vault.stat().st_mode)
    assert mode == 0o600
    raw_on_disk = enc_vault.read_text(encoding="utf-8")
    assert "sk-or-v1-secret" not in raw_on_disk

    parsed, status = read_vault_dict(str(enc_vault), passphrase="strong-passphrase-xyz")
    assert status == "ok_encrypted"
    assert parsed["openrouter"] == "sk-or-v1-secret"

    bad_parsed, bad_status = read_vault_dict(str(enc_vault), passphrase="wrong-passphrase")
    assert bad_parsed == {}
    assert bad_status.startswith("decrypt_failed")

    symlink_vault = tmp_path / "symlink_vault.json"
    symlink_vault.symlink_to(enc_vault)
    sym_parsed, sym_status = read_vault_dict(str(symlink_vault), passphrase="strong-passphrase-xyz")
    assert sym_parsed == {}
    assert sym_status == "symlink_rejected"

    # 2) Consent ledger HMAC chain verification & tamper detection
    record_consent_entry(
        task_id="task-c1",
        subject="@alice_subject",
        client_id="default",
        operator_id="root",
        storage_root=str(mem_dir),
    )
    record_consent_entry(
        task_id="task-c2",
        subject="@bob_subject",
        client_id="default",
        operator_id="root",
        storage_root=str(mem_dir),
    )
    assert verify_consent_ledger(str(mem_dir)) is True
    consent_file = mem_dir / "ledger" / "consent-records.jsonl"
    lines = consent_file.read_text(encoding="utf-8").splitlines()
    tampered = json.loads(lines[0])
    tampered["purpose"] = "forged_purpose"
    consent_file.write_text(json.dumps(tampered) + "\n" + lines[1] + "\n", encoding="utf-8")
    assert verify_consent_ledger(str(mem_dir)) is False

    # 3) MinorCaseLedger HMAC chain verification & tamper detection
    minor_ledger = MinorCaseLedger(mem_dir / "ledger" / "minor-cases.jsonl")
    minor_ledger.record(
        MinorCaseContext(subject_is_minor=True, case_type="missing_child"),
        MinorDecision.deny("minor_blocked", "blocked"),
        capability_id="test.cap",
        subject="@child_subject",
    )
    assert minor_ledger.verify() is True
    m_text = minor_ledger.path.read_text(encoding="utf-8")
    minor_ledger.path.write_text(m_text.replace("minor_blocked", "tampered_code"), encoding="utf-8")
    assert minor_ledger.verify() is False

    # 4) DELETE /api/tasks/{task_id} purges reports + media artifacts too
    monkeypatch.setenv("PINEAL_TOKEN", ROOT_TOKEN)
    client = TestClient(api.app)
    tid = "taskdel12345"
    record_owner(tid, "root")
    (mem_dir / f"{tid}.json").write_text(json.dumps({"target": "eraseme_user"}), encoding="utf-8")
    rep_dir = mem_dir / "reports"
    rep_dir.mkdir(parents=True, exist_ok=True)
    rep_md = rep_dir / f"20261224-eraseme_user-{tid}.md"
    rep_manifest = rep_dir / f"20261224-eraseme_user-{tid}.manifest.json"
    rep_md.write_text("# report", encoding="utf-8")
    rep_manifest.write_text(
        json.dumps({"task_id": tid, "target": "eraseme_user", "files": [{"path": str(rep_md)}]}),
        encoding="utf-8",
    )
    task_media = media_root / f"{tid}_frame01.jpg"
    task_media.write_bytes(b"img")

    del_resp = client.delete(
        f"/api/tasks/{tid}?client_id=default",
        headers={"X-API-Key": ROOT_TOKEN},
    )
    assert del_resp.status_code == 200
    assert not (mem_dir / f"{tid}.json").exists()
    assert not rep_manifest.exists()
    assert not rep_md.exists()
    assert not task_media.exists()


def test_plaintext_vault_migrates_to_encrypted_preserving_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """[Blocker 4] Düz metin .pineal_vault.json dosyası olan mevcut operatör,
    PINEAL_VAULT_PASSPHRASE ile kasayı yüklediğinde otomatik AES-256-GCM
    zarfına geçer ve tüm anahtarlar korunur."""
    from agent_core.utils.vault_path import VAULT_ENC_HEADER, read_vault_dict

    vault_path = tmp_path / ".pineal_vault.json"
    legacy_payload = {
        "or_key": "sk-or-v1-" + "a" * 48,
        "providers": {"gemini": {"api_key": "AIzaSyTestLegacyKey12345"}},
    }
    vault_path.write_text(json.dumps(legacy_payload), encoding="utf-8")
    monkeypatch.setenv("PINEAL_VAULT_PASSPHRASE", "migration-passphrase-2026")

    loaded = api._load_vault(str(vault_path))
    assert loaded == legacy_payload

    on_disk = json.loads(vault_path.read_text(encoding="utf-8"))
    assert on_disk.get("__pineal_vault_enc__") == VAULT_ENC_HEADER
    assert "AIzaSyTestLegacyKey12345" not in vault_path.read_text(encoding="utf-8")

    decrypted, status = read_vault_dict(str(vault_path))
    assert status == "ok_encrypted"
    assert decrypted == legacy_payload

