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
4. [PR #205] Kaynaksız hakem hükmü (``evidence_url`` yok) kesin hüküm DEĞİLDİR:
   ``unverified`` + güven 0.0 olur; ancak kaynaksız YALAN/ÇELİŞKİLİ yine de
   örtüşen iddiaları ``do_not_promote`` ile bloke eder (fail-closed), onları
   "çürütülmüş" diye işaretlemeden.
5. [PR #205] Ajan-katkı defteri (:func:`aggregate_claims`): aynı iddiayı
   yeniden söyleyen ajanlar kaynak sayılmaz; bağımsız kaynak = ayrı host;
   tek-değerli (fonksiyonel) yüklemlerde farklı değerler çatışmadır; terfi
   kapısı fail-closed'dır ve terfi edemeyen iddia güven taşımaz.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import OrderedDict
from typing import Any, Iterable
from urllib.parse import urlparse

from pydantic import Field

from agent_core.domain.evidence_models import (
    Claim,
    ClaimEpistemicType,
    ClaimVerificationState,
    EvidenceItem,
    normalize_claim_text,
)
from agent_core.domain.pillar_models import StrictModel
from agent_core.services.identity_context import (
    registrable_domain,
    shingle_jaccard,
)

__all__ = [
    "stable_claim_id",
    "aggregate_task_claims",
    "FUNCTIONAL_PREDICATES",
    "ClaimContribution",
    "AggregatedClaim",
    "ClaimLedger",
    "source_host",
    "independent_source_count",
    "aggregate_claims",
    "claims_from_verifier_report",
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
            "refuted": 5,
            "contested": 4,
            "verified": 3,
            "observed": 2,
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
            urls = [ev_url] if ev_url.lower().startswith(("http://", "https://")) else []
            unsourced_verdict = vstate != "unverified" and not urls
            if unsourced_verdict:
                # [PR #205] Kaynaksız hüküm kesin değildir → güven taşımaz.
                vstate = "unverified"
                dnp = True
                conf = 0.0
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
                    scope={"truth_status": tstatus, **({"unsourced_verdict": True} if unsourced_verdict else {})},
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
                urls = [
                    u for u in (cl.get("cluster_urls") or [])
                    if isinstance(u, str) and u.lower().startswith(("http://", "https://"))
                ]
                anchored_high = cl.get("entity_match_grade") == "anchored_high" and bool(urls)
                # One syndicated cluster == 1 independent narrative source, even across 5 copycat domains!
                _upsert(
                    Claim(
                        claim_id=stable_claim_id(subject, "public_identity_context", snippet),
                        subject=subject,
                        predicate="public_identity_context",
                        value=snippet[:280],
                        epistemic_type="observation" if urls else "inference",
                        verification_state="verified" if anchored_high else "unverified",
                        source_agent="identity_context",
                        evidence_ids=[],
                        source_urls=urls[:4],
                        # [PR #205] Hedefin kendi bio'sunu kopyalayan ayna sayfa bağımsız kaynak değildir.
                        independent_source_count=0 if cl.get("bio_copy") else 1,
                        # Kırmızı çizgi: unverified güven taşımaz.
                        confidence=0.75 if anchored_high else 0.0,
                        do_not_promote=bool(cl.get("bio_copy"))
                        or cl.get("entity_match_grade") not in ("anchored_high", "anchored_medium"),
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

            urls = [r for r in refs if r.lower().startswith(("http://", "https://"))]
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
                    # Kırmızı çizgi: doğrulanmamış iddia güven taşımaz; kalibre
                    # kanıt güveni EvidenceItem/çizelgede korunur.
                    confidence=None,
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
    # [PR #205] Kaynaksız YALAN/ÇELİŞKİLİ: kesin hüküm değil ama fail-closed blok.
    soft_vetoes = [
        c for c in claims
        if c.predicate == "declared_claim"
        and c.verification_state == "unverified"
        and (c.scope or {}).get("unsourced_verdict")
        and (c.scope or {}).get("truth_status") in ("YALAN", "ÇELİŞKİLİ")
    ]
    if soft_vetoes:
        soft: dict[str, Claim] = {c.claim_id: c for c in claims}
        for veto in soft_vetoes:
            for other in claims:
                if other.claim_id == veto.claim_id or not _claims_overlap(veto.value, other.value):
                    continue
                cur = soft[other.claim_id]
                soft[other.claim_id] = cur.model_copy(update={
                    "conflict_ids": list(dict.fromkeys([*cur.conflict_ids, veto.claim_id])),
                    "do_not_promote": True,
                })
                vcur = soft[veto.claim_id]
                soft[veto.claim_id] = vcur.model_copy(update={
                    "conflict_ids": list(dict.fromkeys([*vcur.conflict_ids, other.claim_id])),
                })
        claims = list(soft.values())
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
                    if other_cur.evidence_ids or other_cur.source_urls:
                        other_update: dict[str, Any] = {
                            "verification_state": (
                                "refuted" if veto.verification_state == "refuted" else "contested"
                            ),
                            "confidence": 0.0 if veto.verification_state == "refuted" else other_cur.confidence,
                        }
                    else:
                        # Kaynaksız iddiaya kesin durum basılamaz; yine de bloke edilir.
                        other_update = {"confidence": 0.0 if other_cur.confidence is not None else None}
                    reconciled[other.claim_id] = other_cur.model_copy(
                        update={
                            "conflict_ids": new_other_conflicts,
                            "do_not_promote": True,
                            **other_update,
                        }
                    )
                    reconciled[veto.claim_id] = veto_cur.model_copy(
                        update={"conflict_ids": new_veto_conflicts}
                    )
        claims = list(reconciled.values())

    return claims


# --------------------------------------------------------------------------- #
# [P1 · PR #205] Ajan-katkı defteri: dedupe, bağımsız kaynak, çatışma, terfi
# --------------------------------------------------------------------------- #

#: Özne başına tek değer taşıyan yüklemler; iki farklı değer iki gerçek değil,
#: çatışmadır. (Meslek fonksiyonel DEĞİLDİR: oyuncu aynı zamanda yazar olabilir.)
FUNCTIONAL_PREDICATES = frozenset({
    "dogum_tarihi", "doğum_tarihi", "birth_date", "yas", "yaş", "age",
    "gercek_ad", "gerçek_ad", "real_name", "konum", "location", "sehir", "şehir",
    "city", "uyruk", "nationality", "medeni_durum", "marital_status",
})

_LEDGER_STATE_RANK = {
    "refuted": 6, "contested": 5, "verified": 4, "observed": 3, "unverified": 2, "not_applicable": 1,
}
_SPECULATIVE_TYPES = frozenset({"inference", "hypothesis", "strategy"})
_TYPE_RANK = {
    "observation": 7, "verification": 6, "declaration": 5, "absence": 4,
    "inference": 3, "hypothesis": 2, "strategy": 1,
}

#: Hakem (jüri) hükümleri → kanonik doğrulama durumu.
_JURY_STATE: dict[str, ClaimVerificationState] = {
    "DOĞRULANDI": "verified", "DOGRULANDI": "verified", "VERIFIED": "verified",
    "YALAN": "refuted", "REFUTED": "refuted",
    "ÇELİŞKİLİ": "contested", "CELISKILI": "contested", "CONTRADICTED": "contested",
}


class ClaimContribution(StrictModel):
    """Bir ajanın bir iddiayı dile getirişi."""

    agent: str = Field(min_length=1)
    claim: Claim


class AggregatedClaim(StrictModel):
    """Tekilleştirilmiş tek defter kaydı."""

    claim_id: str
    subject: str
    predicate: str
    value: str
    epistemic_type: ClaimEpistemicType
    verification_state: ClaimVerificationState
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
    """Kaynak bağımsızlığı için normalize host (``www.``/``m.`` atılır)."""
    try:
        host = (urlparse(str(url)).hostname or "").lower()
    except ValueError:
        return ""
    for prefix in ("www.", "m.", "mobile."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    return host


def independent_source_count(source_urls: Iterable[str], evidence_ids: Iterable[str] = ()) -> int:
    """Ayrı host sayısı + (varsa) iç kanıtlar toplamda TEK iç kaynak."""
    hosts = {h for h in (source_host(u) for u in source_urls) if h}
    internal = 1 if any(str(e).strip() for e in evidence_ids) else 0
    return len(hosts) + internal


def _unique(values: Iterable[str]) -> list[str]:
    return list(OrderedDict.fromkeys(v for v in values if v))


def _merge_state(states: list[str]) -> str:
    if "verified" in states and "refuted" in states:
        return "contested"
    return max(states, key=lambda s: _LEDGER_STATE_RANK.get(s, 0))


def _slot(text: str) -> str:
    return normalize_claim_text(text).replace(" ", "_")


def aggregate_claims(
    contributions: Iterable[ClaimContribution],
    *,
    min_independent_sources: int = 1,
) -> ClaimLedger:
    """Ajan başına iddiaları tekilleştirilmiş, terfi-kapılı bir deftere katlar."""
    groups: "OrderedDict[str, list[ClaimContribution]]" = OrderedDict()
    for contribution in contributions:
        groups.setdefault(contribution.claim.claim_id, []).append(contribution)

    # Fonksiyonel yüklem çatışmaları: aynı özne+yüklem, farklı değer.
    by_slot: dict[tuple[str, str], set[str]] = {}
    for claim_id, items in groups.items():
        head = items[0].claim
        predicate = _slot(head.predicate)
        if predicate in FUNCTIONAL_PREDICATES:
            by_slot.setdefault((normalize_claim_text(head.subject), predicate), set()).add(claim_id)

    ledger: list[AggregatedClaim] = []
    for claim_id, items in groups.items():
        head = items[0].claim
        claims = [c.claim for c in items]
        evidence_ids = _unique(e for c in claims for e in c.evidence_ids)
        source_urls = _unique(u for c in claims for u in c.source_urls)
        slot_rivals = by_slot.get((normalize_claim_text(head.subject), _slot(head.predicate)), set()) - {claim_id}
        conflict_ids = _unique([*(x for c in claims for x in c.conflict_ids), *sorted(slot_rivals)])

        state = _merge_state([c.verification_state for c in claims])
        if conflict_ids and state in {"verified", "observed"}:
            state = "contested"
        epistemic_type = max((c.epistemic_type for c in claims), key=lambda t: _TYPE_RANK.get(t, 0))
        sources = independent_source_count(source_urls, evidence_ids)

        reasons: list[str] = []
        if state == "refuted":
            reasons.append("refuted")
        if state == "contested":
            reasons.append("contradicted")
        if conflict_ids:
            reasons.append("conflict")
        if state in {"unverified", "not_applicable"}:
            reasons.append("unverified")
        if epistemic_type in _SPECULATIVE_TYPES:
            reasons.append("speculative_type")
        if sources < max(1, min_independent_sources):
            reasons.append("insufficient_independent_sources")
        do_not_promote = bool(reasons)
        confidence = 0.0 if do_not_promote else max((c.confidence or 0.0) for c in claims)

        ledger.append(AggregatedClaim(
            claim_id=claim_id,
            subject=head.subject,
            predicate=head.predicate,
            value=head.value,
            epistemic_type=epistemic_type,
            verification_state=state,  # type: ignore[arg-type]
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
    """``autonomous_verifier`` hükümlerini kanonik katkılara çevirir.

    Hedefin kendi profil beyanı bir ``declaration``'dır (asla gözlem değil).
    http(s) URL'si olmayan hüküm ``unverified``'a düşürülür. ``verified``
    iddianın güveni, sayılan jüri oylarından onaylayanların payıdır; diğer
    her durum 0.0 taşır.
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
        state: ClaimVerificationState = _JURY_STATE.get(
            str(_field(item, "truth_status", "") or "").strip().upper(), "unverified"
        )
        if state != "unverified" and not urls:
            state = "unverified"
        confidence = 0.0
        if state == "verified":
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
                source_agent="autonomous_verifier",
                source_urls=urls,
                confidence=confidence,
            ),
        ))
    return contributions
