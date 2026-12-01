"""Type-gated upstream findings for agent prompts.

Only explicitly tagged, unverified inferences from known analysis agents may
enter the shared inference block. Strategy, untyped legacy findings, and
unknown agent outputs are excluded; canonical pillar evidence is consumed
through the separate typed timeline service.

[P1] Verifier results are NOT folded into the inference block (their verdict
semantics differ), but they are no longer dropped either: the old
``!= "inference"`` filter silently hid every ``autonomous_verifier``
``"verification"`` output, so downstream agents kept repeating a declared
occupation that the jury had already REFUTED. They now travel on a separate,
structured, claim-level channel (``_verification_findings``) and render in their
own section with the verdict, the source URL and the claim id — never as free
text and never relabelled as inference.
"""
from __future__ import annotations

from typing import Any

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
    # cross-agent findings; REFUTED/CONTRADICTED/UNVERIFIED remain separate.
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


def upstream_findings_block(payload: Any) -> str:
    """Render the shared upstream context for agent prompts.

    Two strictly separated sections: executor-authored, explicitly unverified
    inference cores, and (P1) claim-level verifier verdicts. Either may be
    empty; an empty payload yields ``""``.
    """
    parts = [inference_findings_block(payload), verification_findings_block(payload)]
    return "\n\n".join(part for part in parts if part)


def inference_findings_block(payload: Any) -> str:
    """Render only executor-authored, explicitly unverified inference cores."""
    findings = payload.get("_upstream_findings") if isinstance(payload, dict) else None
    if not isinstance(findings, list) or not findings:
        return ""

    lines: list[str] = []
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
        line = f"- [{agent}] [inference, doğrulanmamış] {core}"
        if total_chars + len(line) > _MAX_PROMPT_CHARS:
            break
        lines.append(line)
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
