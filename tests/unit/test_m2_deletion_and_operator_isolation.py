"""M2 (CRE-12 + CRE-13) regression tests:
1. Zero-residue DELETE /api/tasks/{task_id} across task JSON, MemoryCrystal,
   ChangeTracker, HindsightMemory, checkpoints, and task ownership DB.
2. Multi-operator isolation across MemoryCrystal, ChangeTracker, HindsightMemory,
   MemoryInjector (learnings_<op>.json), and ResponseCache.make_key.
3. CognitiveRouter company-domain guardrail (skips individual psychology agents).
4. Generalized narrative quote auditing (quote_guard.audit_narrative_quotes).
"""

from __future__ import annotations

from contextlib import contextmanager
import json
import sqlite3
from pathlib import Path

import pytest

from agent_core.services import change_tracker, memory_crystal
from agent_core.services.cognitive_router import CognitiveRouter
from agent_core.services.hindsight_memory import HindsightMemory, purge_hindsight_task
from agent_core.services.memory_injector import MemoryInjector
from agent_core.services.quote_guard import audit_narrative_quotes
from agent_core.services.response_cache import ResponseCache
from backend.routes.tasks import delete_task
from backend.security.principal import bind_principal, reset_principal
from backend.security.task_ownership import FORBIDDEN, record_owner, task_access


@contextmanager
def as_principal(name: str | None):
    tok = bind_principal(name)
    try:
        yield
    finally:
        reset_principal(tok)


def test_memory_crystal_and_change_tracker_operator_isolation_and_purge(tmp_path: Path):
    base_dir = str(tmp_path / "mem")
    evidence = [
        {
            "content": "Gece yürüyüşü ve analog fotoğrafçılık düzenli alışkanlığı.",
            "epistemic_type": "observation",
            "source_engine": "passion_mapper",
            "provenance_refs": ["https://example.com/post/1"],
        }
    ]

    with as_principal("operator_alpha"):
        crystal = memory_crystal.crystallize("ada_lovelace", "tsk-alpha-1", evidence, base=base_dir)
        assert len(crystal.fragments) == 1
        snap = change_tracker.build_snapshot(evidence, {"username": "ada_lovelace"}, task_id="tsk-alpha-1")
        change_tracker.record_snapshot(base_dir, snap)
        assert len(memory_crystal.recall("ada_lovelace", "analog fotoğraf", base=base_dir).hits) == 1
        assert len(change_tracker.load_history(base_dir, "ada_lovelace")) == 1

    # Operator Beta must NEVER see Operator Alpha's crystals or change snapshots
    with as_principal("operator_beta"):
        assert memory_crystal.recall("ada_lovelace", "analog fotoğraf", base=base_dir).hits == []
        assert change_tracker.load_history(base_dir, "ada_lovelace") == []

    # Purging tsk-alpha-1 under Operator Alpha leaves zero crystal/change residue
    with as_principal("operator_alpha"):
        c_removed = memory_crystal.purge_task("tsk-alpha-1", target="ada_lovelace", base=base_dir)
        t_removed = change_tracker.purge_task(base_dir, "tsk-alpha-1", target="ada_lovelace")
        assert c_removed >= 1
        assert t_removed >= 1
        assert memory_crystal.recall("ada_lovelace", "analog fotoğraf", base=base_dir).hits == []
        assert change_tracker.load_history(base_dir, "ada_lovelace") == []


def test_memory_injector_and_response_cache_operator_isolation(tmp_path: Path):
    base_learnings = tmp_path / "learnings.json"
    injector = MemoryInjector(memory_path=str(base_learnings))

    with as_principal("operator_alpha"):
        p_alpha = Path(injector.resolve_path(str(tmp_path)))
        p_alpha.write_text(
            json.dumps([{"tag": "DEALBREAKER_RULE", "fact": "Alpha gizli kuralı"}]),
            encoding="utf-8",
        )
        assert "Alpha gizli kuralı" in injector.fetch_active_rules()

    with as_principal("operator_beta"):
        p_beta = Path(injector.resolve_path(str(tmp_path)))
        assert p_beta != p_alpha
        assert "Alpha gizli kuralı" not in injector.fetch_active_rules()

    # Single-operator default ("root" / None) keeps base learnings.json compatibility
    with as_principal(None):
        assert Path(injector.resolve_path(str(tmp_path))) == base_learnings

    # ResponseCache key isolation across operators
    with as_principal("operator_alpha"):
        key_a = ResponseCache.make_key("usr", model="gpt-4o-mini", system_prompt="sys", temperature=0.2)
    with as_principal("operator_beta"):
        key_b = ResponseCache.make_key("usr", model="gpt-4o-mini", system_prompt="sys", temperature=0.2)
    with as_principal(None):
        key_root_1 = ResponseCache.make_key("usr", model="gpt-4o-mini", system_prompt="sys", temperature=0.2)
    with as_principal("root"):
        key_root_2 = ResponseCache.make_key("usr", model="gpt-4o-mini", system_prompt="sys", temperature=0.2)

    assert key_a != key_b
    assert key_a != key_root_1
    assert key_root_1 == key_root_2


def test_hindsight_memory_operator_isolation_and_task_purge(tmp_path: Path):
    mem_dir = tmp_path / "memory"
    mem_dir.mkdir(parents=True)
    db_path = mem_dir / "hindsight.db"
    mem = HindsightMemory(storage_path=str(mem_dir), db_path=str(db_path))

    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            """
            INSERT INTO semantic_memories
            (task_id, operator_id, content_hash, content_text, embedding, metadata, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("tsk-op1", "op_one", "h1", "Op1 özel bulgu", "[1.0, 0.0]", "{}", 1700000000.0),
        )
        conn.execute(
            """
            INSERT INTO semantic_memories
            (task_id, operator_id, content_hash, content_text, embedding, metadata, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("tsk-op2", "op_two", "h2", "Op2 özel bulgu", "[0.0, 1.0]", "{}", 1700000001.0),
        )

    with as_principal("op_one"):
        rows_one = mem._fetch_rows(None, "op_one")
        assert len(rows_one) == 1
        assert rows_one[0][0] == "Op1 özel bulgu"

    with as_principal("op_two"):
        rows_two = mem._fetch_rows(None, "op_two")
        assert len(rows_two) == 1
        assert rows_two[0][0] == "Op2 özel bulgu"

    removed = purge_hindsight_task(str(mem_dir), "tsk-op1", db_path=str(db_path))
    assert removed == 1
    assert mem._fetch_rows(None, "op_one") == []
    assert len(mem._fetch_rows(None, "op_two")) == 1


@pytest.mark.asyncio
async def test_delete_task_route_purges_all_derivative_stores(tmp_path: Path, monkeypatch):
    mem_dir = tmp_path / "memory"
    ckpt_dir = mem_dir / "checkpoints"
    owners_db = mem_dir / "task_owners.db"
    mem_dir.mkdir(parents=True)
    ckpt_dir.mkdir(parents=True)
    monkeypatch.setenv("PINEAL_TASK_OWNERS_DB", str(owners_db))

    task_id = "tsk-purge-all"
    (mem_dir / f"{task_id}.json").write_text(
        json.dumps(
            {
                "task_id": task_id,
                "status": "completed",
                "target_profile": {"username": "deneme_hedef"},
                "evidence_chain": [],
            }
        ),
        encoding="utf-8",
    )
    (ckpt_dir / f"{task_id}.json").write_text(
        json.dumps({"task_id": task_id, "step": 2}),
        encoding="utf-8",
    )

    ev = [
        {
            "content": "Gece koşusu gözlemlendi.",
            "epistemic_type": "observation",
            "source_engine": "passion_mapper",
            "provenance_refs": ["https://example.com/1"],
        }
    ]
    with as_principal("op_owner"):
        memory_crystal.crystallize("deneme_hedef", task_id, ev, base=str(mem_dir))
        snap = change_tracker.build_snapshot(ev, {"username": "deneme_hedef"}, task_id=task_id)
        change_tracker.record_snapshot(str(mem_dir), snap)
        record_owner(task_id, "op_owner")
        assert task_access(task_id, "other_op") == FORBIDDEN

    db_path = mem_dir / "hindsight.db"
    HindsightMemory(storage_path=str(mem_dir), db_path=str(db_path))
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            """
            INSERT INTO semantic_memories
            (task_id, operator_id, content_hash, content_text, embedding, metadata, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (task_id, "op_owner", "h3", "gece koşusu", "[1.0]", "{}", 1700000002.0),
        )

    class _StubMem:
        storage_path = str(mem_dir)

    class _StubExecutor:
        memory = _StubMem()
        active_tasks = {task_id: object()}
        _task_locks = {task_id: object()}

    room = {"executor": _StubExecutor(), "active_tasks": {task_id: {"task_id": task_id}}, "owner": "op_owner"}
    logs = []
    handler = delete_task(
        get_room=lambda cid: room,
        broadcast_log=lambda cid, lvl, msg: logs.append((cid, lvl, msg)),
    )

    with as_principal("op_owner"):
        resp = await handler(task_id=task_id, client_id="room-1")

    assert resp["status"] == "deleted"
    assert not (mem_dir / f"{task_id}.json").exists()
    assert not (ckpt_dir / f"{task_id}.json").exists()
    with as_principal("op_owner"):
        assert memory_crystal.recall("deneme_hedef", "gece koşusu", base=str(mem_dir)).hits == []
        assert change_tracker.load_history(str(mem_dir), "deneme_hedef") == []
    with sqlite3.connect(str(db_path)) as conn:
        leftover = conn.execute(
            "SELECT COUNT(*) FROM semantic_memories WHERE task_id = ?", (task_id,)
        ).fetchone()[0]
    assert leftover == 0
    with sqlite3.connect(str(owners_db)) as conn:
        owner_rows = conn.execute(
            "SELECT COUNT(*) FROM task_owners WHERE task_id = ?", (task_id,)
        ).fetchone()[0]
    assert owner_rows == 0


@pytest.mark.asyncio
async def test_cognitive_router_skips_person_agents_for_bare_company_domain():
    router = CognitiveRouter()

    plan_domain = await router.analyze({"target_profile": {"username": "ornek-sirket.com.tr"}})
    assert plan_domain.agents == []
    assert "alan adı" in plan_domain.reasoning.lower()

    plan_corp_url = await router.analyze({"target_profile": {"url": "https://www.acme-holding.com/"}})
    assert plan_corp_url.agents == []

    plan_person = await router.analyze({"target_profile": {"username": "@ornek_kisi", "bio": "Tasarımcı"}})
    assert "human_behavior" in plan_person.agents


def test_audit_narrative_quotes_flags_unverified_inline_quotes():
    input_data = {
        "target_profile": {
            "username": "ada",
            "bio": "Gece yürüyüşlerini ve analog fotoğrafçılığı seviyorum.",
            "posts": ["Bugün sahilde uzun bir yürüyüş yaptım."],
        }
    }
    agent_output = {
        "summary": (
            'Profilde "analog fotoğrafçılığı seviyorum" ifadesi doğrulanıyor, '
            'ancak "kripto borsasında kaldıraçlı işlem yapıyorum" sözü kaynakta yok.'
        )
    }
    audit = audit_narrative_quotes(agent_output, input_data)
    assert audit["quotes_checked"] == 2
    assert audit["verified_count"] == 1
    assert audit["unverified_count"] == 1
    assert "kripto borsasında kaldıraçlı işlem yapıyorum" in audit["unverified_quotes"]


def test_commander_inject_isolates_learnings_per_operator(tmp_path: Path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from backend.routes.commander import register_commander_routes

    monkeypatch.chdir(tmp_path)
    mem_dir = tmp_path / "room_mem"
    mem_dir.mkdir(parents=True)

    class _StubMem:
        storage_path = str(mem_dir)

    class _StubExec:
        def __init__(self):
            self.memory = _StubMem()
            self.injector = MemoryInjector(memory_path=str(mem_dir / "learnings.json"))
            self.injected_evidence = []

    exec_alpha = _StubExec()
    exec_beta = _StubExec()
    execs = {"room-a": exec_alpha, "room-b": exec_beta}

    app = FastAPI()
    register_commander_routes(
        app,
        rate_limit=lambda *_: True,
        rate_identity=lambda *_: "local",
        gateway_provider=lambda: None,
        get_executor=lambda cid: execs[cid],
    )
    client = TestClient(app)

    with as_principal("operator_alpha"):
        res = client.post(
            "/api/commander/inject",
            json={
                "client_id": "room-a",
                "evidence_type": "note",
                "evidence_value": "Alpha özel saha notu",
            },
        )
        assert res.status_code == 200
        assert "Alpha özel saha notu" in exec_alpha.injector.fetch_active_rules()

    with as_principal("operator_beta"):
        assert "Alpha özel saha notu" not in exec_beta.injector.fetch_active_rules()
        assert not (mem_dir / "learnings.json").exists()
        assert (mem_dir / "learnings_operator_alpha.json").exists()


def test_response_cache_purge_operator_isolates_other_operators(tmp_path):
    from agent_core.services.response_cache import ResponseCache

    cache = ResponseCache(db_path=str(tmp_path / "responses.db"))
    try:
        k_a = cache.make_key("soru", model="m", operator="op_a")
        k_b = cache.make_key("soru", model="m", operator="op_b")
        cache.put(k_a, "yanit_a", operator="op_a")
        cache.put(k_b, "yanit_b", operator="op_b")
        assert cache.get(k_a) == "yanit_a"
        assert cache.get(k_b) == "yanit_b"

        removed = cache.purge_operator("op_a")
        assert removed == 1
        assert cache.get(k_a) is None
        assert cache.get(k_b) == "yanit_b"
    finally:
        cache.close()
