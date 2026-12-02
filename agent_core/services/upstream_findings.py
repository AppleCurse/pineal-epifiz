"""Type-gated upstream findings & verified identity context for agent prompts.

1. `verified_context_block(payload)`: renders structured, audited verdicts from
   `autonomous_verifier` (`DOĞRULANDI` / `YALAN` / `ÇELİŞKİLİ`) and anchored
   open-web `identity_context` clusters so downstream agents know the target's
   verified/refuted profession (e.g. `Oyuncu` -> stage/set context vs refuted
   claim) without mixing verdicts into unverified agent prose.
2. `upstream_findings_block(payload)`: renders deduplicated, explicitly tagged
   unverified inferences from known analysis agents (plus `verified_context_block`
   when structured verification/identity records exist on `payload`). Strategy,
   untyped legacy findings, and unknown agent outputs remain excluded.
3. [P1 · PR #205] `_verification_findings`: claim-level, sanitized verifier
   records (verdict + source URL + claim id, ``do_not_promote`` gate from the
   claim ledger; free-text ``contradiction_detail`` dropped). When present they
   are the ONLY rendering of verifier verdicts — `verified_context_block` then
   skips its raw verdict lines, so a verdict never appears twice in a prompt.
   A settled verdict (VERIFIED/REFUTED/CONTRADICTED) without an http(s) source
   is never shown as settled, on either path.
"""
from __future__ import annotations

from typing import Any

from agent_core.services.identity_context import shingle_jaccard

# These are agent-output classifications, not truth labels. The generated core
# remains an unverified claim; strategy and verifier outputs stay separate.
_UPSTREAM_TYPES_BY_AGENT = {
    "vision_analyzer": "inference",
    "osint_investigator": "inference",
    "depth_analyst": "inference",
    "human_behavior": "inference",
    "mirror_truth": "inference",
    "cognitive_profiler": "inference",
    "passion_mapper": "inference",
    "friction_detector": "inference",
    "authenticity_auditor": "inference",
    "target_psyche_profiler": "inference",
    # The compatibility report contains a recommended_approach field; keep it
    # out of general evidence/inference prompts with other action suggestions.
    "resonance_calc": "strategy",
    "pattern_interrupt": "strategy",
    "resonance_synthesizer": "strategy",
    "shadow_executor": "strategy",
    # Verifier A's verdict semantics are intentionally not folded into general
    # `_upstream_findings`; structured verdicts flow via `verified_context_block`.
    "autonomous_verifier": "verification",
}
_MAX_PROMPT_CHARS = 2000
_MAX_CORE_CHARS = 280
_MAX_VERIFICATION_ITEMS = 12
_MAX_VERIFICATION_PROMPT_CHARS = 1500

#: Jury truth statuses → neutral, prompt-facing verdict labels. Unknown labels
#: fail closed to UNVERIFIED (no confidence is ever implied).
_VERDICT_LABELS = {
    "DOĞRULANDI": "VERIFIED",
    "DOGRULANDI": "VERIFIED",
    "VERIFIED": "VERIFIED",
    "YALAN": "REFUTED",
    "REFUTED": "REFUTED",
    "ÇELİŞKİLİ": "CONTRADICTED",
    "CELISKILI": "CONTRADICTED",
    "CONTRADICTED": "CONTRADICTED",
}
#: Verdicts that make a factual statement must carry a source URL; otherwise
#: they are downgraded to UNVERIFIED rather than shown as settled.
_SOURCED_VERDICTS = frozenset({"VERIFIED", "REFUTED", "CONTRADICTED"})


def classify_upstream_finding(agent: str) -> str:
    """Return an explicit type for known sources; unknown sources fail closed."""
    return _UPSTREAM_TYPES_BY_AGENT.get(agent, "untyped")


def _sanitize_fence_text(raw: Any, *, limit: int = 200) -> str:
    text = str(raw or "").replace("\r", " ").replace("\n", " ").strip()
    text = text.replace("<", "‹").replace(">", "›")
    return text[:limit]


def verified_context_block(payload: Any, *, skip_verifier: bool = False) -> str:
    """Render structured verification verdicts & anchored open-web identity context.

    ``skip_verifier=True`` omits raw verdict lines (used when the sanitized
    ``_verification_findings`` channel already renders them).
    """
    if not isinstance(payload, dict):
        return ""

    lines: list[str] = []
    ver_raw = payload.get("verifications")
    ver_list = ver_raw.get("verifications") if isinstance(ver_raw, dict) else None
    if isinstance(ver_list, list) and not skip_verifier:
        for item in ver_list[:8]:
            if not isinstance(item, dict):
                continue
            status = str(item.get("truth_status") or "").strip()
            ctext = _sanitize_fence_text(item.get("claim_text"), limit=180)
            if not ctext or status not in {"DOĞRULANDI", "YALAN", "ÇELİŞKİLİ"}:
                continue
            cid = _sanitize_fence_text(item.get("claim_id") or "clm_unindexed", limit=28)
            url = _sanitize_fence_text(item.get("evidence_url"), limit=120)
            if not url.startswith(("http://", "https://")):
                # [PR #205] Kaynaksız "kesin" hüküm kesin gösterilmez.
                lines.append(
                    f"- [autonomous_verifier|{cid}|DOĞRULANMADI] {ctext} "
                    "(kaynak yok — kesin hüküm değil)"
                )
                continue
            lines.append(f"- [autonomous_verifier|{cid}|{status}] {ctext} · kaynak={url}")

    id_ctx = payload.get("identity_context")
    if isinstance(id_ctx, dict):
        clusters = id_ctx.get("clusters")
        if isinstance(clusters, list):
            for cl in clusters[:4]:
                if not isinstance(cl, dict):
                    continue
                grade = str(cl.get("entity_match_grade") or "")
                if grade not in ("anchored_high", "anchored_medium"):
                    continue
                snippet = _sanitize_fence_text(cl.get("snippet") or cl.get("title"), limit=200)
                if not snippet:
                    continue
                url = _sanitize_fence_text(cl.get("primary_url"), limit=100)
                lines.append(f"- [identity_context|{grade}] {snippet} ({url})")

    if not lines:
        return ""
    header = (
        "DOĞRULANMIŞ / ÇÜRÜTÜLMÜŞ KİMLİK VE HAKEM BAĞLAMI "
        "(YALAN olarak çürütülen beyanları gerçek meslek/kimlik gibi KULLANMA; "
        "DOĞRULANDI veya anchored_high olan meslek/rol bağlamını — örn. Oyuncu ise "
        "sahne/set/çekim ayrımını — yorumlarında dikkate al):\n"
    )
    return (header + "\n".join(lines))[:1200]


def upstream_findings_block(payload: Any) -> str:
    """Render verified context + sanitized verifier verdicts + deduplicated inference cores."""
    verification_section = verification_findings_block(payload)
    verified_section = verified_context_block(payload, skip_verifier=bool(verification_section))
    inference_section = inference_findings_block(payload)
    parts = [verified_section, verification_section, inference_section]
    return "\n\n".join(part for part in parts if part)


def inference_findings_block(payload: Any) -> str:
    """Render only executor-authored, explicitly unverified, deduplicated inference cores."""
    findings = payload.get("_upstream_findings") if isinstance(payload, dict) else None
    if not isinstance(findings, list) or not findings:
        return ""

    lines: list[str] = []
    accepted_cores: list[str] = []
    total_chars = 0
    for finding in findings:
        if not isinstance(finding, dict):
            continue
        if finding.get("origin") != "task_executor":
            continue
        raw_agent = finding.get("agent")
        if not isinstance(raw_agent, str):
            continue
        if classify_upstream_finding(raw_agent) != "inference":
            continue
        if finding.get("epistemic_type") != "inference":
            continue
        if finding.get("verification_status") != "unverified":
            continue

        agent = raw_agent[:40]
        raw_core = finding.get("core")
        if not isinstance(raw_core, str):
            continue
        core = raw_core.strip()[:_MAX_CORE_CHARS]
        if not core:
            continue
        # Deduplicate near-identical cross-agent echo lines (`jaccard >= 0.65`)
        if any(shingle_jaccard(core, prev, k=2) >= 0.65 for prev in accepted_cores):
            continue
        line = f"- [{agent}] [inference, doğrulanmamış] {core}"
        if total_chars + len(line) > _MAX_PROMPT_CHARS:
            break
        lines.append(line)
        accepted_cores.append(core)
        total_chars += len(line)

    if not lines:
        return ""
    return (
        "DİĞER AJANLARIN BULGULARI (yalnız açıkça türü inference olan, "
        "doğrulanmamış iddialar — kendi kanıtınla çelişirse KENDİ KANITIN "
        "geçerlidir; bunu kopya olarak değil çapraz kontrol referansı olarak "
        "kullan):\n" + "\n".join(lines)
    )


# --------------------------------------------------------------------------- #
# [P1] Verification channel (claim-level, structured, separate from inference)
# --------------------------------------------------------------------------- #

def _field(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def verification_findings_from_report(report: Any) -> list[dict[str, Any]]:
    """Extract bounded, claim-level verdict records from a verifier report.

    Only the verdict skeleton is kept (claim id/text/category, verdict,
    evidence URL, refutation basis). Free-text ``contradiction_detail`` and
    juror prose are deliberately dropped so verifier output cannot smuggle
    unsourced narrative into downstream prompts.
    """
    from agent_core.domain.evidence_models import normalize_claim_text
    from agent_core.services.claim_aggregator import aggregate_claims, claims_from_verifier_report

    verifications = _field(report, "verifications") or []
    if not isinstance(verifications, (list, tuple)):
        return []
    # Promotion gate from the cross-agent claim ledger (P1): refuted,
    # unverified or single-source claims are flagged do_not_promote.
    ledger = aggregate_claims(claims_from_verifier_report(report))
    gate_by_value = {normalize_claim_text(c.value): c for c in ledger.claims}
    records: list[dict[str, Any]] = []
    for item in verifications[:_MAX_VERIFICATION_ITEMS]:
        full_claim = str(_field(item, "claim_text", "") or "").strip()
        claim_text = full_claim[:160]
        if not claim_text:
            continue
        raw_status = str(_field(item, "truth_status", "") or "").strip().upper()
        verdict = _VERDICT_LABELS.get(raw_status, "UNVERIFIED")
        evidence_url = str(_field(item, "evidence_url", "") or "").strip()[:300]
        if verdict in _SOURCED_VERDICTS and not evidence_url.startswith(("http://", "https://")):
            verdict = "UNVERIFIED"
            evidence_url = ""
        records.append({
            "agent": "autonomous_verifier",
            "epistemic_type": "verification",
            "origin": "task_executor",
            "claim_id": str(_field(item, "claim_id", "") or "")[:40],
            "claim_text": claim_text,
            "claim_category": str(_field(item, "claim_category", "") or "")[:40],
            "verdict": verdict,
            "evidence_url": evidence_url,
            "direct_refutation_confirmed": bool(_field(item, "direct_refutation_confirmed", False)),
        })
        gate = gate_by_value.get(normalize_claim_text(full_claim))
        records[-1]["do_not_promote"] = True if gate is None else gate.do_not_promote
        records[-1]["independent_source_count"] = 0 if gate is None else gate.independent_source_count
    return records


def append_verification_findings(input_data: dict, report: Any) -> None:
    """Replace the verification channel with the latest verifier verdicts."""
    if not isinstance(input_data, dict):
        return
    input_data["_verification_findings"] = verification_findings_from_report(report)


def verification_findings_block(payload: Any) -> str:
    """Render verifier verdicts in their own clearly labelled section."""
    findings = payload.get("_verification_findings") if isinstance(payload, dict) else None
    if not isinstance(findings, list) or not findings:
        return ""
    lines: list[str] = []
    total_chars = 0
    for finding in findings[:_MAX_VERIFICATION_ITEMS]:
        if not isinstance(finding, dict):
            continue
        if finding.get("origin") != "task_executor":
            continue
        if finding.get("agent") != "autonomous_verifier":
            continue
        if finding.get("epistemic_type") != "verification":
            continue
        claim = str(finding.get("claim_text") or "").strip()[:160]
        verdict = str(finding.get("verdict") or "")
        if not claim or verdict not in {"VERIFIED", "REFUTED", "CONTRADICTED", "UNVERIFIED"}:
            continue
        url = str(finding.get("evidence_url") or "").strip()
        if verdict in _SOURCED_VERDICTS and not url:
            verdict = "UNVERIFIED"
        category = str(finding.get("claim_category") or "").strip()
        tag = f" ({category})" if category else ""
        source = f" · kaynak: {url}" if url and verdict != "UNVERIFIED" else ""
        line = f'- [{verdict}] "{claim}"{tag}{source}'
        if total_chars + len(line) > _MAX_VERIFICATION_PROMPT_CHARS:
            break
        lines.append(line)
        total_chars += len(line)
    if not lines:
        return ""
    return (
        "BAĞIMSIZ DOĞRULAYICI SONUÇLARI (iddia düzeyinde jüri kararları; "
        "çıkarım DEĞİLDİR. REFUTED/CONTRADICTED iddiayı mesajda veya analizde "
        "gerçekmiş gibi KULLANMA; UNVERIFIED iddia doğrulanmamış beyandır):\n"
        + "\n".join(lines)
    )
