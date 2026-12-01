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


def classify_upstream_finding(agent: str) -> str:
    """Return an explicit type for known sources; unknown sources fail closed."""
    return _UPSTREAM_TYPES_BY_AGENT.get(agent, "untyped")


def _sanitize_fence_text(raw: Any, *, limit: int = 200) -> str:
    text = str(raw or "").replace("\r", " ").replace("\n", " ").strip()
    text = text.replace("<", "‹").replace(">", "›")
    return text[:limit]


def verified_context_block(payload: Any) -> str:
    """Render structured verification verdicts & anchored open-web identity context."""
    if not isinstance(payload, dict):
        return ""

    lines: list[str] = []
    ver_raw = payload.get("verifications")
    ver_list = ver_raw.get("verifications") if isinstance(ver_raw, dict) else None
    if isinstance(ver_list, list):
        for item in ver_list[:8]:
            if not isinstance(item, dict):
                continue
            status = str(item.get("truth_status") or "").strip()
            ctext = _sanitize_fence_text(item.get("claim_text"), limit=180)
            if not ctext or status not in {"DOĞRULANDI", "YALAN", "ÇELİŞKİLİ"}:
                continue
            cid = _sanitize_fence_text(item.get("claim_id") or "clm_unindexed", limit=28)
            url = _sanitize_fence_text(item.get("evidence_url"), limit=120)
            src_note = f" · kaynak={url}" if url else ""
            lines.append(f"- [autonomous_verifier|{cid}|{status}] {ctext}{src_note}")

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
    """Render verified context (if structured records exist) + deduplicated inference cores."""
    verified_section = verified_context_block(payload)
    findings = payload.get("_upstream_findings") if isinstance(payload, dict) else None

    lines: list[str] = []
    accepted_cores: list[str] = []
    total_chars = 0
    if isinstance(findings, list):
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

    inference_section = ""
    if lines:
        inference_section = (
            "DİĞER AJANLARIN BULGULARI (yalnız açıkça türü inference olan, "
            "doğrulanmamış iddialar — kendi kanıtınla çelişirse KENDİ KANITIN "
            "geçerlidir; bunu kopya olarak değil çapraz kontrol referansı olarak "
            "kullan):\n" + "\n".join(lines)
        )

    if verified_section and inference_section:
        return f"{verified_section}\n\n{inference_section}"
    return verified_section or inference_section
