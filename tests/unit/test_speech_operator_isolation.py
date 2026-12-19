"""Private speech cache cannot cross authenticated operator boundaries."""
import os
import time

from fastapi.testclient import TestClient

from agent_core.capabilities.adapters_voice import prune_all_speech_caches
from backend import api


def test_speech_audio_owner_isolation_and_expiry(monkeypatch, tmp_path):
    monkeypatch.setenv("PINEAL_ENV", "production")
    monkeypatch.setenv("PINEAL_TOKEN", "root-token-value")
    monkeypatch.setenv("PINEAL_OPERATOR_TOKENS", "alice:alice-token-value,bob:bob-token-value")
    monkeypatch.setenv("OPENROUTER_MAX_SPEND_USD", "50")
    monkeypatch.setenv("PINEAL_MAX_SPEND_USD", "50")
    monkeypatch.setenv("PINEAL_SPEECH_DIR", str(tmp_path))
    monkeypatch.setenv("PINEAL_TTS_RETENTION_SECONDS", "60")
    alice_dir = tmp_path / "ops" / "alice"
    bob_dir = tmp_path / "ops" / "bob"
    alice_dir.mkdir(parents=True)
    bob_dir.mkdir(parents=True)
    name = "a" * 64 + ".wav"
    (alice_dir / name).write_bytes(b"Alice private audio")
    (bob_dir / name).write_bytes(b"Bob private audio")
    with TestClient(api.app) as client:
        url = f"/api/speech/audio/{name}"
        alice = {"X-API-Key": "alice-token-value"}
        bob = {"X-API-Key": "bob-token-value"}
        root = {"X-API-Key": "root-token-value"}
        assert client.get(url, headers=alice).content == b"Alice private audio"
        assert client.get(url, headers=bob).content == b"Bob private audio"
        assert client.get(url, headers=root).status_code == 404
        (bob_dir / name).unlink()
        assert client.get(url, headers=bob).status_code == 404
        assert client.get(url).status_code == 401
    old = time.time() - 120
    os.utime(alice_dir / name, (old, old))
    prune_all_speech_caches()
    assert not (alice_dir / name).exists()


def test_operator_cache_symlink_is_not_followed(monkeypatch, tmp_path):
    monkeypatch.setenv("PINEAL_ENV", "production")
    monkeypatch.setenv("PINEAL_TOKEN", "root-token-value")
    monkeypatch.setenv("PINEAL_OPERATOR_TOKENS", "alice:alice-token-value")
    monkeypatch.setenv("OPENROUTER_MAX_SPEND_USD", "50")
    monkeypatch.setenv("PINEAL_MAX_SPEND_USD", "50")
    root = tmp_path / "speech"
    root.mkdir()
    outside = tmp_path / "outside"
    (outside / "alice").mkdir(parents=True)
    name = "b" * 64 + ".wav"
    target = outside / "alice" / name
    target.write_bytes(b"not accessible")
    (root / "ops").symlink_to(outside, target_is_directory=True)
    monkeypatch.setenv("PINEAL_SPEECH_DIR", str(root))
    with TestClient(api.app) as client:
        response = client.get(f"/api/speech/audio/{name}", headers={"X-API-Key": "alice-token-value"})
        assert response.status_code == 400
    prune_all_speech_caches(time.time() + 86400)
    assert target.exists()
