"""Cross-agent claim ledger: dedupe, independent-source count, conflicts, promotion gate.

[P1] Several agents restate the same fact ("Oyuncu", "İstanbul'da yaşıyor")
in slightly different words. Counting each restatement as extra support is the
classic echo-chamber error: three LLM agents paraphrasing one bio line are ONE
source, not three. This module folds per-agent :class:`Claim` records into a
single ledger entry per ``claim_id`` and decides — fail-closed — whether the
entry may be promoted into decision-grade output.

Rules
-----
* **Dedupe** — ``claim_id`` is deterministic over (subject, predicate, value)
  after Unicode/case/whitespace normalisation (:func:`make_claim_id`).
* **independent_source_count** — distinct source *hosts* (``www.``/``m.``
  stripped) across all contributions. Agents never count as sources; internal
  canonical evidence ids count as one internal source in total.
* **conflict_ids** — explicit ``conflict_ids`` are carried over; additionally,
  for single-valued (functional) predicates, two different values for the same
  subject conflict with each other. A claim one contributor VERIFIED and another
  REFUTED becomes ``CONTRADICTED``.
* **do_not_promote** — True whenever the claim is refuted/contradicted/
  conflicting, unverified/unknown, speculative (inference/hypothesis/strategy),
  or lacks the required number of independent sources. A non-promotable claim
  carries ``confidence == 0.0`` (red line: UNVERIFIED never carries confidence).
"""
from __future__ import annotations

from collections import OrderedDict
from typing import Any, Iterable
from urllib.parse import urlparse

from pydantic import Field

from agent_core.domain.evidence_models import (
    Claim,
    ClaimEpistemicType,
    VerificationState,
    normalize_claim_text as _claim_norm,
)
from agent_core.domain.pillar_models import StrictModel

#: Predicates that hold exactly one value per subject at a time; two different
#: values are a conflict, not two facts. (Occupation is NOT functional: an
#: actor can also be a writer.)
FUNCTIONAL_PREDICATES = frozenset({
    "dogum_tarihi", "doğum_tarihi", "birth_date", "yas", "yaş", "age",
    "gercek_ad", "gerçek_ad", "real_name", "konum", "location", "sehir", "şehir",
    "city", "uyruk", "nationality", "medeni_durum", "marital_status",
})

#: Merge precedence when contributors agree on direction.
_STATE_RANK = {
    "REFUTED": 6, "CONTRADICTED": 5, "VERIFIED": 4, "OBSERVED": 3, "UNVERIFIED": 2, "UNKNOWN": 1,
}
_SPECULATIVE_TYPES = frozenset({"inference", "hypothesis", "strategy"})
_TYPE_RANK = {
    "observation": 6, "declaration": 5, "absence": 4, "inference": 3, "hypothesis": 2, "strategy": 1,
}

#: Verifier (jury) truth statuses → canonical verification state.
_JURY_STATE = {
    "DOĞRULANDI": "VERIFIED", "DOGRULANDI": "VERIFIED", "VERIFIED": "VERIFIED",
    "YALAN": "REFUTED", "REFUTED": "REFUTED",
    "ÇELİŞKİLİ": "CONTRADICTED", "CELISKILI": "CONTRADICTED", "CONTRADICTED": "CONTRADICTED",
}


class ClaimContribution(StrictModel):
    """One agent's statement of a claim."""

    agent: str = Field(min_length=1)
    claim: Claim


class AggregatedClaim(StrictModel):
    """One deduplicated ledger entry."""

    claim_id: str
    subject: str
    predicate: str
    value: str
    epistemic_type: ClaimEpistemicType
    verification_state: VerificationState
    agents: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    source_urls: list[str] = Field(default_factory=list)
    independent_source_count: int = 0
    conflict_ids: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    do_not_promote: bool = True
    do_not_promote_reasons: list[str] = Field(default_factory=list)


class ClaimLedger(StrictModel):
    claims: list[AggregatedClaim] = Field(default_factory=list)

    def get(self, claim_id: str) -> AggregatedClaim | None:
        return next((c for c in self.claims if c.claim_id == claim_id), None)

    def promotable(self) -> list[AggregatedClaim]:
        return [c for c in self.claims if not c.do_not_promote]


def source_host(url: str) -> str:
    """Normalised host used for source independence (``www.``/``m.`` stripped)."""
    try:
        host = (urlparse(str(url)).hostname or "").lower()
    except ValueError:
        return ""
    for prefix in ("www.", "m.", "mobile."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    return host


def independent_source_count(source_urls: Iterable[str], evidence_ids: Iterable[str] = ()) -> int:
    hosts = {h for h in (source_host(u) for u in source_urls) if h}
    internal = 1 if any(str(e).strip() for e in evidence_ids) else 0
    return len(hosts) + internal


def _unique(values: Iterable[str]) -> list[str]:
    return list(OrderedDict.fromkeys(v for v in values if v))


def _merge_state(states: list[str]) -> str:
    if "VERIFIED" in states and "REFUTED" in states:
        return "CONTRADICTED"
    return max(states, key=lambda s: _STATE_RANK.get(s, 0))


def aggregate_claims(
    contributions: Iterable[ClaimContribution],
    *,
    min_independent_sources: int = 1,
) -> ClaimLedger:
    """Fold per-agent claims into a deduplicated, promotion-gated ledger."""
    groups: "OrderedDict[str, list[ClaimContribution]]" = OrderedDict()
    for contribution in contributions:
        groups.setdefault(contribution.claim.claim_id, []).append(contribution)

    # Functional-predicate conflicts: same subject+predicate, different value.
    by_slot: dict[tuple[str, str], set[str]] = {}
    for claim_id, items in groups.items():
        head = items[0].claim
        predicate = _claim_norm(head.predicate).replace(" ", "_")
        if predicate in FUNCTIONAL_PREDICATES:
            by_slot.setdefault((_claim_norm(head.subject), predicate), set()).add(claim_id)

    ledger: list[AggregatedClaim] = []
    for claim_id, items in groups.items():
        head = items[0].claim
        claims = [c.claim for c in items]
        evidence_ids = _unique(e for c in claims for e in c.evidence_ids)
        source_urls = _unique(u for c in claims for u in c.source_urls)
        predicate = _claim_norm(head.predicate).replace(" ", "_")
        slot_rivals = by_slot.get((_claim_norm(head.subject), predicate), set()) - {claim_id}
        conflict_ids = _unique([*(x for c in claims for x in c.conflict_ids), *sorted(slot_rivals)])

        state = _merge_state([c.verification_state for c in claims])
        if conflict_ids and state in {"VERIFIED", "OBSERVED"}:
            state = "CONTRADICTED"
        epistemic_type = max((c.epistemic_type for c in claims), key=lambda t: _TYPE_RANK.get(t, 0))
        sources = independent_source_count(source_urls, evidence_ids)

        reasons: list[str] = []
        if state == "REFUTED":
            reasons.append("refuted")
        if state == "CONTRADICTED":
            reasons.append("contradicted")
        if conflict_ids:
            reasons.append("conflict")
        if state in {"UNVERIFIED", "UNKNOWN"}:
            reasons.append("unverified")
        if epistemic_type in _SPECULATIVE_TYPES:
            reasons.append("speculative_type")
        if sources < max(1, min_independent_sources):
            reasons.append("insufficient_independent_sources")
        do_not_promote = bool(reasons)
        confidence = 0.0 if do_not_promote else max(c.confidence for c in claims)

        ledger.append(AggregatedClaim(
            claim_id=claim_id,
            subject=head.subject,
            predicate=head.predicate,
            value=head.value,
            epistemic_type=epistemic_type,
            verification_state=state,
            agents=_unique(c.agent for c in items),
            evidence_ids=evidence_ids,
            source_urls=source_urls,
            independent_source_count=sources,
            conflict_ids=conflict_ids,
            confidence=confidence,
            do_not_promote=do_not_promote,
            do_not_promote_reasons=reasons,
        ))
    return ClaimLedger(claims=ledger)


def _field(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def claims_from_verifier_report(report: Any, *, subject: str = "target") -> list[ClaimContribution]:
    """Convert ``autonomous_verifier`` verdicts into canonical claim contributions.

    The target's own profile statement is a ``declaration`` (never an
    observation). A sourced verdict without an http(s) URL is downgraded to
    ``UNVERIFIED``. Confidence for a VERIFIED claim is the share of counted
    juror votes that agree; every other state carries 0.0.
    """
    contributions: list[ClaimContribution] = []
    verifications = _field(report, "verifications") or []
    if not isinstance(verifications, (list, tuple)):
        return contributions
    subject = str(subject or "target").strip() or "target"
    for item in verifications:
        value = str(_field(item, "claim_text", "") or "").strip()
        if not value:
            continue
        predicate = str(_field(item, "claim_category", "") or "").strip() or "beyan"
        url = str(_field(item, "evidence_url", "") or "").strip()
        urls = [url] if url.lower().startswith(("http://", "https://")) else []
        state = _JURY_STATE.get(str(_field(item, "truth_status", "") or "").strip().upper(), "UNVERIFIED")
        if state != "UNVERIFIED" and not urls:
            state = "UNVERIFIED"
        confidence = 0.0
        if state == "VERIFIED":
            votes = [str(v).upper() for v in (_field(item, "juror_votes") or {}).values()]
            agreeing = sum(1 for v in votes if v in {"DOĞRULANDI", "DOGRULANDI"})
            confidence = round(agreeing / len(votes), 3) if votes else 0.0
        contributions.append(ClaimContribution(
            agent="autonomous_verifier",
            claim=Claim.build(
                subject=subject,
                predicate=predicate,
                value=value,
                epistemic_type="declaration",
                verification_state=state,
                source_urls=urls,
                confidence=confidence,
            ),
        ))
    return contributions
