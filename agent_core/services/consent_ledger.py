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


def hash_subject(subject: str) -> str:
    normalized = (subject or "").strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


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
    """Append one immutable consent audit record to ``consent-records.jsonl``."""
    if not consent_declared:
        raise ValueError("Açık rıza beyanı olmadan rıza defterine onay kaydı yazılamaz.")

    eff_retention = (
        int(retention_days)
        if retention_days is not None
        else int(os.environ.get("PINEAL_RETENTION_DAYS", "30") or "30")
    )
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
    }

    ledger_path = _default_ledger_path(storage_root)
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
