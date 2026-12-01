"""Cross-Agent Canonical Claim Aggregator & Conflict Gate (P1/P2).

Eliminates siloed, redundant, and self-reinforcing agent claims by:
1. Normalizing outputs from `autonomous_verifier`, `identity_context`,
   `pillar_evidence_adapter`, `tier2_evidence_adapter`, and `depth_analyst`
   into canonical `Claim` objects (`clm_<20hex>`).
2. Deduplicating repeated claims across agents (`shingle_jaccard >= 0.65`)
   while tracking `independent_source_count` (collapsing syndicated copies).
3. Detecting direct contradictions between `autonomous_verifier` verdicts
   (`YALAN` / `ÇELİŞKİLİ`) and downstream agent inferences, linking both via
   `conflict_ids` and setting `do_not_promote=True` on refuted/unreferenced
   assertions so neither synthesis nor `memory_crystal` treats them as fact.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Any

from agent_core.domain.evidence_models import (
    Claim,
    ClaimEpistemicType,
    ClaimVerificationState,
    EvidenceItem,
)
from agent_core.services.identity_context import (
    registrable_domain,
    shingle_jaccard,
)

__all__ = [
    "stable_claim_id",
    "aggregate_task_claims",
]

_TOKEN_RE = re.compile(r"[a-z0-9çğıöşü]{2,}", re.IGNORECASE)


def _fold(text: str) -> str:
    norm = unicodedata.normalize("NFKD", str(text or "").casefold())
    norm = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return norm.translate(str.maketrans({"ı": "i"}))


def _norm_tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(_fold(text))


def stable_claim_id(subject: str, predicate: str, value: str) -> str:
    canon = chr(0).join((
        _fold(subject).strip(),
        _fold(predicate).strip(),
        " ".join(_norm_tokens(value))[:180],
    ))
    return "clm_" + hashlib.sha256(canon.encode("utf-8")).hexdigest()[:20]


def _independent_url_count(urls: list[str]) -> int:
    domains = {registrable_domain(u) for u in urls if isinstance(u, str) and u.startswith("http")}
    domains.discard("")
    return len(domains)


def _contains_subphrase(shorter: list[str], longer: list[str]) -> bool:
    w = len(shorter)
    if w == 0 or w > len(longer):
        return False
    return any(longer[i : i + w] == shorter for i in range(len(longer) - w + 1))


def _claims_overlap(text_a: str, text_b: str) -> bool:
    ta = _norm_tokens(text_a)
    tb = _norm_tokens(text_b)
    if not ta or not tb:
        return False
    if ta == tb:
        return True
    if _contains_subphrase(ta, tb) or _contains_subphrase(tb, ta):
        return True
    return shingle_jaccard(text_a, text_b, k=2) >= 0.65


def aggregate_task_claims(
    input_data: dict[str, Any] | None,
    evidence_chain: list[dict[str, Any]] | None = None,
) -> list[Claim]:
    """Deterministically build deduplicated, conflict-linked `Claim` records."""
    data = input_data if isinstance(input_data, dict) else {}
    chain = evidence_chain if isinstance(evidence_chain, list) else []
    tp = data.get("target_profile") if isinstance(data.get("target_profile"), dict) else {}
    subject = str(tp.get("username") or tp.get("name") or "target").strip() or "target"

    by_id: dict[str, Claim] = {}

    def _upsert(candidate: Claim) -> Claim:
        # Check exact ID or high semantic overlap within same predicate family
        existing_key = candidate.claim_id if candidate.claim_id in by_id else None
        if existing_key is None:
            for cid, existing in by_id.items():
                if existing.predicate == candidate.predicate and shingle_jaccard(existing.value, candidate.value, k=2) >= 0.65:
                    existing_key = cid
                    break
        if existing_key is None:
            by_id[candidate.claim_id] = candidate
            return candidate

        cur = by_id[existing_key]
        merged_ev = list(dict.fromkeys([*cur.evidence_ids, *candidate.evidence_ids]))
        merged_urls = list(dict.fromkeys([*cur.source_urls, *candidate.source_urls]))
        # Verification precedence: refuted > contested > verified > unverified
        state_rank = {
            "refuted": 4,
            "contested": 3,
            "verified": 2,
            "unverified": 1,
            "not_applicable": 0,
        }
        chosen_state: ClaimVerificationState = (
            candidate.verification_state
            if state_rank[candidate.verification_state] >= state_rank[cur.verification_state]
            else cur.verification_state
        )
        indep = max(
            cur.independent_source_count,
            candidate.independent_source_count,
            _independent_url_count(merged_urls),
        )
        updated = cur.model_copy(
            update={
                "verification_state": chosen_state,
                "evidence_ids": merged_ev,
                "source_urls": merged_urls,
                "independent_source_count": indep,
                "do_not_promote": cur.do_not_promote or candidate.do_not_promote or chosen_state in ("refuted", "contested"),
                "confidence": (
                    0.0
                    if chosen_state == "refuted"
                    else candidate.confidence if candidate.confidence is not None else cur.confidence
                ),
            }
        )
        by_id[existing_key] = updated
        return updated

    # 1) AutonomousVerifier bio/category claims (authoritative verification anchor)
    ver_raw = data.get("verifications")
    ver_list = ver_raw.get("verifications") if isinstance(ver_raw, dict) else None
    if isinstance(ver_list, list):
        for item in ver_list:
            if not isinstance(item, dict):
                continue
            ctext = str(item.get("claim_text") or "").strip()
            if not ctext:
                continue
            raw_cid = str(item.get("claim_id") or "")
            cid = raw_cid if re.fullmatch(r"clm_[0-9a-f]{20}", raw_cid) else stable_claim_id(subject, "declared_claim", ctext)
            tstatus = str(item.get("truth_status") or "BİLİNMİYOR")
            if tstatus == "DOĞRULANDI":
                vstate: ClaimVerificationState = "verified"
                dnp = False
                conf: float | None = 0.85
            elif tstatus == "YALAN":
                vstate = "refuted"
                dnp = True
                conf = 0.0
            elif tstatus == "ÇELİŞKİLİ":
                vstate = "contested"
                dnp = True
                conf = 0.25
            else:
                vstate = "unverified"
                dnp = True
                conf = 0.0
            ev_url = str(item.get("evidence_url") or "").strip()
            urls = [ev_url] if ev_url.startswith("http") else []
            _upsert(
                Claim(
                    claim_id=cid,
                    subject=subject,
                    predicate="declared_claim",
                    value=ctext[:280],
                    epistemic_type="verification",
                    verification_state=vstate,
                    source_agent="autonomous_verifier",
                    evidence_ids=[],
                    source_urls=urls,
                    independent_source_count=_independent_url_count(urls),
                    confidence=conf,
                    do_not_promote=dnp,
                    scope={"truth_status": tstatus},
                )
            )

    # 2) Open-web IdentityContext clusters (already syndicated-deduped & homonym-filtered)
    id_ctx = data.get("identity_context")
    if isinstance(id_ctx, dict):
        clusters = id_ctx.get("clusters")
        if isinstance(clusters, list):
            for cl in clusters[:6]:
                if not isinstance(cl, dict):
                    continue
                snippet = str(cl.get("snippet") or cl.get("title") or "").strip()
                if not snippet:
                    continue
                urls = [u for u in (cl.get("cluster_urls") or []) if isinstance(u, str) and u.startswith("http")]
                # One syndicated cluster == 1 independent narrative source, even across 5 copycat domains!
                _upsert(
                    Claim(
                        claim_id=stable_claim_id(subject, "public_identity_context", snippet),
                        subject=subject,
                        predicate="public_identity_context",
                        value=snippet[:280],
                        epistemic_type="observation",
                        verification_state="verified" if cl.get("entity_match_grade") == "anchored_high" else "unverified",
                        source_agent="identity_context",
                        evidence_ids=[],
                        source_urls=urls[:4],
                        independent_source_count=1,
                        confidence=0.75 if cl.get("entity_match_grade") == "anchored_high" else 0.5,
                        do_not_promote=cl.get("entity_match_grade") not in ("anchored_high", "anchored_medium"),
                        scope={
                            "entity_match_grade": cl.get("entity_match_grade"),
                            "syndicated_duplicate_count": cl.get("syndicated_duplicate_count", 0),
                        },
                    )
                )

    # 3) Canonical evidence items from evidence_chain (pillar_evidence_adapter + tier2_evidence_adapter)
    for row in chain:
        if not isinstance(row, dict) or row.get("evidence_type") != "canonical_evidence":
            continue
        res = row.get("result")
        raw_items = res.get("items") if isinstance(res, dict) else None
        if not isinstance(raw_items, list):
            continue
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            ev_id = str(item.get("evidence_id") or "").strip()
            content = str(item.get("content") or "").strip()
            if not ev_id or not content:
                continue
            raw_ep = str(item.get("epistemic_type") or "inference")
            scope = item.get("scope") if isinstance(item.get("scope"), dict) else {}
            refs = [str(r) for r in (item.get("provenance_refs") or []) if isinstance(r, str) and r.strip()]
            try:
                ev_model = EvidenceItem.model_validate(item)
                grounded_obs = ev_model.is_grounded_observation
            except Exception:
                grounded_obs = bool(
                    raw_ep == "observation"
                    and refs
                    and scope.get("unreferenced_agent_assertion") is not True
                    and scope.get("item_provenance") != "not_provided_by_agent_output"
                    and scope.get("not_factual_evidence") is not True
                )
            unreferenced = not grounded_obs if raw_ep == "observation" else (
                not refs
                or scope.get("unreferenced_agent_assertion") is True
                or scope.get("item_provenance") == "not_provided_by_agent_output"
            )
            if raw_ep == "strategy":
                ep_type: ClaimEpistemicType = "strategy"
                dnp = True
            elif raw_ep == "observation" and not grounded_obs:
                # Epistemic gate: unreferenced Tier-2 observation is downgraded to hypothesis!
                ep_type = "hypothesis"
                dnp = True
            elif raw_ep in ("observation", "absence", "inference"):
                ep_type = raw_ep  # type: ignore[assignment]
                dnp = raw_ep != "observation"
            else:
                ep_type = "inference"
                dnp = True

            urls = [r for r in refs if r.startswith("http")]
            _upsert(
                Claim(
                    claim_id=stable_claim_id(subject, f"canonical_{ep_type}", content),
                    subject=subject,
                    predicate=f"canonical_{ep_type}",
                    value=content[:280],
                    epistemic_type=ep_type,
                    verification_state="unverified",
                    source_agent=str(item.get("source_engine") or row.get("agent") or "canonical"),
                    evidence_ids=[ev_id],
                    source_urls=urls,
                    independent_source_count=max(1 if refs and not unreferenced else 0, _independent_url_count(urls)),
                    confidence=item.get("confidence") if isinstance(item.get("confidence"), (int, float)) else None,
                    do_not_promote=dnp,
                    scope=scope or None,
                )
            )

    # 4) Cross-link contradictions: any refuted/contested declared_claim blocks overlapping inferences!
    claims = list(by_id.values())
    veto_claims = [
        c for c in claims
        if c.predicate == "declared_claim" and c.verification_state in ("refuted", "contested")
    ]
    if veto_claims:
        reconciled: dict[str, Claim] = {c.claim_id: c for c in claims}
        for veto in veto_claims:
            for other in claims:
                if other.claim_id == veto.claim_id:
                    continue
                if _claims_overlap(veto.value, other.value):
                    other_cur = reconciled[other.claim_id]
                    veto_cur = reconciled[veto.claim_id]
                    new_other_conflicts = list(dict.fromkeys([*other_cur.conflict_ids, veto.claim_id]))
                    new_veto_conflicts = list(dict.fromkeys([*veto_cur.conflict_ids, other.claim_id]))
                    reconciled[other.claim_id] = other_cur.model_copy(
                        update={
                            "conflict_ids": new_other_conflicts,
                            "verification_state": (
                                "refuted" if veto.verification_state == "refuted" else "contested"
                            ),
                            "do_not_promote": True,
                            "confidence": 0.0 if veto.verification_state == "refuted" else other_cur.confidence,
                        }
                    )
                    reconciled[veto.claim_id] = veto_cur.model_copy(
                        update={"conflict_ids": new_veto_conflicts}
                    )
        claims = list(reconciled.values())

    return claims
