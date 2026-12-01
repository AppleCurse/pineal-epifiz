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

[P2 · SENTEZ AYRIMI] İki aşama birbirinden ayrıldı:

1. ``build_evidence_digest()`` — yalnız KANIT: her kayıt kararlı bir
   ``evidence_id`` alır (zincirdeki ``evidence_id`` ya da ``E<n>``), karar
   dışı çıktılar ``decision_eligible=False`` ile işaretlenir.
2. ``build_synthesis_decision()`` — SENTEZ: her cümle ZORUNLU olarak
   ``evidence_ids`` taşır; kimliksiz, bilinmeyen kimlikli ya da karar dışı
   kanıta dayanan cümle REDDEDİLİR (sessizce yutulmaz, gerekçesiyle listelenir).

Çıktı Aspasia persona'sına "HÜKÜM BELGESİ" bloğu olarak verilir; persona
onu doğal dile çevirir, tıbbi/hukuki yoruma dönüştürmesi prompt'ta yasaklıdır.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable, List, Optional, Sequence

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


@dataclass(frozen=True)
class DigestEntry:
    """Tek bir kanıt kaydının deterministik özeti (sentez değil)."""

    evidence_id: str
    agent: str
    evidence_type: str
    core: str
    decision_eligible: bool
    note: str = ""


@dataclass(frozen=True)
class EvidenceDigest:
    """[P2] Kanıt özeti — sentezden ayrı, kimlikli kayıtlar."""

    task_id: str
    status: str
    entries: tuple[DigestEntry, ...] = ()
    blocked_channels: tuple[dict[str, Any], ...] = ()

    def by_id(self) -> dict[str, DigestEntry]:
        return {entry.evidence_id: entry for entry in self.entries}

    @property
    def eligible_ids(self) -> frozenset[str]:
        return frozenset(e.evidence_id for e in self.entries if e.decision_eligible)


@dataclass(frozen=True)
class SynthesisSentence:
    text: str
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class RejectedSentence:
    text: str
    reason: str


@dataclass(frozen=True)
class SynthesisDecision:
    """[P2] Sentez kararı: yalnız kanıt kimliğiyle bağlanmış cümleler kabul edilir."""

    task_id: str
    accepted: tuple[SynthesisSentence, ...] = ()
    rejected: tuple[RejectedSentence, ...] = ()

    @property
    def has_verdict(self) -> bool:
        return bool(self.accepted)

    @property
    def cited_evidence_ids(self) -> frozenset[str]:
        return frozenset(i for s in self.accepted for i in s.evidence_ids)


def _entry_id(entry: dict[str, Any], index: int, seen: set[str]) -> str:
    raw = entry.get("evidence_id")
    candidate = str(raw).strip()[:64] if isinstance(raw, str) and raw.strip() else f"E{index + 1}"
    if candidate in seen:
        candidate = f"{candidate}#{index + 1}"
    seen.add(candidate)
    return candidate


def build_evidence_digest(room_state: Any) -> Optional[EvidenceDigest]:
    """Oda durumundan odaktaki görevin KANIT özetini çıkarır (sentez yok)."""
    if not isinstance(room_state, dict):
        return None
    active = room_state.get("active_tasks")
    if not isinstance(active, dict) or not active:
        return None
    task_id, snap = _select_task(room_state, active)
    status = getattr(snap, "status", None)
    status_value = getattr(status, "value", status)

    entries: List[DigestEntry] = []
    seen: set[str] = set()
    evidence = getattr(snap, "evidence_chain", None) or []
    for index, entry in enumerate(evidence):
        if not isinstance(entry, dict):
            continue
        result = entry.get("result")
        core = _core(result)
        entries.append(
            DigestEntry(
                evidence_id=_entry_id(entry, index, seen),
                agent=str(entry.get("agent", "?"))[:40],
                evidence_type=str(entry.get("evidence_type", "agent_output"))[:24],
                core=core,
                decision_eligible=bool(core),
                note="" if core else _non_decision_note(result),
            )
        )
        if len(entries) >= _MAX_LINES:
            break
    return EvidenceDigest(
        task_id=str(task_id),
        status=str(status_value),
        entries=tuple(entries),
        blocked_channels=tuple(_blocked_channels(snap)),
    )


def _sentence_parts(item: Any) -> tuple[str, Any]:
    if isinstance(item, SynthesisSentence):
        return item.text, item.evidence_ids
    if isinstance(item, dict):
        return str(item.get("text") or ""), item.get("evidence_ids")
    return str(getattr(item, "text", "") or ""), getattr(item, "evidence_ids", None)


def build_synthesis_decision(
    digest: Optional[EvidenceDigest],
    sentences: Optional[Iterable[Any]] = None,
) -> SynthesisDecision:
    """[P2] Sentez cümlelerini kanıt kimliklerine karşı denetler.

    ``sentences`` verilmezse deterministik varsayılan: karar-uygun her kanıt
    kaydı için tek cümle (çekirdek metin + kendi kimliği). Verilirse her cümle
    ``evidence_ids`` taşımak ZORUNDADIR ve kimliklerin TAMAMI özetteki karar-
    uygun kayıtlara çözümlenmelidir; aksi hâlde cümle reddedilir.
    """
    if digest is None:
        return SynthesisDecision(task_id="")
    if sentences is None:
        sentences = [
            SynthesisSentence(text=e.core, evidence_ids=(e.evidence_id,))
            for e in digest.entries
            if e.decision_eligible
        ]
    known = digest.by_id()
    accepted: List[SynthesisSentence] = []
    rejected: List[RejectedSentence] = []
    for item in sentences:
        text, raw_ids = _sentence_parts(item)
        text = text.strip()[:_CLAIM_LIMIT]
        if not text:
            continue
        if isinstance(raw_ids, str) or not isinstance(raw_ids, (list, tuple, set, frozenset)):
            ids: Sequence[str] = ()
        else:
            ids = tuple(dict.fromkeys(str(i).strip() for i in raw_ids if str(i).strip()))
        if not ids:
            rejected.append(RejectedSentence(text, "missing_evidence_ids"))
            continue
        unknown = [i for i in ids if i not in known]
        if unknown:
            rejected.append(RejectedSentence(text, "unknown_evidence_id:" + ",".join(unknown)))
            continue
        ineligible = [i for i in ids if not known[i].decision_eligible]
        if ineligible:
            rejected.append(RejectedSentence(text, "non_decision_evidence:" + ",".join(ineligible)))
            continue
        accepted.append(SynthesisSentence(text=text, evidence_ids=tuple(ids)))
    return SynthesisDecision(task_id=digest.task_id, accepted=tuple(accepted), rejected=tuple(rejected))


def render_verdict(digest: EvidenceDigest, decision: SynthesisDecision) -> str:
    """Kanıt özeti + sentez kararını Aspasia bloğu olarak yazar (2000 karakter tavanı)."""
    lines: List[str] = []
    for entry in digest.entries:
        line = f"- [{entry.agent}/{entry.evidence_type}] #{entry.evidence_id}"
        if entry.core:
            line += ": " + entry.core
        elif entry.note:
            line += " " + entry.note
        lines.append(line)

    header = f"GÖREV {digest.task_id} — DURUM: {digest.status}"
    body = "\n".join(lines) if lines else "- (kanıt kaydı yok — hiçbir ajan kanıt üretmedi)"

    # [P0 · DENETİM 2026-10-16] Hüküm belgesi KOŞMAYAN kanalları da listeler.
    # Aksi hâlde "kanıt yok" ile "kanal hiç çalışmadı" ayrımı belgede kaybolur
    # ve hüküm, eksik veriyi varmış gibi okunur.
    if digest.blocked_channels:
        body += "\nKOŞMAYAN KANALLAR:"
        for row in digest.blocked_channels:
            body += (
                f"\n- [{row.get('channel', '?')}] {row.get('status', 'not_run')}"
                f" · {row.get('reason') or 'sebep yok'}"
            )

    if decision.has_verdict:
        cited = ", ".join(sorted(decision.cited_evidence_ids))
        body += f"\nSENTEZ: {len(decision.accepted)} cümle, kanıt kimlikleri: {cited}"
    else:
        body += "\nSENTEZ: hüküm yok — karar-uygun kanıt kimliği yok."
    if decision.rejected:
        body += f"\nREDDEDİLEN CÜMLE: {len(decision.rejected)} (kanıt kimliği eksik/geçersiz)"

    return (header + "\n" + body)[:_TOTAL_BUDGET]


def build_verdict_digest(room_state: Any) -> str:
    """Oda durumundan son görevin hüküm belgesini derler (deterministik).

    Geriye dönük uyumlu sarmalayıcı: kanıt özeti → sentez kararı → metin.
    """
    digest = build_evidence_digest(room_state)
    if digest is None:
        return ""
    return render_verdict(digest, build_synthesis_decision(digest))
