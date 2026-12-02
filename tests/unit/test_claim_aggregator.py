"""[P1] Ajanlar arası iddia defteri: tekilleştirme, bağımsız kaynak sayısı, çatışma, terfi kapısı."""
import pytest

from agent_core.agents.autonomous_verifier import VerificationResult, VerifierReport
from agent_core.domain.evidence_models import Claim
from agent_core.services.claim_aggregator import (
    ClaimContribution,
    aggregate_claims,
    claims_from_verifier_report,
    independent_source_count,
    source_host,
)
from agent_core.services.upstream_findings import verification_findings_from_report


def _c(agent, value="Oyuncu", predicate="meslek", subject="@ornek", **fields):
    fields.setdefault("epistemic_type", "observation")
    fields.setdefault("verification_state", "observed")
    return ClaimContribution(
        agent=agent,
        claim=Claim.build(subject=subject, predicate=predicate, value=value, source_agent=agent, **fields),
    )


def test_paraphrasing_agents_are_one_source_not_three():
    url = "https://www.sinematurk.com/kisi/ornek"
    ledger = aggregate_claims([
        _c("depth_analyst", source_urls=[url], confidence=0.6),
        _c("mirror_truth", value="  oyuncu ", source_urls=["https://m.sinematurk.com/kisi/ornek"], confidence=0.7),
        _c("human_behavior", value="OYUNCU", source_urls=[url], confidence=0.5),
    ])
    assert len(ledger.claims) == 1
    entry = ledger.claims[0]
    assert entry.agents == ["depth_analyst", "mirror_truth", "human_behavior"]
    assert entry.independent_source_count == 1
    assert entry.do_not_promote is False
    assert entry.confidence == 0.7


def test_min_independent_sources_gate():
    ledger = aggregate_claims(
        [_c("depth_analyst", source_urls=["https://a.test/x"], confidence=0.8)],
        min_independent_sources=2,
    )
    entry = ledger.claims[0]
    assert entry.do_not_promote is True
    assert "insufficient_independent_sources" in entry.do_not_promote_reasons
    assert entry.confidence == 0.0
    two = aggregate_claims(
        [
            _c("depth_analyst", source_urls=["https://a.test/x"], confidence=0.8),
            _c("osint_investigator", source_urls=["https://b.test/y"], confidence=0.6),
        ],
        min_independent_sources=2,
    )
    assert two.claims[0].independent_source_count == 2
    assert two.promotable() == two.claims


def test_verified_vs_refuted_becomes_contradicted_and_is_not_promoted():
    ledger = aggregate_claims([
        _c("osint_investigator", verification_state="verified", source_urls=["https://a.test"], confidence=0.9),
        _c("autonomous_verifier", verification_state="refuted", source_urls=["https://b.test"]),
    ])
    entry = ledger.claims[0]
    assert entry.verification_state == "contested"
    assert entry.do_not_promote is True and entry.confidence == 0.0


def test_functional_predicate_values_conflict_but_occupations_do_not():
    ledger = aggregate_claims([
        _c("osint_investigator", predicate="konum", value="İstanbul", source_urls=["https://a.test"]),
        _c("depth_analyst", predicate="konum", value="Ankara", source_urls=["https://b.test"]),
        _c("osint_investigator", value="Oyuncu", source_urls=["https://a.test"]),
        _c("osint_investigator", value="Yazar", source_urls=["https://c.test"]),
    ])
    ist, ank, actor, writer = ledger.claims
    assert ist.conflict_ids == [ank.claim_id] and ank.conflict_ids == [ist.claim_id]
    assert ist.verification_state == "contested" and ist.do_not_promote
    assert "conflict" in ank.do_not_promote_reasons
    assert actor.conflict_ids == [] and writer.conflict_ids == []
    assert not actor.do_not_promote and not writer.do_not_promote


@pytest.mark.parametrize("etype", ["inference", "hypothesis", "strategy"])
def test_speculative_types_are_never_promoted(etype):
    ledger = aggregate_claims([
        _c("depth_analyst", epistemic_type=etype, verification_state="unverified"),
    ])
    entry = ledger.claims[0]
    assert entry.do_not_promote
    assert {"speculative_type", "unverified"} <= set(entry.do_not_promote_reasons)
    assert entry.confidence == 0.0


def test_source_host_and_internal_evidence_count():
    assert source_host("https://www.Example.com/a") == "example.com"
    assert source_host("not a url") == ""
    assert independent_source_count(["https://a.test/1", "https://a.test/2"], ["ev_1", "ev_2"]) == 2


def test_verifier_report_maps_to_declarations_with_honest_states():
    report = VerifierReport(
        verifications=[
            VerificationResult(
                claim_text="Oyuncu", truth_status="DOĞRULANDI", claim_category="meslek",
                evidence_url="https://a.test/kisi",
                juror_votes={"a": "DOĞRULANDI", "b": "DOĞRULANDI", "c": "BİLİNMİYOR"},
            ),
            VerificationResult(claim_text="Doktor", truth_status="DOĞRULANDI"),  # kaynaksız
            VerificationResult(claim_text="Mimar", truth_status="YALAN", evidence_url="https://b.test"),
        ],
        status="contested",
    )
    contributions = claims_from_verifier_report(report, subject="@ornek")
    states = [(c.claim.value, c.claim.epistemic_type, c.claim.verification_state, c.claim.confidence)
              for c in contributions]
    assert states == [
        ("Oyuncu", "declaration", "verified", 0.667),
        ("Doktor", "declaration", "unverified", 0.0),
        ("Mimar", "declaration", "refuted", 0.0),
    ]
    assert contributions[0].claim.predicate == "meslek"
    assert contributions[1].claim.predicate == "beyan"

    records = verification_findings_from_report(report)
    gate = {r["claim_text"]: (r["do_not_promote"], r["independent_source_count"]) for r in records}
    assert gate == {"Oyuncu": (False, 1), "Doktor": (True, 0), "Mimar": (True, 1)}
