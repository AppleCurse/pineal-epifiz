"""[GENESIS G1.5] Komutan oda mührü — CWD-bağımsız negatif test.

``backend.routes.commander.inject_commander_evidence`` "oda mührü" kontrolü,
kanıtın YALNIZ operatörün KENDİ bellek dizinine (executor.memory.storage_path)
yazılmasını garanti eder. Eski implementasyon `.pineal_memory`'ı CWD'ye göre
çözüyordu; servis başka dizinden ayağa kalkınca yanlış eşleşme üretilir,
kanıt ya başka operatörün odasına yazılabilirdi ya da sessizce atılırdı.

Bu test, hedefin operatörün kendi bellek dizini (mem_dir) DIŞINA sarkması
durumunda 403 OPERATOR_ROOM_MISMATCH döndüğünü doğrular: başka operatörün
alanına / global köke yazma YASAKLANIR.
"""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from agent_core.services.memory_injector import MemoryInjector
from backend.routes.commander import register_commander_routes
from backend.security.principal import bind_principal, reset_principal


class _StubMem:
    def __init__(self, storage: str) -> None:
        self.storage_path = storage


class _StubExec:
    def __init__(self, mem_dir: str, injector=None) -> None:
        self.memory = _StubMem(mem_dir)
        self.injector = injector if injector is not None else MemoryInjector(
            memory_path=os.path.join(mem_dir, "learnings.json")
        )
        self.injected_evidence: list[dict] = []


def _make_client(exec_map: dict[str, _StubExec], monkeypatch, tmp_path: Path) -> TestClient:
    monkeypatch.chdir(tmp_path)
    app = FastAPI()
    register_commander_routes(
        app,
        rate_limit=lambda *_: True,
        rate_identity=lambda *_: "local",
        gateway_provider=lambda: None,
        get_executor=lambda cid: exec_map[cid],
    )
    return TestClient(app)


def test_inject_into_own_operator_room_succeeds(tmp_path: Path, monkeypatch) -> None:
    """Kendi operatörün bellek dizinine yazma 200 döner (mühür tutar)."""
    mem_dir = tmp_path / "room_a"
    mem_dir.mkdir(parents=True)
    exec_a = _StubExec(str(mem_dir))
    client = _make_client({"room-a": exec_a}, monkeypatch, tmp_path)

    tok = bind_principal("operator_alpha")
    try:
        res = client.post(
            "/api/commander/inject",
            json={"client_id": "room-a", "evidence_type": "note", "evidence_value": "Alpha notu"},
        )
    finally:
        reset_principal(tok)

    assert res.status_code == 200, res.text
    assert res.json()["status"] == "stored"
    assert res.json()["applied_to_agent"] is True
    # Kanıt kendi odasına (mem_dir/learnings_*.json) düşmüş olmalı.
    files = list(mem_dir.glob("learnings_*.json"))
    assert files and all(f.parent.resolve() == mem_dir.resolve() for f in files)


def test_inject_into_foreign_operator_room_is_403(tmp_path: Path, monkeypatch) -> None:
    """Hedef operatörün KENDİ bellek dizinine (mem_dir) DIŞINA sarkarsa 403.

    Senaryo: executor'ın storage_path'i operatörün kendi odası, ama injector
    (ör. yanlış bağlı / global kök) başka operatörün alanını çözüyor. Oda
    mührü, kanıtın o alana SIZDIRILMASINI engeller: 403 döner, dosya düşmez.
    """
    mem_dir = tmp_path / "room_a"
    mem_dir.mkdir(parents=True)
    global_root = tmp_path / "global_learnings"
    global_root.mkdir(parents=True)

    # Injector, operatörün kendi odası DIŞINDA bir hedefe (global kök) çözer.
    foreign_inj = MagicMock(spec=MemoryInjector)
    foreign_inj.resolve_path.return_value = str(global_root / "learnings_operator_alpha.json")
    exec_a = _StubExec(str(mem_dir), injector=foreign_inj)
    client = _make_client({"room-a": exec_a}, monkeypatch, tmp_path)

    tok = bind_principal("operator_alpha")
    try:
        res = client.post(
            "/api/commander/inject",
            json={"client_id": "room-a", "evidence_type": "note", "evidence_value": "sızıntı denemesi"},
        )
    finally:
        reset_principal(tok)

    assert res.status_code == 403, res.text
    assert res.json()["error"]["code"] == "OPERATOR_ROOM_MISMATCH"
    # Başka operatörün (global) alanına dosya DÜŞMEMİŞ olmalı.
    assert not (global_root / "learnings_operator_alpha.json").exists()
    assert not (global_root / "learnings.json").exists()


def test_inject_is_cwd_independent(tmp_path: Path, monkeypatch) -> None:
    """Oda mührü CWD'den bağımsız: başka bir dizinden çalıştırınca da aynı sonuç.

    Eski `.pineal_memory` (CWD-göreceli) mantığı, servis farklı CWD'den
    ayağa kalkınca farklı karar verirdi. Yeni commonpath tabanlı kontrol,
    dest'in operatörün KENDİ dizininde olup olmadığını mutlak yollarla test
    eder; CWD değişince de karar değişmez.
    """
    mem_dir = tmp_path / "room_cwd"
    mem_dir.mkdir(parents=True)
    exec_cwd = _StubExec(str(mem_dir))
    client = _make_client({"room-c": exec_cwd}, monkeypatch, tmp_path)

    tok = bind_principal("operator_c")
    try:
        alt_cwd = tmp_path / "elsewhere"
        alt_cwd.mkdir(parents=True)
        monkeypatch.chdir(alt_cwd)
        res = client.post(
            "/api/commander/inject",
            json={"client_id": "room-c", "evidence_type": "note", "evidence_value": "CWD test"},
        )
    finally:
        reset_principal(tok)

    assert res.status_code == 200, res.text
    assert res.json()["applied_to_agent"] is True
    # Dosya kendi odasına düşmüş, global köke değil.
    assert (mem_dir / "learnings_operator_c.json").exists()
