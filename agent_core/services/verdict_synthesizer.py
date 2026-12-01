"""Deterministik Hüküm Belgesi (verdict digest) — [FIX #4]

Aspasia'nin "sorun ne?" / "bu görevde ne buldun?" soruları, ham telemetri
satırlarıyla değil, KANIT'TAN derlenmiş yapılandırılmış bir özetle
cevaplanmalıdır. Bu modül HERHANGİ BİR LLM ÇAĞRISI YAPMAZ:

- room_state['active_tasks'] içinden odaktaki / en taze zaman damgalı
  snapshot'ı seçer (dict sırasına güvenmez) ve evidence_chain'ini okur;
- gerekçe/hata/desteklenmeyen-iddia alanları ve ``data_confidence=False``
  çıktılar hükme bulgu olarak KATILMAZ (karar dışı diye etiketlenir);
- her madde: ajan + kanıt tipi + bulgu çekirdeği (<=280 karakter);
- toplam bütçe: 2000 karakter (deterministik tavan);
- kanıt yoksa dürüst "(kanıt kaydı yok)" satırı — uydurma HÜKÜM ÜRETİLMEZ.

Çıktı Aspasia persona'sına "HÜKÜM BELGESİ" bloğu olarak verilir; persona
onu doğal dile çevirir, tıbbi/hukuki yoruma dönüştürmesi prompt'ta yasaklıdır.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, List, Optional

_CLAIM_LIMIT = 280
_TOTAL_BUDGET = 2000
_MAX_LINES = 12
_MIN_CORE_CHARS = 12

#: [P0 · EPİSTEMİK KAPI] Bu alanlar BULGU değildir ve hükme KATILMAZ:
#: ajanın kendi "desteklenmeyen" dediği iddialar, düşüş/hata gerekçeleri,
#: iç denetim izleri ve çalışma zamanı metadata'sı. Eskiden `_core()` bir
#: dict'in >=12 karakterlik HER string değerini hükme yazıyordu; ör.
#: ``fallback_reason="insufficient_behavioral_evidence"`` bulgu gibi okunuyordu.
_EXCLUDED_KEYS = frozenset({
    "unsupported_claims", "fallback_reason", "failure_reason", "halted_reason",
    "error", "errors", "error_message", "exception", "traceback",
    "reason", "note", "notes", "machine_note", "status_note", "debug",
    "raw", "raw_response", "raw_text", "prompt", "system_prompt",
    "decision_rule", "quote_guard", "verification_trace",
    "model", "model_name", "provider", "source_provider", "request_id",
    "trace_id", "task_id", "agent", "agent_name", "created_at", "timestamp",
    "schema_version", "evidence_verification_status", "confidence_basis",
    "confidence_method", "confidence_source",
})
_EXCLUDED_SUFFIXES = ("_reason", "_error", "_errors", "_note", "_notes", "_trace", "_debug")


def _excluded_key(key: Any) -> bool:
    name = str(key or "").lower()
    return name in _EXCLUDED_KEYS or name.endswith(_EXCLUDED_SUFFIXES)


def _core(result: Any) -> str:
    """Kanıt nesnesinden deterministik metin çekirdeği (uydurma özet yok).

    * ``data_confidence is False`` olan çıktı KARAR DIŞIDIR → boş çekirdek
      (satır ``_non_decision_note`` ile ayrıca etiketlenir).
    * Gerekçe/hata/desteklenmeyen-iddia/metadata alanları hükme katılmaz.
    """
    if not isinstance(result, dict):
        return ""
    if result.get("data_confidence") is False:
        return ""
    parts = [
        str(v).strip()
        for k, v in result.items()
        if not _excluded_key(k)
        and isinstance(v, str)
        and len(str(v).strip()) >= _MIN_CORE_CHARS
    ]
    return (" | ".join(parts))[:_CLAIM_LIMIT]


def _non_decision_note(result: Any) -> str:
    """Karar dışı çıktı için dürüst etiket (gerekçe bulgu olarak sunulmaz)."""
    if not isinstance(result, dict) or result.get("data_confidence") is not False:
        return ""
    reason = str(result.get("fallback_reason") or "sebep bildirilmedi")[:60]
    return f"(karar dışı — veri güveni yok · {reason})"


def _as_utc(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    if isinstance(value, str) and value.strip():
        try:
            return _as_utc(datetime.fromisoformat(value.strip().replace("Z", "+00:00")))
        except ValueError:
            return None
    return None


def _snapshot_recency(snap: Any) -> Optional[datetime]:
    """Snapshot'ın en taze zaman damgası (completed/updated/started/created)."""
    stamps = [
        _as_utc(getattr(snap, attr, None) if not isinstance(snap, dict) else snap.get(attr))
        for attr in ("completed_at", "updated_at", "started_at", "created_at")
    ]
    valid = [stamp for stamp in stamps if stamp is not None]
    return max(valid) if valid else None


def _select_task(room_state: dict[str, Any], active: dict[str, Any]) -> tuple[str, Any]:
    """Hüküm belgesinin konusu olan görevi DETERMİNİSTİK seçer.

    1. Aspasia oturumunun odaklandığı görev (``active_task_id``) varsa o.
    2. Yoksa en taze zaman damgalı snapshot.
    3. Hiç damga yoksa (eski kayıt) ekleme sırasındaki son kayıt.
    Eskiden yalnız dict sırasına (``next(reversed(...))``) bakılıyordu; eski
    bir görevin snapshot'ı yeniden yayınlanınca hüküm YANLIŞ göreve kayıyordu.
    """
    session = room_state.get("aspasia_session")
    focused = getattr(session, "active_task_id", None)
    if isinstance(focused, str) and focused in active:
        return focused, active[focused]
    items = list(active.items())
    best_index = len(items) - 1
    best_key: tuple[int, datetime, int] | None = None
    floor = datetime.min.replace(tzinfo=timezone.utc)
    for index, (_, snap) in enumerate(items):
        stamp = _snapshot_recency(snap)
        key = (1 if stamp is not None else 0, stamp or floor, index)
        if best_key is None or key > best_key:
            best_key = key
            best_index = index
    return items[best_index]


def _blocked_channels(snap: Any) -> List[dict[str, Any]]:
    """Snapshot'taki koşmayan/başarısız kanalları döndürür (deterministik)."""
    rows = getattr(snap, "channel_status", None)
    if not isinstance(rows, list):
        return []
    out: List[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        status = str(row.get("status") or "")
        if status in ("not_run", "failed"):
            out.append(row)
    return out


def build_verdict_digest(room_state: Any) -> str:
    """Oda durumundan son görevin hüküm belgesini derler (deterministik)."""
    if not isinstance(room_state, dict):
        return ""
    active = room_state.get("active_tasks")
    if not isinstance(active, dict) or not active:
        return ""
    task_id, snap = _select_task(room_state, active)
    status = getattr(snap, "status", None)
    status_value = getattr(status, "value", status)

    lines: List[str] = []
    evidence = getattr(snap, "evidence_chain", None) or []
    for entry in evidence:
        if not isinstance(entry, dict):
            continue
        agent = str(entry.get("agent", "?"))[:40]
        etype = str(entry.get("evidence_type", "agent_output"))[:24]
        result = entry.get("result")
        core = _core(result)
        line = f"- [{agent}/{etype}]"
        if core:
            line += ": " + core
        else:
            note = _non_decision_note(result)
            if note:
                line += " " + note
        lines.append(line)
        if len(lines) >= _MAX_LINES:
            break

    header = f"GÖREV {task_id} — DURUM: {status_value}"
    body = "\n".join(lines) if lines else "- (kanıt kaydı yok — hiçbir ajan kanıt üretmedi)"

    # [P0 · DENETİM 2026-10-16] Hüküm belgesi KOŞMAYAN kanalları da listeler.
    # Aksi hâlde "kanıt yok" ile "kanal hiç çalışmadı" ayrımı belgede kaybolur
    # ve hüküm, eksik veriyi varmış gibi okunur.
    blocked = _blocked_channels(snap)
    if blocked:
        body += "\nKOŞMAYAN KANALLAR:"
        for row in blocked:
            body += (
                f"\n- [{row.get('channel', '?')}] {row.get('status', 'not_run')}"
                f" · {row.get('reason') or 'sebep yok'}"
            )

    digest = header + "\n" + body
    return digest[:_TOTAL_BUDGET]
