"""Deterministik Kanıt Özeti ve Kalibre Sentez Belgesi (verdict digest) — [FIX #4 + P0/P2]

Aspasia'nın "sorun ne?" / "bu görevde ne buldun?" soruları ham telemetri
satırlarıyla ya da `unsupported_claims` / `fallback_reason` gibi negatif-meta
alanlarının sızmasıyla değil, yalnızca kanıt bağlantılı deterministik özetle
cevaplanır. Bu modül HERHANGİ BİR LLM ÇAĞRISI YAPMAZ.

Görev seçimi: Aspasia oturumunun odaklandığı görev (``active_task_id``) varsa
o; yoksa en taze zaman damgalı snapshot; hiç damga yoksa ekleme sırasındaki son
kayıt (dict sırasına körü körüne güvenilmez).

İki katman birbirinden ayrıdır:

1. KANIT — ``build_evidence_ledger(room_state)`` her kaydı kararlı bir
   ``evidence_id`` (zincirdeki kimlik ya da ``E<n>``) ile yapılandırılmış
   ``EvidenceDigest`` olarak döndürür; ``data_confidence=False`` çıktılar
   ``decision_eligible=False`` + dürüst "karar dışı" etiketiyle işaretlenir.
   ``build_evidence_digest(room_state)`` aynı defteri metne çevirir.
2. SENTEZ — ``build_synthesis_decision(snap)`` yalnızca ``evidence_ids`` ile
   bağlanmış ve ``do_not_promote`` olmayan cümleleri üretir;
   ``validate_synthesis(digest, sentences)`` dışarıdan gelen her cümlenin
   ZORUNLU ``evidence_ids`` taşımasını ve bunların karar-uygun kayıtlara
   çözümlenmesini denetler — kimliksiz / bilinmeyen / karar dışı kanıta dayanan
   cümle sessizce yutulmaz, gerekçesiyle REDDEDİLİR.

``build_verdict_digest(room_state)`` Aspasia HÜKÜM BELGESİ bloğu için her iki
katmanı deterministik bütçe (<=2000 karakter) içinde birleştirir; persona onu
doğal dile çevirir, tıbbi/hukuki yoruma dönüştürmesi prompt'ta yasaklıdır.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable, List, Optional, Sequence

_CLAIM_LIMIT = 280
_TOTAL_BUDGET = 2000
_MAX_LINES = 12

#: Asla "bulgu/hüküm" metni olarak sızdırılmayacak alanlar.
_EXCLUDED_RESULT_KEYS = frozenset({
    "unsupported_claims",
    "fallback_reason",
    "error",
    "errors",
    "reason",
    "reason_code",
    "status",
    "schema_version",
    "source_status_note",
    "epistemic_note",
    "decision_rule",
    "direct_refutation_basis",
    "rejected_claim_ids",
    "invalid_votes",
    "seat_errors",
    "dropped_juror",
    "recommended_approach",
    "model",
    "model_name",
    "provider",
    "task_id",
    "request_id",
    # [P0 · EPİSTEMİK KAPI] gerekçe/hata/iz/metadata alanları da bulgu değildir
    "failure_reason",
    "halted_reason",
    "error_message",
    "exception",
    "traceback",
    "note",
    "notes",
    "machine_note",
    "status_note",
    "debug",
    "raw",
    "raw_response",
    "raw_text",
    "prompt",
    "system_prompt",
    "quote_guard",
    "verification_trace",
    "source_provider",
    "trace_id",
    "agent",
    "agent_name",
    "created_at",
    "timestamp",
    "evidence_verification_status",
    "confidence_basis",
    "confidence_method",
    "confidence_source",
})
_EXCLUDED_SUFFIXES = ("_reason", "_error", "_errors", "_note", "_notes", "_trace", "_debug")


def _excluded_key(key: Any) -> bool:
    name = str(key or "").lower()
    return name in _EXCLUDED_RESULT_KEYS or name.endswith(_EXCLUDED_SUFFIXES)

#: Tekil metin alanlarında YALNIZ izin verilen semantik anahtarlar okunur
#: (`result.values()` / rastgele anahtar taraması kapalıdır).
_ALLOWLISTED_SCALAR_KEYS = (
    "summary",
    "summary_line",
    "finding",
    "rationale",
    "reality_rationale",
    "essence_one_liner",
    "verdict",
    "core_summary",
    "communication_tone",
    "thinking_style",
)

#: List-of-str / bulgu taşıyan öncelikli alanlar.
_ALLOWLISTED_LIST_KEYS = (
    "observations",
    "core_passions",
    "possible_interpretations",
    "reality_findings",
)


def _truncate_at_line_boundary(text: str, budget: int = _TOTAL_BUDGET) -> str:
    """Bütçeyi aşarsa satır ortasından veya kanıt ID'si içinden kesmez."""
    if len(text) <= budget:
        return text
    kept: List[str] = []
    total = 0
    for idx, line in enumerate(text.splitlines()):
        needed = len(line) + (1 if idx > 0 else 0)
        if total + needed > budget:
            if not kept:
                return line[:budget]
            break
        kept.append(line)
        total += needed
    return "\n".join(kept)


def _core(result: Any) -> str:
    """Kanıt nesnesinden yalnızca izinli semantik alanları çıkarır (serbest dict taraması yok)."""
    if not isinstance(result, dict):
        return ""
    # Veri güveni olmayan çıktı KARAR DIŞIDIR → boş çekirdek
    # (satır ``_non_decision_note`` ile ayrıca dürüstçe etiketlenir).
    if result.get("data_confidence") is False:
        return ""
    if result.get("available") is False:
        return ""

    # canonical_evidence zarfı: her öğeyi kendi `ev_...` kimliğiyle özetle
    items = result.get("items")
    if isinstance(items, list) and items:
        rendered: List[str] = []
        for raw_it in items[:3]:
            if not isinstance(raw_it, dict):
                continue
            ev_id = str(raw_it.get("evidence_id") or "").strip()
            content = str(raw_it.get("content") or "").strip()
            if not content:
                continue
            scope = raw_it.get("scope") or {}
            unref = (
                scope.get("unreferenced_agent_assertion") is True
                or scope.get("item_provenance") == "not_provided_by_agent_output"
            )
            ep_tag = "yorum" if unref else str(raw_it.get("epistemic_type") or "observation")
            prefix = f"[{ev_id}|{ep_tag}] " if ev_id else f"[{ep_tag}] "
            rendered.append(prefix + content[:110])
        if rendered:
            return (" | ".join(rendered))[:_CLAIM_LIMIT]

    parts: List[str] = []
    for k in _ALLOWLISTED_SCALAR_KEYS:
        if _excluded_key(k):
            continue
        v = result.get(k)
        if isinstance(v, str):
            cleaned = v.strip()
            if len(cleaned) >= 12:
                parts.append(cleaned)
    for k in _ALLOWLISTED_LIST_KEYS:
        v = result.get(k)
        if isinstance(v, list):
            for item in v[:2]:
                if isinstance(item, str) and len(item.strip()) >= 8:
                    parts.append(item.strip())
                elif isinstance(item, dict):
                    obs = str(item.get("observation") or "").strip()
                    if len(obs) >= 12:
                        parts.append(obs)
    return (" | ".join(parts))[:_CLAIM_LIMIT]


def _non_decision_note(result: Any) -> str:
    """Karar dışı çıktı için dürüst etiket (gerekçe bulgu olarak sunulmaz)."""
    if not isinstance(result, dict) or result.get("data_confidence") is not False:
        return ""
    reason = str(result.get("fallback_reason") or "sebep bildirilmedi")[:60]
    return f"(karar dışı — veri güveni yok · {reason})"


def _parse_task_timestamp(snap: Any) -> float | None:
    """Snapshot'tan karşılaştırılabilir epoch saniyesi çıkarır (yoksa None)."""
    for attr in ("updated_at", "last_updated", "completed_at", "started_at", "created_at"):
        raw = snap.get(attr) if isinstance(snap, dict) else getattr(snap, attr, None)
        if raw is None:
            continue
        if isinstance(raw, (int, float)):
            return float(raw)
        if isinstance(raw, datetime):
            dt = raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
            return dt.timestamp()
        if isinstance(raw, str) and raw.strip():
            text = raw.strip().replace("Z", "+00:00")
            try:
                dt = datetime.fromisoformat(text)
                dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
                return dt.timestamp()
            except ValueError:
                continue
    return None


def _select_latest_task(active: dict[str, Any]) -> tuple[str, Any]:
    """Kronolojik zaman damgası varsa en yeniyi, eşitlikte son ekleneni seçer."""
    items = list(active.items())
    best_idx = len(items) - 1
    best_ts: float | None = None
    for idx, (_, snap) in enumerate(items):
        ts = _parse_task_timestamp(snap)
        if ts is not None and (best_ts is None or ts >= best_ts):
            best_ts = ts
            best_idx = idx
    return items[best_idx]


def _select_task(room_state: dict[str, Any], active: dict[str, Any]) -> tuple[str, Any]:
    """Hüküm belgesinin konusu olan görevi DETERMİNİSTİK seçer.

    1. Aspasia oturumunun odaklandığı görev (``active_task_id``) varsa o.
    2. Yoksa en taze zaman damgalı snapshot (``_select_latest_task``).
    Eskiden yalnız dict sırasına bakılıyordu; eski bir görevin snapshot'ı
    yeniden yayınlanınca hüküm YANLIŞ göreve kayıyordu.
    """
    session = room_state.get("aspasia_session")
    focused = (
        session.get("active_task_id") if isinstance(session, dict)
        else getattr(session, "active_task_id", None)
    )
    if isinstance(focused, str) and focused in active:
        return focused, active[focused]
    return _select_latest_task(active)


def _snap_get(snap: Any, attr: str) -> Any:
    return snap.get(attr) if isinstance(snap, dict) else getattr(snap, attr, None)


def _blocked_channels(snap: Any) -> List[dict[str, Any]]:
    """Snapshot'taki koşmayan/başarısız kanalları döndürür (deterministik)."""
    rows = snap.get("channel_status") if isinstance(snap, dict) else getattr(snap, "channel_status", None)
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


def build_synthesis_decision(snap: Any) -> dict[str, Any]:
    """Yalnızca `evidence_ids` ile kanıta bağlı sentez karar cümleleri üretir.

    Kural:
    - `evidence_ids` boş olan hiçbir cümle karar listesine giremez.
    - `do_not_promote=True` veya `verification_state=='refuted'` olan iddialar
      doğrulanmış bulgu olarak yükseltilemez.
    """
    timeline = (
        snap.get("evidence_timeline")
        if isinstance(snap, dict)
        else getattr(snap, "evidence_timeline", None)
    )
    entries = []
    if isinstance(timeline, dict):
        entries = timeline.get("entries") or []
    elif hasattr(timeline, "entries"):
        entries = list(getattr(timeline, "entries") or [])
    elif isinstance(timeline, (list, tuple)):
        entries = list(timeline)

    aggregated_claims = (
        snap.get("aggregated_claims")
        if isinstance(snap, dict)
        else getattr(snap, "aggregated_claims", None)
    ) or []

    sentences: List[dict[str, Any]] = []
    # 1) Varsa tekilleştirilmiş ve çürütülmemiş kanonik iddialar
    for raw_claim in aggregated_claims:
        c = raw_claim if isinstance(raw_claim, dict) else getattr(raw_claim, "model_dump", lambda: {})()
        if not isinstance(c, dict):
            continue
        if c.get("do_not_promote") is True or c.get("verification_state") == "refuted":
            continue
        ev_ids = [str(eid) for eid in (c.get("evidence_ids") or []) if str(eid).strip()]
        if not ev_ids:
            continue
        val = str(c.get("value") or "").strip()
        pred = str(c.get("predicate") or "finding").strip()
        if not val:
            continue
        sentences.append({
            "statement": f"{pred}: {val}"[:240],
            "epistemic_type": str(c.get("epistemic_type") or "inference"),
            "verification_state": str(c.get("verification_state") or "unverified"),
            "evidence_ids": ev_ids,
            "confidence": c.get("confidence"),
        })
        if len(sentences) >= 6:
            break

    # 2) Kanonik zaman çizelgesinden doğrudan kaynak bağlantılı kayıtlar
    if len(sentences) < 6:
        for raw_entry in entries:
            e = raw_entry if isinstance(raw_entry, dict) else getattr(raw_entry, "model_dump", lambda: {})()
            if not isinstance(e, dict):
                continue
            ev_id = str(e.get("evidence_id") or "").strip()
            refs = e.get("provenance_refs") or []
            # Zaman çizelgesi açıkça `provenance_grounded=False` dediyse (ör. sarkan
            # `ev_` referansı) ham `provenance_refs` varlığı kararı geri ÇEVİREMEZ.
            if "provenance_grounded" in e:
                grounded = e.get("provenance_grounded") is True
            else:
                grounded = bool(refs)
            scope = e.get("scope") or {}
            if scope.get("unreferenced_agent_assertion") is True or scope.get("item_provenance") == "not_provided_by_agent_output":
                grounded = False
            if not ev_id or not grounded:
                continue
            content = str(e.get("content") or "").strip()
            if not content:
                continue
            sentences.append({
                "statement": content[:240],
                "epistemic_type": str(e.get("epistemic_type") or "observation"),
                "verification_state": "unverified",
                "evidence_ids": [ev_id],
                "confidence": e.get("confidence"),
            })
            if len(sentences) >= 6:
                break

    return {
        "decision_ready": any(s["epistemic_type"] == "observation" for s in sentences),
        "sentences": sentences,
    }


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
    """[P2] Kanıt defteri — sentezden ayrı, kimlikli kayıtlar."""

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
    """[P2] Sentez denetimi: yalnız kanıt kimliğiyle bağlanmış cümleler kabul edilir."""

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


def _evidence_chain(snap: Any) -> list[Any]:
    chain = _snap_get(snap, "evidence_timeline_chain") or _snap_get(snap, "evidence_chain")
    return list(chain) if isinstance(chain, (list, tuple)) else []


def build_evidence_ledger(room_state: Any) -> Optional[EvidenceDigest]:
    """Odaktaki görevin KANIT defterini çıkarır (sentez/yorum yok).

    * ``execution_failure`` / ``skipped`` kayıtları kanıt değildir → atlanır.
    * Çift sayım kilidi: çıktısı zaten ``canonical_evidence`` (``EvidenceItem``)
      katmanına dönüştürülmüş motorların ham ``agent_output`` kopyası atlanır.
    * ``data_confidence=False`` çıktı defterde KALIR ama karar dışıdır
      (``decision_eligible=False`` + dürüst gerekçe etiketi).
    """
    if not isinstance(room_state, dict):
        return None
    active = room_state.get("active_tasks")
    if not isinstance(active, dict) or not active:
        return None
    task_id, snap = _select_task(room_state, active)
    status = _snap_get(snap, "status")
    status_value = getattr(status, "value", status)
    evidence = _evidence_chain(snap)

    canonicalized_engines: set[str] = set()
    for entry in evidence:
        if not isinstance(entry, dict) or entry.get("evidence_type") != "canonical_evidence":
            continue
        res = entry.get("result")
        items = res.get("items") if isinstance(res, dict) else None
        if isinstance(items, list):
            for raw_it in items:
                if isinstance(raw_it, dict) and raw_it.get("source_engine"):
                    canonicalized_engines.add(str(raw_it["source_engine"]))

    entries: List[DigestEntry] = []
    seen: set[str] = set()
    for index, entry in enumerate(evidence):
        if not isinstance(entry, dict):
            continue
        agent = str(entry.get("agent", "?"))[:40]
        etype = str(entry.get("evidence_type", "agent_output"))[:24]
        if etype in ("execution_failure", "skipped"):
            continue
        if etype == "agent_output" and agent in canonicalized_engines:
            continue
        result = entry.get("result")
        core = _core(result)
        entries.append(
            DigestEntry(
                evidence_id=_entry_id(entry, index, seen),
                agent=agent,
                evidence_type=etype,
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


def _render_ledger(digest: EvidenceDigest) -> str:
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
    # [P0 · DENETİM 2026-10-16] KOŞMAYAN kanallar da listelenir; aksi hâlde
    # "kanıt yok" ile "kanal hiç çalışmadı" ayrımı belgede kaybolur.
    if digest.blocked_channels:
        body += "\nKOŞMAYAN KANALLAR:"
        for row in digest.blocked_channels:
            body += (
                f"\n- [{row.get('channel', '?')}] {row.get('status', 'not_run')}"
                f" · {row.get('reason') or 'sebep yok'}"
            )
    return header + "\n" + body


def build_evidence_digest(room_state: Any) -> str:
    """Oda durumundan son görevin ham kanıt özetini derler (yorum/karar üretmez)."""
    digest = build_evidence_ledger(room_state)
    if digest is None:
        return ""
    return _truncate_at_line_boundary(_render_ledger(digest), _TOTAL_BUDGET)


def _sentence_parts(item: Any) -> tuple[str, Any]:
    if isinstance(item, SynthesisSentence):
        return item.text, item.evidence_ids
    if isinstance(item, dict):
        return str(item.get("text") or item.get("statement") or ""), item.get("evidence_ids")
    return str(getattr(item, "text", "") or ""), getattr(item, "evidence_ids", None)


def validate_synthesis(
    digest: Optional[EvidenceDigest],
    sentences: Optional[Iterable[Any]] = None,
) -> SynthesisDecision:
    """[P2] Sentez cümlelerini kanıt defterindeki kimliklere karşı denetler.

    ``sentences`` verilmezse deterministik varsayılan: karar-uygun her kanıt
    kaydı için tek cümle (çekirdek metin + kendi kimliği). Verilirse her cümle
    ``evidence_ids`` taşımak ZORUNDADIR ve kimliklerin TAMAMI defterdeki karar-
    uygun kayıtlara çözümlenmelidir; aksi hâlde cümle gerekçesiyle reddedilir:
    ``missing_evidence_ids`` / ``unknown_evidence_id:…`` / ``non_decision_evidence:…``.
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
    """Kanıt defteri + sentez denetimini Aspasia bloğu olarak yazar (2000 karakter tavanı)."""
    return _compose(_render_ledger(digest), [], decision)


def _compose(base: str, synth_lines: List[str], decision: SynthesisDecision) -> str:
    footer: List[str] = list(synth_lines)
    if decision.has_verdict:
        cited = ", ".join(sorted(decision.cited_evidence_ids))
        footer.append(f"SENTEZ: {len(decision.accepted)} cümle, kanıt kimlikleri: {cited}")
    else:
        footer.append("SENTEZ: hüküm yok — karar-uygun kanıt kimliği yok.")
    if decision.rejected:
        footer.append(f"REDDEDİLEN CÜMLE: {len(decision.rejected)} (kanıt kimliği eksik/geçersiz)")
    footer_text = "\n".join(footer)
    # Sentez satırları bütçe yüzünden kesilmesin: önce kanıt gövdesi kırpılır.
    room = max(_TOTAL_BUDGET - len(footer_text) - 1, 0)
    trimmed = _truncate_at_line_boundary(base, room) if room else ""
    combined = (trimmed + "\n" + footer_text) if trimmed else footer_text
    return _truncate_at_line_boundary(combined, _TOTAL_BUDGET)


def build_verdict_digest(room_state: Any) -> str:
    """Kanıt defterini, `evidence_ids` bağlı sentez satırlarını ve sentez denetimini birleştirir."""
    digest = build_evidence_ledger(room_state)
    if digest is None:
        return ""
    active = room_state.get("active_tasks") or {}
    _, snap = _select_task(room_state, active)
    synth_lines: List[str] = []
    sentences = build_synthesis_decision(snap).get("sentences") or []
    if sentences:
        synth_lines.append("KANIT-BAĞLI SENTEZ:")
        for s in sentences[:4]:
            ev_tag = ",".join(s["evidence_ids"][:2])
            synth_lines.append(f"- [{s['epistemic_type']}|{ev_tag}] {s['statement']}")
    return _compose(_render_ledger(digest), synth_lines, validate_synthesis(digest))
