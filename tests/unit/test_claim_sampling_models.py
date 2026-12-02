"""[P0] Kanonik Claim / SamplingWindow sözleşmesi + çizelgede kalibrasyon korunumu."""

from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from agent_core.domain.evidence_models import (
    Claim,
    EvidenceItem,
    SamplingWindow,
    make_claim_id,
)
from agent_core.services.evidence_timeline import build_evidence_timeline

EV = "ev_0123456789abcdef0123"


# ----------------------------------------------------------------- Claim
def test_claim_id_is_deterministic_and_normalized():
    a = make_claim_id("@ornek", "occupation", "Oyuncu")
    b = make_claim_id("  @ORNEK ", "Occupation", "oyuncu")
    assert a == b and a.startswith("clm_") and len(a) == 24
    assert make_claim_id("@ornek", "occupation", "Doktor") != a


def test_unverified_claim_cannot_carry_confidence():
    with pytest.raises(ValidationError, match="confidence"):
        Claim.build(
            source_agent="test",
            subject="@ornek", predicate="occupation", value="Oyuncu",
            epistemic_type="declaration", verification_state="unverified", confidence=0.4,
        )
    with pytest.raises(ValidationError, match="confidence"):
        Claim.build(
            source_agent="test",
            subject="@ornek", predicate="occupation", value="Oyuncu",
            epistemic_type="declaration", verification_state="unverified", confidence=0.01,
        )
    ok = Claim.build(
            source_agent="test",
        subject="@ornek", predicate="occupation", value="Oyuncu", epistemic_type="declaration",
    )
    assert ok.verification_state == "unverified" and not ok.confidence


def test_conclusive_states_require_sources():
    for state in ("verified", "observed", "contested", "refuted"):
        with pytest.raises(ValidationError, match="requires evidence_ids or source_urls"):
            Claim.build(
            source_agent="test",
                subject="@ornek", predicate="occupation", value="Oyuncu",
                epistemic_type="declaration", verification_state=state, confidence=0.5,
            )
    refuted = Claim.build(
            source_agent="test",
        subject="@ornek", predicate="occupation", value="Oyuncu",
        epistemic_type="declaration", verification_state="refuted",
        source_urls=["https://example.test/kayit"], confidence=0.8,
    )
    assert refuted.source_urls == ["https://example.test/kayit"]


def test_unsourced_observation_is_rejected():
    with pytest.raises(ValidationError, match="unsourced output must be typed inference/hypothesis"):
        Claim.build(source_agent="test", subject="@ornek", predicate="mood", value="yalnız", epistemic_type="observation")
    Claim.build(source_agent="test", subject="@ornek", predicate="mood", value="yalnız", epistemic_type="hypothesis")
    Claim.build(
            source_agent="test",
        subject="@ornek", predicate="mood", value="yalnız", epistemic_type="observation",
        evidence_ids=[EV],
    )


def test_source_urls_must_be_http():
    with pytest.raises(ValidationError, match="http"):
        Claim.build(
            source_agent="test",
            subject="@ornek", predicate="x", value="y", epistemic_type="inference",
            source_urls=["javascript:alert(1)"],
        )


# --------------------------------------------------------- SamplingWindow
def test_sampling_window_ratio_is_derived_and_enforced():
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    win = SamplingWindow.build(
        posts_captured=12,
        total_posts_declared=439,
        timestamps=[t0 + timedelta(days=3), t0],
        has_pinned_outlier=True,
    )
    assert win.coverage_ratio == pytest.approx(12 / 439, abs=1e-6)
    assert win.earliest_ts == t0 and win.latest_ts == t0 + timedelta(days=3)
    assert win.is_low_power() is True

    with pytest.raises(ValidationError, match="coverage_ratio must equal"):
        SamplingWindow(posts_captured=12, total_posts_declared=439, coverage_ratio=0.9)
    with pytest.raises(ValidationError, match="requires a positive total_posts_declared"):
        SamplingWindow(posts_captured=12, coverage_ratio=0.5)
    with pytest.raises(ValidationError, match="earliest_ts"):
        SamplingWindow(posts_captured=1, earliest_ts=t0 + timedelta(days=1), latest_ts=t0)


def test_sampling_window_without_declared_total_and_full_coverage():
    win = SamplingWindow.build(posts_captured=50)
    assert win.coverage_ratio is None
    assert win.is_low_power() is False
    full = SamplingWindow.build(posts_captured=60, total_posts_declared=50)
    assert full.coverage_ratio == 1.0  # beyan bayatsa oran 1.0'da kırpılır


# ------------------------------------------- Kalibrasyon çizelgede düşmez
def _item(**kw):
    base = dict(
        evidence_id=EV,
        epistemic_type="observation",
        source_engine="frequency_engine",
        content="Gece paylaşım oranı 0.22",
        provenance_refs=["engine:frequency"],
    )
    base.update(kw)
    return EvidenceItem(**base)


def test_confidence_requires_calibration_method():
    with pytest.raises(ValidationError, match="calibration_method"):
        _item(confidence=0.7)


def test_timeline_preserves_confidence_and_calibration():
    item = _item(confidence=0.7, calibration_method="isotonic:v1", calibration_ref="reports/cal.json")
    entry = build_evidence_timeline([item]).entries[0]
    assert entry.confidence == 0.7
    assert entry.calibration_method == "isotonic:v1"
    assert entry.calibration_ref == "reports/cal.json"

    bare = build_evidence_timeline([_item()]).entries[0]
    assert bare.confidence is None and bare.calibration_method is None
