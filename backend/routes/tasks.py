"""Görev geçmişi uç noktaları — ``GET /api/tasks`` ve ``DELETE /api/tasks/{id}``.

Bu modül ``backend/api.py`` tek-modül tavanı yüzünden AYRILDI
(``tests/unit/test_api_monolith_ratchet.py`` → ``MAX_LINES = 6000``; kural:
yeni uç nokta eklemek yerine MODÜL ÇIKAR). Rotalar ``backend/api.py`` içinde
``app.get(...)(...)`` / ``app.delete(...)(...)`` ile KAYDEDİLİR — böylece
``/`` statik mount'undan ÖNCE sıralanırlar.

Neden süzme var (ölçüldü, ``GO_LIVE.md`` §4):
    Kanıt deposu ``task_id`` ile anahtarlanmış DÜZ bir dosya alanıdır
    (``agent_core/services/canonical_memory.py``) ve ``PINEAL_MEMORY_PATH``
    TÜM odalarca paylaşılır. Süzme olmadan her operatör diğerinin görev
    geçmişini görüyordu. Kural oda mührüyle aynıdır: kayıt yoksa çağıran
    SAHİPLENİR, başka operatöre kayıtlıysa satır LİSTEYE HİÇ GİRMEZ — yani
    "bu görev var ama senin değil" bilgisi de sızmaz.

Bağımlılıklar ENJEKTE edilir: bu modül ``backend.api``'yi içe aktarmaz,
dolayısıyla dairesel bağımlılık yoktur ve tek başına test edilebilir.
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Callable, Optional

from fastapi.responses import JSONResponse

from agent_core.utils.security import (
    redact_text,
    safe_child_path,
    validate_identifier,
)
from backend.security.task_access import (
    MAX_TASK_ID_LENGTH,
    guard_task,
    owner_for_room,
    visible_tasks,
)
from backend.security.task_ownership import TaskForbiddenError


__all__ = [
    "MAX_TASK_ID_LENGTH",
    "delete_task",
    "get_task_detail",
    "list_visible_tasks",
    "read_tasks_sync",
    "visible_tasks_sync",
]


def read_tasks_sync(storage: str):
    """Kanıt deposundaki görev dosyalarını özetler (senkron; disk I/O).

    Bozuk kayıt GİZLENMEZ: ``MEMORY_CORRUPTED`` olarak görünür kalır, çünkü
    retention/operasyon arayüzlerinde "yokmuş gibi" göstermek dürüst değildir.
    """
    tasks = []
    if os.path.isdir(storage):
        for fn in sorted(os.listdir(storage)):
            if not fn.endswith(".json") or fn == "learnings.json" or fn.startswith("learnings_"):
                continue
            task_id = fn[:-5]
            try:
                path = safe_child_path(storage, fn)
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict) or not isinstance(data.get("evidence", []), list):
                    raise ValueError("invalid canonical memory schema")
                # [SESSİZ RET 2026-11-11] Depoda yazan durum KORUNUR. Eskiden
                # her kayıt koşulsuz "READY" gösteriliyordu; oysa görev redi
                # (`REJECTED`) veya terminal hata da bu depoya yazılır. Sabit
                # "READY" bu ayrımı siliyordu.
                tasks.append({
                    "task_id": data.get("task_id", task_id),
                    "last_updated": data.get("last_updated"),
                    "evidence_count": len(data.get("evidence", [])),
                    "confidence": data.get("confidence"),
                    "memory_state": data.get("memory_state") or "READY",
                    "memory_error_code": None,
                    "status": data.get("status"),
                    "halted_reason": data.get("halted_reason"),
                })
            except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
                # A malformed task remains visible and is never represented as
                # an absent task in retention/operations APIs.
                tasks.append({
                    "task_id": task_id,
                    "last_updated": None,
                    "evidence_count": None,
                    "confidence": None,
                    "memory_state": "CORRUPTED",
                    "memory_error_code": "MEMORY_CORRUPTED",
                })
    return tasks


def visible_tasks_sync(storage: str, principal: Optional[str]):
    """Oku + sahipliğe göre süz (tek thread'de: SQLite bağlantısı thread'e bağlı)."""
    return visible_tasks(read_tasks_sync(storage), principal)


def list_visible_tasks(
    *,
    get_room: Callable[[str], dict],
    principal_getter: Callable[[], Optional[str]] = lambda: None,
):
    """Uç nokta fabrikası: ``GET /api/tasks`` handler'ını üretir."""

    async def api_list_tasks(client_id: str):
        room = get_room(client_id)
        storage = room["executor"].memory.storage_path
        tasks = await asyncio.to_thread(
            visible_tasks_sync, storage, owner_for_room(room, principal_getter())
        )
        active = list(room.get("active_tasks", {}).keys())
        return {"tasks": tasks, "active_tasks": active}

    return api_list_tasks


def delete_task(
    *,
    get_room: Callable[[str], dict],
    broadcast_log: Callable[[str, str, str], None],
):
    """Uç nokta fabrikası: ``DELETE /api/tasks/{task_id}`` handler'ını üretir.

    Silme KALICIDIR (adli kanıt diskten gider), dolayısıyla oda mührü tek
    başına yetmez: depo paylaşıldığı için başka operatörün ``task_id``'si
    buradan silinebiliyordu (ölçülen PoC: ``200 memory_file_deleted:true``,
    dosya diskten gitti). Ret gövdesi oda reddiyle BİREBİR aynıdır — görevin
    varlığı doğrulanmaz.
    """

    async def api_delete_task(task_id: str, client_id: str):
        """Bir görevin tüm izlerini kalıcı siler (bellek dosyası + snapshot)."""
        room = get_room(client_id)
        try:
            # [AUDIT R3] regex + uzunluk (client_id ile aynı sözleşme).
            if len(task_id) > MAX_TASK_ID_LENGTH:
                raise ValueError
            validate_identifier(task_id, field="task_id")
            mem_path = safe_child_path(
                room["executor"].memory.storage_path,
                f"{task_id}.json",
            )
        except ValueError:
            return JSONResponse(
                {"error": {"code": "INVALID_TASK_ID", "message": "Invalid task identifier"}},
                status_code=400,
            )
        # GÖREV SAHİPLİĞİ: kanıt yok etme çapraz operatör çalışmasın.
        if not guard_task(room, task_id, None):
            raise TaskForbiddenError(task_id)

        storage_root = room["executor"].memory.storage_path
        removed_snapshot = room.get("active_tasks", {}).pop(task_id, None)

        # Silmeden önce görevin hedef anahtarını oku (türev depoları da temizlemek için).
        target_hint: str | None = None
        if os.path.exists(mem_path):
            try:
                with open(mem_path, "r", encoding="utf-8") as handle:
                    raw_task = json.load(handle)
                if isinstance(raw_task, dict):
                    from agent_core.services.change_tracker import target_key

                    prof = raw_task.get("target_profile")
                    ev_list = raw_task.get("evidence")
                    target_hint = (
                        target_key(
                            prof if isinstance(prof, dict) else None,
                            ev_list if isinstance(ev_list, list) else None,
                        )
                        or str(raw_task.get("target") or "").strip()
                        or None
                    )
            except (OSError, ValueError, TypeError):
                target_hint = None
        if not target_hint and removed_snapshot is not None:
            prof = (
                removed_snapshot.get("target_profile")
                if isinstance(removed_snapshot, dict)
                else getattr(removed_snapshot, "target_profile", None)
            )
            if isinstance(prof, dict):
                from agent_core.services.change_tracker import target_key

                target_hint = target_key(prof, None) or None

        file_deleted = False
        if os.path.exists(mem_path):
            try:
                os.remove(mem_path)
                file_deleted = True
            except OSError as exc:
                return JSONResponse(
                    {"error": {"code": "DELETE_FAILED", "message": redact_text(exc)[:120]}},
                    status_code=500,
                )

        # Türev depoları da kalıcı temizle (kristal + değişim geçmişi + hindsight + checkpoint + sahiplik).
        from agent_core.services import change_tracker, memory_crystal
        from agent_core.services.hindsight_memory import purge_hindsight_task
        from backend.security.task_ownership import forget_owner

        purged_crystals = memory_crystal.purge_task(
            task_id, target=target_hint, base=storage_root
        )
        # Operatör kapsamlı silme ek olarak kök kristal dizininde eski sürüm izi varsa onu da temizler:
        purged_crystals += memory_crystal.purge_task(
            task_id, target=target_hint, base=storage_root, operator=""
        )
        purged_changes = change_tracker.purge_task(
            storage_root, task_id, target=target_hint
        )
        purged_changes += change_tracker.purge_task(
            storage_root, task_id, target=target_hint, operator=""
        )
        purged_hindsight = purge_hindsight_task(storage_root, task_id)

        checkpoints_deleted = 0
        ckpt_dir = os.path.join(storage_root, "checkpoints")
        if os.path.isdir(ckpt_dir):
            for fn in list(os.listdir(ckpt_dir)):
                if fn == f"{task_id}.json" or fn.startswith(f"{task_id}_") or fn.startswith(f"{task_id}."):
                    try:
                        os.remove(safe_child_path(ckpt_dir, fn))
                        checkpoints_deleted += 1
                    except (OSError, ValueError):
                        pass

        # [GENESIS G0.6 · KVKK Md.7] Göreve/hedefe ait rapor paketlerini ve medya izlerini temizle.
        reports_deleted = 0
        try:
            from pathlib import Path
            from agent_core.services import media_forensics, report_factory

            rdir = report_factory.report_dir()
            match_tokens = {task_id.lower()}
            if target_hint:
                match_tokens.add(str(target_hint).strip().lower())
                match_tokens.add(report_factory.slugify(str(target_hint)).lower())
            if rdir.is_dir():
                for mf_path in list(rdir.glob("*.manifest.json")):
                    try:
                        mdata = json.loads(mf_path.read_text(encoding="utf-8"))
                    except Exception:
                        continue
                    if not isinstance(mdata, dict):
                        continue
                    subj = str(mdata.get("subject") or mdata.get("target") or "").strip().lower()
                    mtid = str(mdata.get("task_id") or "").strip().lower()
                    title = str(mdata.get("title") or "").strip().lower()
                    slug_subj = report_factory.slugify(subj).lower() if subj else ""
                    if not (
                        (mtid and mtid == task_id.lower())
                        or (subj and (subj in match_tokens or slug_subj in match_tokens))
                        or task_id.lower() in title
                        or task_id.lower() in mf_path.name.lower()
                    ):
                        continue
                    for art in list(mdata.get("artifacts") or []) + list(mdata.get("files") or []):
                        if not isinstance(art, dict):
                            continue
                        afn = Path(str(art.get("file") or art.get("path") or art.get("name") or "")).name
                        if not afn:
                            continue
                        try:
                            os.remove(safe_child_path(str(rdir), afn))
                            reports_deleted += 1
                        except (OSError, ValueError):
                            pass
                        forget_owner(f"report_file:{afn}")
                    try:
                        os.remove(safe_child_path(str(rdir), mf_path.name))
                        reports_deleted += 1
                    except (OSError, ValueError):
                        pass
                    forget_owner(f"report:{mf_path.name}")
                    forget_owner(f"report_file:{mf_path.name}")

            mdir = media_forensics.media_dir()
            if mdir.is_dir():
                for mp in list(mdir.iterdir()):
                    if mp.is_file() and (
                        mp.name.startswith(f"{task_id}_")
                        or mp.name.startswith(f"{task_id}-")
                        or mp.stem == task_id
                    ):
                        try:
                            os.remove(safe_child_path(str(mdir), mp.name))
                            reports_deleted += 1
                        except (OSError, ValueError):
                            pass
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning("DELETE_TASK_ARTIFACT_PURGE_WARN: %s", exc)

        if not (
            removed_snapshot
            or file_deleted
            or purged_crystals
            or purged_changes
            or purged_hindsight
            or checkpoints_deleted
            or reports_deleted
        ):
            return JSONResponse(
                {"error": {"code": "NOT_FOUND", "message": f"Görev bulunamadı: {task_id}"}},
                status_code=404,
            )

        forget_owner(task_id)
        try:
            from agent_core.services.response_cache import build_cache_from_env

            _rc = build_cache_from_env()
            try:
                _rc.purge_operator()
            finally:
                _rc.close()
        except Exception:
            pass

        broadcast_log(
            client_id,
            "INFO",
            f"VERİ SİLME: '{task_id}' görev izleri ve türev hafıza/rapor kayıtları kalıcı olarak silindi.",
        )
        return {
            "status": "deleted",
            "task_id": task_id,
            "snapshot_removed": removed_snapshot is not None,
            "memory_file_deleted": file_deleted,
            "derived_artifacts_deleted": reports_deleted,
        }

    return api_delete_task


def get_task_detail(
    *,
    get_room: Callable[[str], dict],
):
    """Uç nokta fabrikası: ``GET /api/tasks/{task_id}`` handler'ını üretir."""

    async def api_get_task_detail(task_id: str, client_id: str = "default"):
        room = get_room(client_id)
        try:
            if len(task_id) > MAX_TASK_ID_LENGTH:
                raise ValueError
            validate_identifier(task_id, field="task_id")
            mem_path = safe_child_path(
                room["executor"].memory.storage_path,
                f"{task_id}.json",
            )
        except ValueError:
            return JSONResponse(
                {"error": {"code": "INVALID_TASK_ID", "message": "Invalid task identifier"}},
                status_code=400,
            )

        if not guard_task(room, task_id, None):
            raise TaskForbiddenError(task_id)

        disk_data: dict | None = None
        if os.path.exists(mem_path):
            try:
                with open(mem_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    disk_data = loaded
            except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                return JSONResponse(
                    {"error": {"code": "MEMORY_CORRUPTED", "message": "Görev belleği okunamadı"}},
                    status_code=409,
                )

        active_snap = room.get("active_tasks", {}).get(task_id)
        if disk_data is None and active_snap is None:
            return JSONResponse(
                {"error": {"code": "NOT_FOUND", "message": f"Görev bulunamadı: {task_id}"}},
                status_code=404,
            )

        import hashlib as _hashlib
        import re as _re

        raw_evidence = list((disk_data or {}).get("evidence") or [])
        if not raw_evidence and active_snap is not None:
            raw_evidence = list(getattr(active_snap, "evidence_chain", []) or [])
        evidence = []
        for idx, item in enumerate(raw_evidence):
            if isinstance(item, dict):
                copy_item = dict(item)
                cur_id = str(copy_item.get("evidence_id") or "")
                if not _re.fullmatch(r"ev_[0-9a-f]{20}", cur_id):
                    digest_src = json.dumps({"task_id": task_id, "idx": idx, "item": copy_item}, sort_keys=True, default=str)
                    copy_item["evidence_id"] = "ev_" + _hashlib.sha256(digest_src.encode("utf-8")).hexdigest()[:20]
                evidence.append(copy_item)
            else:
                evidence.append(item)

        return {
            "task_id": task_id,
            "status": (disk_data or {}).get("status") or getattr(active_snap, "status", None) or "unknown",
            "memory_state": (disk_data or {}).get("memory_state") or "READY",
            "last_updated": (disk_data or {}).get("last_updated"),
            "confidence": (disk_data or {}).get("confidence"),
            "halted_reason": (disk_data or {}).get("halted_reason") or getattr(active_snap, "halted_reason", None),
            "target_profile": (disk_data or {}).get("target_profile") or getattr(active_snap, "target_profile", None),
            "evidence_count": len(evidence),
            "evidence": evidence,
            "evidence_chain": evidence,
        }

    return api_get_task_detail
