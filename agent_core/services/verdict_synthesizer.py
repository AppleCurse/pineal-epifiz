"""Deterministik Kanıt Özeti ve Kalibre Sentez Belgesi (verdict digest) — [FIX #4 + P0/P2]

Aspasia'nın "sorun ne?" / "bu görevde ne buldun?" soruları ham telemetri
satırlarıyla ya da `unsupported_claims` / `fallback_reason` gibi negatif-meta
alanlarının sızmasıyla değil, yalnızca kanıt bağlantılı deterministik özetle
cevaplanır. Bu modül HERHANGİ BİR LLM ÇAĞRISI YAPMAZ:

- `build_evidence_digest(room_state)`: en güncel (kronolojik) görevin kanıt
  zincirini epistemik sınıfıyla ve negatif/meta alanları dışlayarak özetler.
- `build_synthesis_decision(snap)`: yalnızca en az bir `evidence_id` ile
  bağlanmış (`evidence_ids`) ve `do_not_promote` olmayan cümleleri üretir.
- `build_verdict_digest(room_state)`: Aspasia HÜKÜM BELGESİ bloğu için her iki
  katmanı deterministik bütçe (<=2000 karakter) içinde birleştirir.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, List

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
})

#: Tekil metin alanlarında YALNIZ izin verilen semantik anahtarlar okunur
#: (`result.values()` / rastgele anahtar taraması kapalıdır).
_ALLOWLISTED_SCALAR_KEYS = (
    "summary",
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
    if result.get("data_confidence") is False and str(result.get("status") or "") == "UNVERIFIED":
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
        if k in _EXCLUDED_RESULT_KEYS:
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
            grounded = e.get("provenance_grounded") is True or bool(refs)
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


def build_evidence_digest(room_state: Any) -> str:
    """Oda durumundan son görevin ham kanıt özetini derler (yorum/karar üretmez)."""
    if not isinstance(room_state, dict):
        return ""
    active = room_state.get("active_tasks")
    if not isinstance(active, dict) or not active:
        return ""
    task_id, snap = _select_latest_task(active)
    status = snap.get("status") if isinstance(snap, dict) else getattr(snap, "status", None)
    status_value = getattr(status, "value", status)

    lines: List[str] = []
    evidence = (
        snap.get("evidence_timeline_chain")
        if isinstance(snap, dict) and snap.get("evidence_timeline_chain")
        else (
            snap.get("evidence_chain")
            if isinstance(snap, dict)
            else getattr(snap, "evidence_chain", None)
        )
    ) or []

    # Çift sayım kilidi: Çıktısı zaten `canonical_evidence` (`EvidenceItem`)
    # katmanına dönüştürülmüş motorların ham `agent_output` kopyası atlanır.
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

    for entry in evidence:
        if not isinstance(entry, dict):
            continue
        agent = str(entry.get("agent", "?"))[:40]
        etype = str(entry.get("evidence_type", "agent_output"))[:24]
        if etype in ("execution_failure", "skipped"):
            continue
        if etype == "agent_output" and agent in canonicalized_engines:
            continue
        res = entry.get("result")
        if isinstance(res, dict) and res.get("data_confidence") is False and etype == "agent_output":
            continue
        core = _core(res)
        line = f"- [{agent}/{etype}]"
        if core:
            line += ": " + core
        lines.append(line)
        if len(lines) >= _MAX_LINES:
            break

    header = f"GÖREV {task_id} — DURUM: {status_value}"
    body = "\n".join(lines) if lines else "- (kanıt kaydı yok — hiçbir ajan kanıt üretmedi)"

    blocked = _blocked_channels(snap)
    if blocked:
        body += "\nKOŞMAYAN KANALLAR:"
        for row in blocked:
            body += (
                f"\n- [{row.get('channel', '?')}] {row.get('status', 'not_run')}"
                f" · {row.get('reason') or 'sebep yok'}"
            )
    return _truncate_at_line_boundary(header + "\n" + body, _TOTAL_BUDGET)


def build_verdict_digest(room_state: Any) -> str:
    """Kanıt özetini ve `evidence_ids` bağlı sentez karar satırlarını birleştirir."""
    base = build_evidence_digest(room_state)
    if not base:
        return ""
    active = room_state.get("active_tasks") or {}
    _, snap = _select_latest_task(active)
    synthesis = build_synthesis_decision(snap)
    sentences = synthesis.get("sentences") or []
    if sentences:
        synth_lines = ["KANIT-BAĞLI SENTEZ:"]
        for s in sentences[:4]:
            ev_tag = ",".join(s["evidence_ids"][:2])
            synth_lines.append(f"- [{s['epistemic_type']}|{ev_tag}] {s['statement']}")
        combined = base + "\n" + "\n".join(synth_lines)
        return _truncate_at_line_boundary(combined, _TOTAL_BUDGET)
    return _truncate_at_line_boundary(base, _TOTAL_BUDGET)
