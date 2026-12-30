"""
FAZ 3 / etik çerçeve — görev geçmişi ve KALICI veri silme (retention) sözleşmesi.
"""
import json
import uuid

from fastapi.testclient import TestClient

from backend.api import app


def test_task_lifecycle_list_and_delete(tmp_path):
    cid = f"life_{uuid.uuid4().hex[:8]}"
    task_id = "retention_test_1"
    with TestClient(app) as client:
        # Odanın belleğini geçici dizine yönlendir (repo kirletilmesin)
        from backend.api import get_room
        room = get_room(cid)
        room["executor"].memory.storage_path = str(tmp_path)
        room.setdefault("active_tasks", {})[task_id] = {"task_id": task_id}

        task_id = "retention_test_1"
        mem = tmp_path / f"{task_id}.json"
        mem.write_text(json.dumps({
            "task_id": task_id, "last_updated": "2026-08-22T00:00:00+00:00",
            "evidence": [{"agent": "x"}], "confidence": 0.9,
        }), encoding="utf-8")
        room["active_tasks"][task_id] = {"task_id": task_id}

        # Liste
        r = client.get("/api/tasks", params={"client_id": cid})
        assert r.status_code == 200
        found = [t for t in r.json()["tasks"] if t["task_id"] == task_id]
        assert found and found[0]["evidence_count"] == 1
        assert found[0]["memory_state"] == "READY"
        assert found[0]["memory_error_code"] is None
        assert task_id in r.json()["active_tasks"]

        # Türev rapor manifesti + artefakt dosyası oluştur (GERÇEK silinmesi kanıtlanacak)
        from agent_core.services import report_factory
        rdir = report_factory.report_dir()
        rdir.mkdir(parents=True, exist_ok=True)
        manifest = rdir / f"ret_report_{task_id}.manifest.json"
        manifest.write_text(json.dumps({
            "task_id": task_id,
            "subject": "retention_target",
            "artifacts": [{"file": "ret_report.pdf"}],
        }), encoding="utf-8")
        artifact = rdir / "ret_report.pdf"
        artifact.write_bytes(b"%PDF-1.4 derived report")
        assert manifest.exists() and artifact.exists(), "test önkoşulu: türev dosyalar mevcut olmalı"

        # Sil
        r = client.delete(f"/api/tasks/{task_id}", params={"client_id": cid})
        assert r.status_code == 200
        body = r.json()
        assert body == {"status": "deleted", "task_id": task_id,
                        "snapshot_removed": True, "memory_file_deleted": True,
                        "derived_artifacts_deleted": 2}
        assert not mem.exists(), "kanıt dosyası diskten silinmeli"
        assert not manifest.exists(), "türev rapor manifesti diskten silinmeli"
        assert not artifact.exists(), "türev rapor artefaktı diskten silinmeli"
        assert task_id not in room["active_tasks"]

        # Tekrar sil → 404 (hata modeliyle)
        r = client.delete(f"/api/tasks/{task_id}", params={"client_id": cid})
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "NOT_FOUND"


def test_task_list_reports_corrupt_memory_instead_of_hiding_it(tmp_path):
    cid = f"corrupt_{uuid.uuid4().hex[:8]}"
    task_id = "corrupt_retention_task"
    with TestClient(app) as client:
        from backend.api import get_room

        room = get_room(cid)
        room["executor"].memory.storage_path = str(tmp_path)
        (tmp_path / f"{task_id}.json").write_text("{broken", encoding="utf-8")

        response = client.get("/api/tasks", params={"client_id": cid})

        assert response.status_code == 200
        found = [task for task in response.json()["tasks"] if task["task_id"] == task_id]
        assert found == [{
            "task_id": task_id,
            "last_updated": None,
            "evidence_count": None,
            "confidence": None,
            "memory_state": "CORRUPTED",
            "memory_error_code": "MEMORY_CORRUPTED",
        }]
