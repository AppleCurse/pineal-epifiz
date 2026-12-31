"""Denetlenebilir açık rıza ve işleme amacı defteri (`memory/ledger/consent-records.jsonl`).

Bireysel profil incelemelerinde yalnızca bellek içi bir ``subject_consent=True``
bayrağıyla yetinilmez; görevin başlatıldığı anda operatör/oda kimliği, hukuki
dayanak, işleme amacı, saklama süresi tavanı (TTL) ve zaman damgası ekleme-salt
(append-only) denetim defterine mühürlenir.

Mahremiyet ilkesi (``MinorGate`` ile aynı standart): hedef URL veya kullanıcı
adı ham metin olarak deftere YAZILMAZ; yalnızca ``sha256`` özeti tutulur.

Tüketici: ``backend/api.py`` (``/api/initiate`` ve ``/api/aspasia/command``).
Test: ``tests/integration/test_epistemic_and_consent_honesty.py``.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_LEDGER_REL = os.path.join("memory", "ledger", "consent-records.jsonl")


def _default_ledger_path(storage_root: str | None = None) -> Path:
    env_override = os.environ.get("PINEAL_CONSENT_LEDGER_PATH", "").strip()
    if env_override:
        return Path(env_override)
    base = Path(storage_root) if storage_root else Path(os.environ.get("PINEAL_MEMORY_PATH", "./memory"))
    return base / "ledger" / "consent-records.jsonl"


def _ledger_hmac_key() -> bytes:
    secret = (
        os.environ.get("PINEAL_LEDGER_HMAC_KEY", "").strip()
        or os.environ.get("PINEAL_TOKEN", "").strip()
        or "pineal-default-audit-hmac-v1"
    )
    return secret.encode("utf-8")


def hash_subject(subject: str) -> str:
    normalized = (subject or "").strip().lower()
    pepper = os.environ.get("PINEAL_LEDGER_HMAC_KEY", "").strip()
    if pepper:
        return hmac.new(pepper.encode("utf-8"), normalized.encode("utf-8"), hashlib.sha256).hexdigest()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _compute_entry_hmac(payload: dict[str, Any], key: bytes) -> str:
    body = {k: v for k, v in payload.items() if k != "entry_hmac"}
    canonical = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hmac.new(key, canonical, hashlib.sha256).hexdigest()


def _last_entry_hmac(ledger_path: Path) -> str:
    if not ledger_path.is_file():
        return "0" * 64
    last = "0" * 64
    try:
        with open(ledger_path, "r", encoding="utf-8") as fh:
            for raw in fh:
                raw = raw.strip()
                if not raw:
                    continue
                parsed = json.loads(raw)
                if isinstance(parsed, dict) and isinstance(parsed.get("entry_hmac"), str):
                    last = parsed["entry_hmac"]
    except (OSError, json.JSONDecodeError):
        pass
    return last


def record_consent_entry(
    *,
    task_id: str,
    subject: str,
    client_id: str,
    operator_id: str | None = None,
    consent_declared: bool = True,
    legal_basis: str = "explicit_subject_consent",
    purpose: str = "profile_investigation",
    retention_days: int | None = None,
    channel: str = "api_initiate",
    storage_root: str | None = None,
) -> dict[str, Any]:
    """Append one immutable, HMAC-chained consent audit record to ``consent-records.jsonl``."""
    if not consent_declared:
        raise ValueError("Açık rıza beyanı olmadan rıza defterine onay kaydı yazılamaz.")

    eff_retention = (
        int(retention_days)
        if retention_days is not None
        else int(os.environ.get("PINEAL_RETENTION_DAYS", "30") or "30")
    )
    ledger_path = _default_ledger_path(storage_root)
    prev_hmac = _last_entry_hmac(ledger_path)
    entry: dict[str, Any] = {
        "schema_version": "consent-ledger-v1",
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "task_id": str(task_id),
        "subject_sha256": hash_subject(subject),
        "client_id": str(client_id or "default"),
        "operator_id": str(operator_id or "anonymous"),
        "consent_declared": True,
        "legal_basis": str(legal_basis or "explicit_subject_consent")[:128],
        "purpose": str(purpose or "profile_investigation")[:256],
        "retention_days": max(1, eff_retention),
        "channel": str(channel or "api_initiate")[:64],
        "prev_hmac": prev_hmac,
    }
    entry["entry_hmac"] = _compute_entry_hmac(entry, _ledger_hmac_key())

    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n"
    with open(ledger_path, "a", encoding="utf-8") as fh:
        fh.write(line)
    return entry


def read_consent_entries(storage_root: str | None = None) -> list[dict[str, Any]]:
    """Read recorded consent audit entries for verification and inspection."""
    ledger_path = _default_ledger_path(storage_root)
    if not ledger_path.is_file():
        return []
    entries: list[dict[str, Any]] = []
    with open(ledger_path, "r", encoding="utf-8") as fh:
        for raw in fh:
            raw = raw.strip()
            if not raw:
                continue
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    entries.append(parsed)
            except json.JSONDecodeError:
                continue
    return entries


def verify_consent_ledger(storage_root: str | None = None) -> bool:
    """[GENESIS G0.6] Rıza defteri HMAC zincirini doğrular (tahrifat/satır silme tespiti)."""
    key = _ledger_hmac_key()
    prev = "0" * 64
    for entry in read_consent_entries(storage_root):
        sig = entry.get("entry_hmac")
        if not isinstance(sig, str) or entry.get("prev_hmac") != prev:
            return False
        expected = _compute_entry_hmac(entry, key)
        if not hmac.compare_digest(sig, expected):
            return False
        prev = sig
    return True
