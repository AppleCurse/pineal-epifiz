"""GÖREV SAHİPLİĞİ — kanıt deposu oda başına ayrışmıyordu; bu modül kapatır.

Problem (ölçüldü, ``GO_LIVE.md`` §4):
    Görev kayıtları ``CanonicalMemory(storage_path)`` altında YALNIZ ``task_id``
    ile anahtarlanmış düz bir dosya alanıdır
    (``agent_core/services/canonical_memory.py``: ``safe_child_path(storage_path,
    f"{task_id}.json")``) ve ``storage_path`` ``PINEAL_MEMORY_PATH``'ten gelir.
    Yani tüm odalar AYNI klasörü paylaşır ve kayıtta oda/operatör damgası yoktur.
    Oda mührü (``principal.enforce_room_ownership``) bu yüzden yalnız ODA ADI
    sınırını koruyordu: operatör B, KENDİ ``client_id``'siyle A'nın görevini
    listeleyebiliyor ve ``DELETE /api/tasks/{id}`` ile kanıt dosyasını diskten
    kalıcı silebiliyordu.

Çözüm: kalıcı ``task_id -> principal`` sahiplik kaydı.
    * Kayıt SQLite'ta tutulur (``PINEAL_TASK_OWNERS_DB``, varsayılan
      ``PINEAL_MEMORY_PATH/task_owners.db``): süreç yeniden başlayınca sahiplik
      KAYBOLMAZ — süreç içi sözlük bu işi görmezdi, çünkü silme kalıcıdır.
    * Semantik ``enforce_room_ownership`` ile BİREBİR aynıdır:
        - ``principal is None`` (kimlik doğrulama kapalı / development) -> mühür
          uygulanmaz, hiçbir şey yazılmaz, bugünkü davranış korunur.
        - Kayıt YOK -> yalnız kök kimlik eski kayıtları sahiplenebilir;
          diğer operatörler reddedilir, kanıt dosyasına dokunulmaz.
        - Kayıt VAR ve sahibi FARKLI -> ``"forbidden"`` (çağıran 403 üretir).

Tek ``PINEAL_TOKEN`` paylaşan dağıtımda herkes aynı principal'dır; sahiplik
ayrıştırmaz. Operatörleri ayırt etmek için ``PINEAL_OPERATOR_TOKENS`` gerekir
(bkz. ``.env.example``).
"""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
import json
from collections.abc import Iterator, MutableMapping
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

__all__ = [
    "MinorCaseStore",
    "TaskForbiddenError",
    "adopt",
    "db_path",
    "forget_owner",
    "minor_cases_db_path",
    "owner_of",
    "record_owner",
    "task_access",
]

#: Farklı bir operatöre kayıtlı göreve erişim denemesi.
#: ``RoomForbiddenError`` ile aynı gövde sözleşmesini paylaşır: yanıt görev
#: kimliğini DOĞRULAMAZ, çünkü başkasının görev adının VARLIĞI bile bilgidir.
FORBIDDEN = "forbidden"


class TaskForbiddenError(RuntimeError):
    """Başka bir operatöre kayıtlı göreve erişim denemesi."""

    def __init__(self, task_id: str):
        self.task_id = task_id
        super().__init__("ROOM_FORBIDDEN")


def db_path() -> str:
    """Sahiplik veritabanının yolu (env ile taşınabilir; testler izole eder)."""
    explicit = os.getenv("PINEAL_TASK_OWNERS_DB", "").strip()
    if explicit:
        return explicit
    memory_root = os.getenv("PINEAL_MEMORY_PATH", "./memory/")
    return os.path.join(memory_root, "task_owners.db")


_lock = threading.Lock()


def _connect() -> Optional[sqlite3.Connection]:
    """Bağlantıyı aç; çağıranlar None sonucunu güvenli ret olarak ele alır."""
    path = db_path()
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        connection = sqlite3.connect(path, timeout=5.0)
        connection.execute(
            "CREATE TABLE IF NOT EXISTS task_owners ("
            " task_id TEXT PRIMARY KEY,"
            " principal TEXT NOT NULL,"
            " created_at REAL NOT NULL DEFAULT (strftime('%s','now')))"
        )
        connection.commit()
        return connection
    except (OSError, sqlite3.Error) as exc:  # pragma: no cover - FS hatası
        logger.warning("TASK_OWNERS_DB_UNAVAILABLE: %s", str(exc)[:160])
        return None


def owner_of(task_id: str) -> Optional[str]:
    """Görevin kayıtlı sahibi; kayıt yoksa/okunamadıysa ``None``."""
    if not task_id:
        return None
    connection = _connect()
    if connection is None:
        return None
    try:
        row = connection.execute(
            "SELECT principal FROM task_owners WHERE task_id = ?", (task_id,)
        ).fetchone()
        return row[0] if row else None
    except sqlite3.Error as exc:  # pragma: no cover - bozuk DB
        logger.warning("TASK_OWNER_READ_FAILED: %s", str(exc)[:160])
        return None
    finally:
        connection.close()


def record_owner(task_id: str, principal: Optional[str]) -> bool:
    """Sahipliği kaydet; doğrulanamayan yazmayı başarısız say.

    Kimlik doğrulaması kapalı geliştirme ortamında sahiplik kaydı gerekmez.
    """
    if not principal:
        return True
    if not task_id:
        return False
    connection = _connect()
    if connection is None:
        return False
    try:
        with _lock:
            connection.execute(
                "INSERT OR IGNORE INTO task_owners (task_id, principal) VALUES (?, ?)",
                (task_id, principal),
            )
            connection.commit()
            row = connection.execute(
                "SELECT principal FROM task_owners WHERE task_id = ?", (task_id,)
            ).fetchone()
            return bool(row and row[0] == principal)
    except sqlite3.Error as exc:  # pragma: no cover - bozuk DB
        logger.warning("TASK_OWNER_WRITE_FAILED: %s", str(exc)[:160])
        return False
    finally:
        connection.close()


def adopt(task_id: str, principal: Optional[str]) -> bool:
    """Sahibi bilinmeyen eski kayıtları yalnız root geçiş kapsamında sahiplenir."""
    return principal == "root" and record_owner(task_id, principal)


def forget_owner(task_id: str) -> bool:
    """Silinen görevin sahiplik kaydını tablodan temizler."""
    if not task_id:
        return False
    connection = _connect()
    if connection is None:
        return False
    try:
        with _lock:
            cur = connection.execute(
                "DELETE FROM task_owners WHERE task_id = ?", (task_id,)
            )
            connection.commit()
            return bool(cur.rowcount)
    except sqlite3.Error as exc:  # pragma: no cover - bozuk DB
        logger.warning("TASK_OWNER_DELETE_FAILED: %s", str(exc)[:160])
        return False
    finally:
        connection.close()


def task_access(task_id: str, principal: Optional[str]) -> Optional[str]:
    """Görev erişim kararı — fail-closed mimarisi (atomik sahiplenme).

    Dönüş:
      * ``None``        -> erişim SERBEST (kayıt yazıldı/taşındı ya da kimlik
                           doğrulama kapalı).
      * ``"forbidden"`` -> görev BAŞKA bir operatöre kayıtlı ya da veritabanı
                           erişilemez durumda; çağıran 403 (``TaskForbiddenError``)
                           veya güvenli ret üretmelidir.
    """
    if principal is None:
        return None
    connection = _connect()
    if connection is None:
        return FORBIDDEN
    try:
        with _lock:
            row = connection.execute(
                "SELECT principal FROM task_owners WHERE task_id = ?", (task_id,)
            ).fetchone()
            existing = row[0] if row else None
            if existing is None:
                # Unknown legacy ownership cannot safely be inferred from an
                # arbitrary operator's knowledge of the identifier.
                if principal != "root":
                    return FORBIDDEN
                if task_id and principal:
                    connection.execute(
                        "INSERT OR IGNORE INTO task_owners (task_id, principal) VALUES (?, ?)",
                        (task_id, principal),
                    )
                    connection.commit()
                    # Another process may have inserted a different owner after
                    # our SELECT; INSERT OR IGNORE alone is not proof of ownership.
                    row = connection.execute(
                        "SELECT principal FROM task_owners WHERE task_id = ?", (task_id,)
                    ).fetchone()
                    existing = row[0] if row else None
                if existing != principal:
                    return FORBIDDEN
                return None
    except sqlite3.Error as exc:  # pragma: no cover - bozuk DB
        logger.warning("TASK_ACCESS_DB_ERROR: %s", str(exc)[:160])
        return FORBIDDEN
    finally:
        connection.close()

    if existing != principal:
        logger.warning(
            "TASK_FORBIDDEN: principal=%s başka bir operatöre kayıtlı göreve "
            "erişmeye çalıştı (task_id uzunluğu=%d)",
            principal,
            len(task_id or ""),
        )
        return FORBIDDEN
    return None


# ─────────────────────────────────────────────────────────────────────────────
# [GENESIS G0.2] KALICI ÇOCUK KİLİDİ DEPOSU (SQLite + RAM fail-closed yedek)
# ─────────────────────────────────────────────────────────────────────────────
_minor_lock = threading.RLock()
_minor_ram_fallback: dict[str, dict[str, Any]] = {}


def minor_cases_db_path() -> str:
    """Çocuk beyanları veritabanı yolu (süreç yeniden başlasa da kilit düşmez)."""
    explicit = os.getenv("PINEAL_MINOR_CASES_DB", "").strip()
    if explicit:
        return os.path.abspath(explicit)
    ledger = os.getenv("PINEAL_MINOR_LEDGER_PATH", "").strip()
    if ledger:
        return os.path.abspath(str(Path(ledger).with_suffix(".db")))
    memory_root = os.getenv("PINEAL_MEMORY_PATH", "./memory/")
    return os.path.abspath(os.path.join(memory_root, "minor_cases.db"))


def _connect_minor() -> Optional[sqlite3.Connection]:
    path = minor_cases_db_path()
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(path, timeout=5.0)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS minor_cases ("
            " client_id TEXT PRIMARY KEY,"
            " payload TEXT NOT NULL,"
            " updated_at REAL NOT NULL DEFAULT (strftime('%s','now')))"
        )
        conn.commit()
        return conn
    except (OSError, sqlite3.Error) as exc:
        logger.error("MINOR_CASES_DB_UNAVAILABLE (RAM fail-closed aktif): %s", str(exc)[:160])
        return None


def _serialize_minor_value(value: Any) -> str:
    from agent_core.safety import MinorCaseContext

    if isinstance(value, MinorCaseContext):
        return json.dumps(
            {
                "subject_is_minor": bool(value.subject_is_minor),
                "case_type": value.case_type,
                "family_notified": bool(value.family_notified),
                "reason": value.reason,
                "verified": bool(value.verified),
                "council_approvals": list(value.council_approvals),
                "case_id": value.case_id,
            },
            ensure_ascii=False,
        )
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return json.dumps({"__corrupt__": True}, ensure_ascii=False)


def _deserialize_minor_payload(payload: str) -> Any:
    from agent_core.safety import coerce_minor_case

    try:
        raw = json.loads(payload)
    except Exception:
        return ["__corrupt_sqlite_payload__"]
    if isinstance(raw, dict) and raw.get("__corrupt__") is True:
        return ["__corrupt_entry__"]
    case = coerce_minor_case(raw)
    return case if case is not None else ["__corrupt_none__"]


class MinorCaseStore(MutableMapping[str, Any]):
    """``app.state.minor_cases`` için sözlük-uyumlu, SQLite-kalıcı fail-closed depo."""

    def _ram(self) -> dict[str, Any]:
        return _minor_ram_fallback.setdefault(minor_cases_db_path(), {})

    def __getitem__(self, key: str) -> Any:
        with _minor_lock:
            ram = self._ram()
            conn = _connect_minor()
            if conn is None:
                if key in ram:
                    return ram[key]
                raise KeyError(key)
            try:
                row = conn.execute(
                    "SELECT payload FROM minor_cases WHERE client_id = ?", (key,)
                ).fetchone()
            except sqlite3.Error:
                if key in ram:
                    return ram[key]
                raise KeyError(key)
            finally:
                conn.close()
            if row is not None:
                return _deserialize_minor_payload(row[0])
            if key in ram:
                return ram[key]
            raise KeyError(key)

    def __setitem__(self, key: str, value: Any) -> None:
        serialized = _serialize_minor_value(value)
        with _minor_lock:
            self._ram()[key] = value
            conn = _connect_minor()
            if conn is None:
                return
            try:
                conn.execute(
                    "INSERT INTO minor_cases (client_id, payload, updated_at)"
                    " VALUES (?, ?, strftime('%s','now'))"
                    " ON CONFLICT(client_id) DO UPDATE SET"
                    " payload = excluded.payload, updated_at = excluded.updated_at",
                    (key, serialized),
                )
                conn.commit()
            except sqlite3.Error as exc:
                logger.error("MINOR_CASES_WRITE_FAILED (RAM fail-closed korundu): %s", str(exc)[:160])
            finally:
                conn.close()

    def __delitem__(self, key: str) -> None:
        with _minor_lock:
            ram_had = key in self._ram()
            self._ram().pop(key, None)
            conn = _connect_minor()
            if conn is None:
                if not ram_had:
                    raise KeyError(key)
                return
            try:
                cur = conn.execute("DELETE FROM minor_cases WHERE client_id = ?", (key,))
                conn.commit()
                db_had = bool(cur.rowcount)
            except sqlite3.Error as exc:
                logger.error("MINOR_CASES_DELETE_FAILED: %s", str(exc)[:160])
                db_had = False
            finally:
                conn.close()
            if not (ram_had or db_had):
                raise KeyError(key)

    def __iter__(self) -> Iterator[str]:
        with _minor_lock:
            keys = set(self._ram().keys())
            conn = _connect_minor()
            if conn is not None:
                try:
                    rows = conn.execute("SELECT client_id FROM minor_cases").fetchall()
                    keys.update(r[0] for r in rows)
                except sqlite3.Error:
                    pass
                finally:
                    conn.close()
            return iter(sorted(keys))

    def __len__(self) -> int:
        return sum(1 for _ in self.__iter__())

    def clear(self) -> None:
        with _minor_lock:
            self._ram().clear()
            conn = _connect_minor()
            if conn is not None:
                try:
                    conn.execute("DELETE FROM minor_cases")
                    conn.commit()
                except sqlite3.Error:
                    pass
                finally:
                    conn.close()

    def __eq__(self, other: object) -> bool:
        if isinstance(other, dict):
            return {k: self[k] for k in self} == other
        return super().__eq__(other)

