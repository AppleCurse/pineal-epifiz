"""Kanonik kanıt deposu — bozulmada FAIL-CLOSED davranan tek kaynak.

Bir görevin kanıt zinciri ``storage_path`` altındaki görev başına JSON
dosyasında tutulur. Her okuma bir DURUM üretir: ``EMPTY`` (dosya yok, geçerli
boş), ``READY`` (okunabilir) veya ``CORRUPTED`` (var ama güvenilmez).

Sözleşmeler:
  * Bozuk dosya sessizce ÜZERİNE YAZILMAZ: ``merge_evidence`` reddeder
    (``MemoryCorruptedError``); açık kurtarma için ``quarantine_and_reset``
    bozuk baytları arşivleyip geçerli boş belge kurar.
  * Yazım atomiktir (``_atomic_write``); görev başına kilit + bekleyen sayacı
    ile eşzamanlı erişim serileştirilir.
  * Çakışan iddialar kanıt kaynağı korunarak işaretlenir
    (``_resolve_conflicts``); genel güven yalnız GERÇEK ajan çıktılarından
    hesaplanır (eksiklik nötr güven sayılmaz).

Tüketici: ``backend/api.py``, ``agent_core/task_executor.py``.
Test: ``tests/unit/test_canonical_memory_conflicts.py``,
``tests/unit/test_canonical_memory_recovery.py``, ``tests/integration/test_canonical_memory.py``.
"""

import asyncio
import json
import logging
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional


logger = logging.getLogger(__name__)


class MemoryState(str, Enum):
    """Machine-readable state of one task's canonical memory."""

    EMPTY = "EMPTY"
    READY = "READY"
    CORRUPTED = "CORRUPTED"


class MemoryCorruptedError(RuntimeError):
    """Raised when canonical memory exists but cannot be trusted."""

    error_code = "MEMORY_CORRUPTED"

    def __init__(self, task_id: str, reason: str, path: str):
        self.task_id = task_id
        self.reason = reason
        self.path = path
        super().__init__(f"{self.error_code}: task {task_id} canonical memory is corrupt ({reason})")


class _LockEntry:
    """Bir task'ın kilidi + onu bekleyen sayısı (geri kazanım için)."""

    __slots__ = ("lock", "waiters")

    def __init__(self):
        self.lock = asyncio.Lock()
        self.waiters = 0


class CanonicalMemory:
    """Canonical evidence store with fail-closed corruption semantics.

    A missing task file is empty memory. An existing malformed task file is
    corrupted memory and is never interpreted as empty or overwritten by a
    normal merge. Recovery is an explicit, auditable operation.
    """

    def __init__(self, storage_path: str = "./memory/"):
        self.storage_path = storage_path
        os.makedirs(storage_path, exist_ok=True)
        # [AUDIT P2-13] Ölçülen: 5.000 merge_evidence -> 5.000 kalıcı
        # asyncio.Lock (izole 0.80 MB, 167 bayt/girdi) ve hiçbir zaman
        # silinmiyordu. defaultdict her task_id için kalıcı girdi üretir.
        # Artık sözlük yalnızca AKTİF BEKLEYENİ olan kilitleri tutar:
        # boyut toplam task sayısıyla değil eşzamanlılıkla sınırlı.
        self._locks: Dict[str, "_LockEntry"] = {}

    @asynccontextmanager
    async def _task_lock(self, task_id: str):
        entry = self._locks.get(task_id)
        if entry is None:
            entry = _LockEntry()
            self._locks[task_id] = entry
        entry.waiters += 1
        try:
            async with entry.lock:
                yield
        finally:
            entry.waiters -= 1
            # Son bekleyen ayrıldıysa girdiyi bırak; yalnızca hâlâ AYNI
            # nesne duruyorsa (araya yeni bekleyen girmiş olabilir).
            if entry.waiters == 0 and self._locks.get(task_id) is entry:
                del self._locks[task_id]

    @staticmethod
    def _validate_task_id(task_id: str):
        if not re.match(r"^[a-zA-Z0-9_-]+$", task_id):
            raise ValueError(f"Geçersiz task_id formatı: {task_id}")

    def _profile_file(self, task_id: str) -> str:
        from agent_core.utils.security import safe_child_path

        self._validate_task_id(task_id)
        return safe_child_path(self.storage_path, f"{task_id}.json")

    @staticmethod
    def _inspection(
        task_id: str,
        state: MemoryState,
        *,
        data: Optional[dict] = None,
        reason: Optional[str] = None,
    ) -> dict:
        return {
            "task_id": task_id,
            "state": state.value,
            "data": data,
            "error_code": MemoryCorruptedError.error_code if state is MemoryState.CORRUPTED else None,
            "reason": reason,
        }

    def inspect_task_memory(self, task_id: str) -> dict:
        """Return EMPTY, READY, or CORRUPTED without hiding malformed data."""
        profile_file = self._profile_file(task_id)
        if not os.path.exists(profile_file):
            return self._inspection(task_id, MemoryState.EMPTY)

        try:
            with open(profile_file, "r", encoding="utf-8") as handle:
                content = handle.read()
        except UnicodeDecodeError:
            return self._inspection(task_id, MemoryState.CORRUPTED, reason="INVALID_UTF8")

        if not content.strip():
            return self._inspection(task_id, MemoryState.CORRUPTED, reason="EMPTY_FILE")

        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            return self._inspection(task_id, MemoryState.CORRUPTED, reason="INVALID_JSON")

        if not isinstance(data, dict):
            return self._inspection(task_id, MemoryState.CORRUPTED, reason="INVALID_ROOT_TYPE")
        if "evidence" in data and not isinstance(data["evidence"], list):
            return self._inspection(task_id, MemoryState.CORRUPTED, reason="INVALID_EVIDENCE_TYPE")
        stored_task_id = data.get("task_id")
        if stored_task_id is not None and stored_task_id != task_id:
            return self._inspection(task_id, MemoryState.CORRUPTED, reason="TASK_ID_MISMATCH")
        return self._inspection(task_id, MemoryState.READY, data=data)

    @staticmethod
    def _atomic_write(profile_file: str, payload: str) -> None:
        temp_file = f"{profile_file}.tmp"
        with open(temp_file, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_file, profile_file)

    def _serialize(self, task_id: str, evidence: List[Dict], **metadata) -> str:
        document = {
            "task_id": task_id,
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "evidence": evidence,
            "confidence": self._calculate_overall_confidence(evidence),
        }
        document.update(metadata)
        return json.dumps(document, indent=2, ensure_ascii=False, default=str)

    @staticmethod
    def _raise_if_corrupted(task_id: str, profile_file: str, inspection: dict) -> None:
        if inspection["state"] == MemoryState.CORRUPTED.value:
            raise MemoryCorruptedError(task_id, inspection["reason"] or "UNKNOWN", profile_file)

    async def merge_evidence(
        self, task_id: str, evidence_chain: List[Dict], metadata: Optional[Dict] = None
    ):
        """Merge evidence atomically, refusing to overwrite corrupted memory.

        [FAZ B · B7] `metadata` (örn. `target_profile`) korunur: eskiden her
        birleştirmede belge yalnız kanıttan yeniden kuruluyor, daha önce
        yazılmış üst veri (hedef profili, kurtarma kaydı) SİLİNİYORDU.
        """
        profile_file = self._profile_file(task_id)

        async with self._task_lock(task_id):
            inspection = await asyncio.to_thread(self.inspect_task_memory, task_id)
            self._raise_if_corrupted(task_id, profile_file, inspection)
            existing = inspection["data"] or {}
            merged = self._resolve_conflicts(existing.get("evidence", []), evidence_chain)
            carried = {
                key: value
                for key, value in (existing or {}).items()
                if key not in {"task_id", "last_updated", "evidence", "confidence"}
            }
            if metadata:
                carried.update(metadata)
            payload = self._serialize(task_id, merged, **carried)
            await asyncio.to_thread(self._atomic_write, profile_file, payload)

        raw_ttl = os.environ.get("PINEAL_RETENTION_DAYS", "").strip()
        if raw_ttl:
            try:
                ttl_val = float(raw_ttl)
                if ttl_val > 0:
                    await asyncio.to_thread(self.purge_expired, ttl_val)
            except ValueError:
                pass

    def purge_expired(
        self,
        retention_days: Optional[float] = None,
        *,
        now: Optional[datetime] = None,
    ) -> List[str]:
        """Delete canonical task memory files older than ``retention_days`` days.

        Returns the sorted list of purged ``task_id`` identifiers. Non-task files
        (such as ``learnings.json`` or ledger subdirectories) are untouched.
        """
        eff_days = retention_days
        if eff_days is None:
            raw_env = os.environ.get("PINEAL_RETENTION_DAYS", "").strip()
            if not raw_env:
                return []
            try:
                eff_days = float(raw_env)
            except ValueError:
                return []
        if eff_days <= 0:
            return []

        ref_now = now or datetime.now(timezone.utc)
        max_age_seconds = float(eff_days) * 86400.0
        purged: List[str] = []
        if not os.path.isdir(self.storage_path):
            return purged

        try:
            from backend.security.principal import current_principal
            from backend.security.task_ownership import owner_of

            active_principal = current_principal()
        except Exception:
            active_principal = None
            owner_of = None  # type: ignore[assignment]

        for fname in sorted(os.listdir(self.storage_path)):
            if (
                not fname.endswith(".json")
                or fname == "learnings.json"
                or fname.startswith("learnings_")
            ):
                continue
            stem = fname[:-5]
            if stem.endswith("_profile"):
                stem = stem[:-8]
            if active_principal is not None and owner_of is not None:
                task_owner = owner_of(stem)
                if active_principal != "root":
                    if task_owner != active_principal:
                        continue
                elif task_owner not in (None, "root"):
                    continue
            fpath = os.path.join(self.storage_path, fname)
            if not os.path.isfile(fpath):
                continue
            file_dt: Optional[datetime] = None
            try:
                with open(fpath, "r", encoding="utf-8") as fh:
                    doc = json.load(fh)
                if isinstance(doc, dict) and isinstance(doc.get("last_updated"), str):
                    parsed = datetime.fromisoformat(doc["last_updated"].replace("Z", "+00:00"))
                    file_dt = parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
            except Exception:
                file_dt = None
            if file_dt is None:
                try:
                    file_dt = datetime.fromtimestamp(os.path.getmtime(fpath), tz=timezone.utc)
                except OSError:
                    continue
            age_seconds = (ref_now - file_dt).total_seconds()
            if age_seconds > max_age_seconds:
                try:
                    os.remove(fpath)
                    if stem and stem not in purged:
                        purged.append(stem)
                except OSError:
                    continue
        return purged

    async def quarantine_and_reset(self, task_id: str) -> dict:
        """Explicitly archive corrupt bytes and install a valid empty document.

        This operation is intentionally separate from reads and normal writes.
        It refuses to run unless the current canonical file is corrupt.
        """
        profile_file = self._profile_file(task_id)
        async with self._task_lock(task_id):
            inspection = await asyncio.to_thread(self.inspect_task_memory, task_id)
            if inspection["state"] != MemoryState.CORRUPTED.value:
                raise ValueError(f"Task {task_id} memory is not corrupted")

            recovered_at = datetime.now(timezone.utc)
            corrupt_path = (
                f"{profile_file}.corrupt."
                f"{recovered_at.strftime('%Y%m%dT%H%M%S%fZ')}"
            )
            payload = self._serialize(
                task_id,
                [],
                recovery={
                    "action": "QUARANTINE_AND_RESET",
                    "reason": inspection["reason"],
                    "recovered_at": recovered_at.isoformat(),
                    "quarantine_file": os.path.basename(corrupt_path),
                },
            )

            def activate_recovery() -> None:
                temp_file = f"{profile_file}.recovery.tmp"
                with open(temp_file, "w", encoding="utf-8") as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(profile_file, corrupt_path)
                try:
                    os.replace(temp_file, profile_file)
                except BaseException:
                    # Best-effort rollback keeps the original canonical bytes at
                    # their original path if recovery activation fails.
                    os.replace(corrupt_path, profile_file)
                    raise

            await asyncio.to_thread(activate_recovery)
            logger.warning(
                "Canonical memory quarantined and reset for task %s: %s",
                task_id,
                inspection["reason"],
            )
            return {
                "task_id": task_id,
                "state": MemoryState.READY.value,
                "action": "QUARANTINE_AND_RESET",
                "previous_state": MemoryState.CORRUPTED.value,
                "reason": inspection["reason"],
                "quarantine_path": corrupt_path,
            }

    def _resolve_conflicts(self, old: List[Dict], new: List[Dict]) -> List[Dict]:
        """Preserve provenance and mark conflicting claim evidence explicitly.

        Evidence must never be silently reordered or discarded merely because a
        confidence field exists at a different nesting level. Exact duplicates
        are coalesced; conflicting claim verdicts remain visible to reviewers.
        """
        # (1) Tam kopyaları birleştir (fingerprint).
        deduped = []
        seen = set()
        for item in old + new:
            fingerprint = json.dumps(item, sort_keys=True, default=str)
            if fingerprint not in seen:
                seen.add(fingerprint)
                deduped.append(item)

        # [FIX #9] Retry kontaminasyonu: aynı (agent, evidence_type,
        # source_agent) anahtarına sahip ESKİ kayıtlar güncel kayıt
        # tarafından İPTAL EDİLİR (last-wins). Eski kod yalnızca TAM
        # kopyaları birleştiriyordu; yeniden çalıştırılan bir ajanın
        # önceki denemeden kalan eski çıktısı kanonik hafızada yeni
        # çıktıyla yan yana kalıyor ve confidence / downstream okumaları
        # kirliyordu. source_agent dahil edildi: verification_note
        # kayıtları agent="deep_research" ile farklı source_agent'ları
        # ayırt etmek ZORUNDADIR (her ajanın notu ayrı yaşar).
        def _key(item) -> tuple:
            if not isinstance(item, dict):
                return ("__nondict__", id(item))
            agent = item.get("agent")
            etype = item.get("evidence_type")
            if not agent or not etype:
                # Kimlik taşımayan kayıt (düz dict / legacy): supersede
                # UYGULANMAZ — kümülatif eski davranış korunur. Her kayıt
                # benzersiz anahtarla temsil edilir (id), asla düşmez.
                return ("__legacy__", id(item))
            return (
                str(agent),
                str(etype),
                str(item.get("source_agent", "")),
            )

        last_index = {}
        for index, item in enumerate(deduped):
            last_index[_key(item)] = index
        merged = [
            item for index, item in enumerate(deduped)
            if last_index[_key(item)] == index
        ]
        superseded = len(deduped) - len(merged)
        if superseded:
            logger.info(
                "merge_evidence: %s eski kanit kaydi (agent,evidence_type) "
                "anahatryla guncel kayit tarafindan iptal edildi",
                superseded,
            )

        # (2) Çelişen claim'i işaretley (mutasyon merged üzerindeki
        # aynı dict referanslarında çalışır).
        claims = {}
        for index, item in enumerate(merged):
            result = item.get("result", {}) if isinstance(item, dict) else {}
            if not isinstance(result, dict):
                continue
            claim = result.get("claim_text")
            verdict = result.get("truth_status")
            if claim and verdict:
                claims.setdefault(claim.strip().casefold(), []).append((index, verdict))

        for entries in claims.values():
            verdicts = {verdict for _, verdict in entries}
            if len(verdicts) > 1:
                conflicting_indexes = [index for index, _ in entries]
                for index, _ in entries:
                    merged[index]["conflict_status"] = "CONTRADICTED"
                    merged[index]["conflicts_with"] = [i for i in conflicting_indexes if i != index]
        return merged

    def get_task_memory(self, task_id: str) -> dict:
        """Read trusted memory; return {} only when no canonical file exists."""
        profile_file = self._profile_file(task_id)
        inspection = self.inspect_task_memory(task_id)
        self._raise_if_corrupted(task_id, profile_file, inspection)
        return inspection["data"] or {}

    def _calculate_overall_confidence(self, evidence: List[Dict]) -> float:
        """Calculate confidence only from actual agent outputs."""
        values: List[float] = []
        for item in evidence:
            if not isinstance(item, dict):
                continue
            if item.get("evidence_type") not in (None, "agent_output"):
                continue
            result = item.get("result")
            if not isinstance(result, dict):
                continue
            confidence = result.get("confidence")
            if isinstance(confidence, (int, float)) and not isinstance(confidence, bool):
                values.append(float(confidence))
        if not values:
            return 0.0
        return round(sum(values) / len(values), 3)
