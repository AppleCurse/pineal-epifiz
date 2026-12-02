"""Regression tests for all 7 Goose Faz 1/5 deep-audit structural & live-output fixes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import numpy as np
import pytest
from pydantic import ValidationError

from agent_core.agents.autonomous_verifier import (
    AutonomousVerifier,
    VOTE_UNKNOWN,
    VOTE_VERIFIED,
    claim_support_ratio,
)
from agent_core.agents.depth_analyst import DepthAnalyst, DepthFinding, DepthReport
from agent_core.agents.human_behavior import DigitalColdReading, HumanBehaviorAnalyzer
from agent_core.domain.evidence_models import EvidenceItem
from agent_core.domain.pillar_models import AbsenceHypothesis, EvidenceStatus
from agent_core.engines.strata_engine import StrataEngine
from agent_core.engines.void_engine import CATEGORY_LEXICON, VoidEngine
from agent_core.services.claim_aggregator import aggregate_task_claims
from agent_core.services.cross_profiler import correlate_profiles
from agent_core.services.evidence_timeline import build_evidence_timeline
from agent_core.services.llm_gateway import LLMGateway
from agent_core.services.search_engine import SearchOutcome, SearchResult
from agent_core.services.tier2_evidence_adapter import canonicalize_tier2_output
from agent_core.services.verdict_synthesizer import (
    build_evidence_digest,
    build_synthesis_decision,
)


# ---------------------------------------------------------------------------
# Fix #1: Dual-track deduplication, allowlisted _core(), line-safe truncation
# ---------------------------------------------------------------------------
def test_verdict_synthesizer_deduplicates_canonicalized_engine_and_blocks_free_keys():
    canon_items = canonicalize_tier2_output(
        "human_behavior",
        {
            "data_confidence": True,
            "observations": ["Profil sahne provalarını düzenli paylaşıyor."],
            "possible_interpretations": ["Sanatsal disiplin ön planda."],
        },
    )
    room_state = {
        "active_tasks": {
            "task_dedup": {
                "status": "COMPLETED",
                "evidence_chain": [
                    {
                        "agent": "human_behavior",
                        "evidence_type": "agent_output",
                        "result": {
                            "observations": ["HAM KOPYA BU SATIR ÇİFT SAYILMAMALI"],
                            "arbitrary_unallowlisted_leak": "GİZLİ SIZINTI METNİ ASLA ÇIKMAMALI",
                        },
                    },
                    {
                        "agent": "tier2_evidence_adapter",
                        "evidence_type": "canonical_evidence",
                        "result": {"items": [it.model_dump(mode="json") for it in canon_items]},
                    },
                    {
                        "agent": "passion_mapper",
                        "evidence_type": "agent_output",
                        "result": {
                            "summary": "Tiyatro ve sahne sanatları odağı belirgin.",
                            "arbitrary_unallowlisted_leak": "BU ANAHTAR İZİN LİSTESİNDE YOK",
                        },
                    },
                ],
            }
        }
    }
    digest = build_evidence_digest(room_state)
    assert "HAM KOPYA BU SATIR ÇİFT SAYILMAMALI" not in digest
    assert "GİZLİ SIZINTI METNİ ASLA ÇIKMAMALI" not in digest
    assert "BU ANAHTAR İZİN LİSTESİNDE YOK" not in digest
    assert "[tier2_evidence_adapter/canonical_evidence]" in digest
    assert "Tiyatro ve sahne sanatları odağı belirgin." in digest


def test_verdict_synthesizer_truncates_on_line_boundary_not_mid_id():
    items = []
    for idx in range(18):
        items.append(
            {
                "agent": f"agent_{idx}",
                "evidence_type": "agent_output",
                "result": {"summary": f"Kanıt özeti satır numarası {idx:02d} — " + ("uzun metin " * 14)},
            }
        )
    digest = build_evidence_digest(
        {"active_tasks": {"t_budget": {"status": "COMPLETED", "evidence_chain": items}}}
    )
    assert len(digest) <= 2000
    for line in digest.splitlines():
        assert line.startswith("GÖREV ") or line.startswith("- [")


# ---------------------------------------------------------------------------
# Fix #2: DepthAnalyst strict schema, per-block budgets & non-clinical wording
# ---------------------------------------------------------------------------
def test_depth_models_forbid_extra_smuggling_fields():
    with pytest.raises(ValidationError):
        DepthFinding(
            topic="meslek",
            observation="Oyuncu beyanı",
            evidence_quotes=["Oyuncu"],
            clinical_diagnosis="narsist",  # type: ignore[call-arg]
        )
    with pytest.raises(ValidationError):
        DepthReport(
            reality_index=0.8,
            reality_rationale="Tutarlı",
            essence_one_liner="Özet",
            verified=True,  # type: ignore[call-arg]
        )


@pytest.mark.asyncio
async def test_depth_analyst_enforces_prompt_budget_and_non_clinical_prompt():
    captured: list[str] = []

    async def _fake_chain(prompt, schema, **kwargs):
        captured.append(prompt)
        return DepthReport(
            reality_index=0.75,
            reality_rationale='"Oyuncu" beyanı sahne gönderileriyle uyumlu.',
            reality_findings=[
                DepthFinding(
                    topic="vitrin",
                    observation="Sahne çalışmaları paylaşılmış.",
                    evidence_quotes=["Oyuncu"],
                )
            ],
            contradictions=[],
            essence_one_liner="Mesleki vitrin odaklı kamusal profil.",
        )

    gw = MagicMock(spec=LLMGateway)
    gw.query_json_chain = AsyncMock(side_effect=_fake_chain)
    analyst = DepthAnalyst(llm_gateway=gw)
    huge_profile = {
        "username": "lemandavran",
        "bio": "Kategori: Oyuncu",
        "posts": ["Sahne provası " * 200 for _ in range(40)],
        "raw_html": "<html>" + ("X" * 90000) + "</html>",
        "posts_meta": [{"blob": "Y" * 5000} for _ in range(30)],
    }
    rep = await analyst.analyze({"target_profile": huge_profile}, [])
    assert rep.available is True
    assert rep.data_confidence is True
    assert len(captured) == 1
    assert len(captured[0]) <= 24000
    assert "raw_html" not in captured[0]
    assert "psikolojik röntgeni" not in captured[0]


# ---------------------------------------------------------------------------
# Fix #3 & Fix #4: EvidenceItem validators, is_grounded_observation & timeline
# ---------------------------------------------------------------------------
def test_evidence_item_rejects_inverted_window_smuggled_metrics_and_bad_ev_ref():
    t0 = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
    with pytest.raises(ValidationError):
        EvidenceItem(
            evidence_id="ev_" + "a" * 20,
            source_engine="test",
            epistemic_type="observation",
            content="Ters pencere",
            observed_at=t0,
            window_start=t0,
            window_end=t0 - timedelta(hours=1),
        )
    with pytest.raises(ValidationError):
        EvidenceItem(
            evidence_id="ev_" + "b" * 20,
            source_engine="test",
            epistemic_type="inference",
            content="Gizli güven sızıntısı",
            observed_at=t0,
            source_metrics={"calibrated_confidence": 0.99},
        )
    with pytest.raises(ValidationError):
        EvidenceItem(
            evidence_id="ev_" + "c" * 20,
            source_engine="test",
            epistemic_type="inference",
            content="Bozuk ev_ referansı",
            observed_at=t0,
            provenance_refs=["ev_short_invalid"],
        )


def test_dangling_ev_ref_is_not_marked_grounded_in_timeline_or_synthesis():
    t0 = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
    dangling_item = EvidenceItem(
        evidence_id="ev_" + "1" * 20,
        source_engine="test_engine",
        epistemic_type="observation",
        content="Var olmayan kanıta referans veren gözlem",
        observed_at=t0,
        provenance_refs=["ev_" + "f" * 20],
    )
    tl = build_evidence_timeline([dangling_item])
    assert len(tl.entries) == 1
    assert tl.entries[0].provenance_grounded is False

    decision = build_synthesis_decision({"evidence_timeline": [e.model_dump(mode="json") for e in tl.entries]})
    assert decision["decision_ready"] is False
    assert decision["sentences"] == []


def test_unprovenanced_tier2_observation_is_not_grounded_and_downgraded_in_aggregator():
    items = canonicalize_tier2_output(
        "human_behavior",
        {"data_confidence": True, "observations": ["Kanıtsız LLM gözlemi"]},
    )
    assert len(items) == 1
    # [P0 · EPİSTEMİK KAPI — birleşik] Kaynaksız "observation" etiketi kaynağında
    # `inference` olarak yeniden tiplenir ve FAZ 1.5 bayrağını da taşır.
    assert items[0].epistemic_type == "inference"
    assert items[0].scope["reclassified_from"] == "observation"
    assert items[0].scope["unreferenced_agent_assertion"] is True
    assert items[0].is_grounded_observation is False

    claims = aggregate_task_claims(
        {"target_profile": {"username": "lemandavran"}},
        [
            {
                "agent": "tier2_evidence_adapter",
                "evidence_type": "canonical_evidence",
                "result": {"items": [items[0].model_dump(mode="json")]},
            }
        ],
    )
    assert len(claims) == 1
    assert claims[0].epistemic_type in {"inference", "hypothesis"}
    assert claims[0].epistemic_type != "observation"
    assert claims[0].do_not_promote is True


# ---------------------------------------------------------------------------
# Fix #5 & Fix #6: VoidEngine ROLE_BOUNDARY/coverage + StrataEngine guards
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_void_engine_emits_role_boundary_and_explicit_category_partition():
    rep = await VoidEngine().analyze(
        {
            "target_profile": {
                "username": "lemandavran",
                "category": "Oyuncu",
                "post_count": 439,
                "bio": "Oyuncu · Sahne ve sinema projeleri menajerlik iletişim",
                "posts": [
                    "Bu akşam tiyatro sahnesinde prömiyer heyecanı ve yeni film çekimi setinden kareler paylaşıyorum tüm seyircilerimize teşekkürler.",
                    "Yeni sezon sahne provaları tüm hızıyla tiyatro ekibimizle devam ediyor sanat ve sinema dolu güzel bir hafta diliyorum.",
                    "Festival gösterimi sonrası yönetmen ve oyuncu arkadaşlarımızla kuliste oyun üzerine keyifli bir söyleşi gerçekleştirdik.",
                ],
            }
        }
    )
    assert set(rep.observed_categories) | set(rep.not_observed_categories) == set(CATEGORY_LEXICON)
    assert set(rep.observed_categories).isdisjoint(set(rep.not_observed_categories))
    assert rep.status == EvidenceStatus.LOW_POWER
    rel_sig = next(s for s in rep.signals if s.category == "romance")
    assert AbsenceHypothesis.ROLE_BOUNDARY in rel_sig.hypotheses


@pytest.mark.asyncio
async def test_strata_engine_rejects_zero_depth_deduplicates_and_guards_variance():
    same_ts = "2026-11-28T12:00:00+00:00"
    r_zero = await StrataEngine().analyze(
        {
            "target_profile": {
                "posts": [
                    {"timestamp": same_ts, "text": f"Gönderi {i}", "likes": None, "comments": "3"}
                    for i in range(10)
                ]
            }
        }
    )
    assert r_zero.status == EvidenceStatus.INSUFFICIENT_DATA
    assert "0d" in r_zero.machine_note

    # Noisy single-outlier tertile must NOT trigger false significant engagement drift
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    noisy_posts = []
    engagements = [10, 10, 10, 10, 10, 10, 0, 0, 900]
    for idx, eng in enumerate(engagements):
        noisy_posts.append(
            {
                "timestamp": (base + timedelta(days=idx * 5)).isoformat(),
                "text": "Standart sahne paylaşımı metni",
                "likes": eng,
                "comments": None,
            }
        )
    r_noisy = await StrataEngine().analyze({"target_profile": {"posts": noisy_posts}})
    eng_drift = next(d for d in r_noisy.drifts if d.metric == "engagement_level")
    assert eng_drift.is_significant is False


# ---------------------------------------------------------------------------
# Fix #7: @lemandavran HumanBehavior, CrossProfiler & AutonomousVerifier
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_human_behavior_sanitizes_visual_edge_wording_and_injects_role_context(monkeypatch):
    import cv2

    analyzer = HumanBehaviorAnalyzer()
    analyzer._force_legacy_crop_for_tests = True
    monkeypatch.setattr(cv2, "Canny", lambda roi, t1, t2: np.full((30, 60), 100, dtype=np.uint8))
    img = np.zeros((200, 200, 3), dtype=np.uint8)
    signals = analyzer._analyze_visual_micro_img(img)
    edge_sig = next(s for s in signals if s.signal_type == "visual_edge_density")
    assert "omuz" not in edge_sig.evidence.lower()
    assert "kas gerginliği kanıtı değildir" in edge_sig.evidence

    captured_prompts: list[str] = []

    async def _fake_hb_chain(prompt, schema, **kwargs):
        captured_prompts.append(prompt)
        return DigitalColdReading(
            observations=["Sahne provaları düzenli paylaşılmış."],
            possible_interpretations=["Mesleki vitrin iletişimi."],
            confidence=0.7,
        )

    gw = MagicMock(spec=LLMGateway)
    gw.query_json_chain = AsyncMock(side_effect=_fake_hb_chain)
    res = await analyzer.execute(
        {
            "target_profile": {
                "username": "lemandavran",
                "category": "Oyuncu",
                "bio": "🎭🗝️",
                "posts": ["Sahne provası #tiyatro"],
                "post_units": [
                    {
                        "index": 0,
                        "timestamp": "2026-11-01T18:00:00Z",
                        "caption_body": "Sahne provası",
                        "hashtags": ["#tiyatro"],
                        "likes": 240,
                        "comments": 12,
                    }
                ],
                "sampling_window": {
                    "captured_post_count": 12,
                    "declared_total_posts": 439,
                    "coverage_note": "Son 12/439 gönderi (%2.7)",
                },
            },
            "identity_context": {"independent_source_count": 3, "clusters": [{"title": "IMDb"}]},
        },
        memory=None,
        llm_gateway=gw,
    )
    assert res.data_confidence is True
    assert "ROLE_BOUNDARY" in captured_prompts[0]
    assert "Son 12/439 gönderi" in captured_prompts[0]


def test_cross_profiler_connects_anchored_entertainment_directories_for_lemandavran():
    corr = correlate_profiles(
        {"username": "lemandavran", "platform": "instagram", "bio": "🎭"},
        osint_footprint={},
        identity_context={
            "clusters": [
                {
                    "hits": [
                        {
                            "url": "https://www.imdb.com/name/nm9876543/",
                            "title": "Leman Davran - Actress - IMDb",
                            "anchor_strength": "anchored_high",
                        },
                        {
                            "url": "https://tiyatrolar.com.tr/sahne-sanatcilari/leman-davran",
                            "title": "Leman Davran | Tiyatrolar.com.tr",
                            "anchor_strength": "anchored_high",
                        },
                        {
                            "url": "https://www.beyazperde.com/sanatcilar/sanatci-54321-leman-davran/",
                            "title": "Leman Davran - Beyazperde",
                            "anchor_strength": "anchored_medium",
                        },
                    ]
                }
            ]
        },
    )
    matched_platforms = {m.target_platform for m in corr.matches}
    assert {"imdb", "tiyatrolar", "beyazperde"} <= matched_platforms
    assert len(corr.items) == len(corr.matches)
    for item in corr.items:
        assert item.confidence is None
        assert item.source_metrics.get("coverage_is_probability") is False
        assert "%" not in item.content
        assert len(item.provenance_refs) >= 1


@pytest.mark.asyncio
async def test_autonomous_verifier_corroborates_declared_category_across_bilingual_open_web():
    assert claim_support_ratio("Oyuncu", "Leman Davran | Actress - IMDb") == 1.0

    mock_search = MagicMock()
    mock_search.tavily_key = "tvly-test"
    mock_search.serpapi_key = None
    mock_search.exa_key = None
    mock_search.search = AsyncMock(
        return_value=SearchOutcome(
            status="ok",
            available=True,
            results=[
                SearchResult(
                    query="Leman Davran Oyuncu",
                    source_url="https://www.imdb.com/name/nm9876543/",
                    content="Leman Davran is known as an Actress in Turkish cinema and television series.",
                ),
                SearchResult(
                    query="Leman Davran Oyuncu",
                    source_url="https://tiyatrolar.com.tr/sahne-sanatcilari/leman-davran",
                    content="Leman Davran tiyatro ve sinema oyuncusu olarak birçok oyunda rol almıştır.",
                ),
            ],
        )
    )

    mock_gw = MagicMock(spec=LLMGateway)
    # Extract fails + all juror seats error out (provider outage simulation)
    mock_gw.query_json_chain = AsyncMock(side_effect=RuntimeError("OpenRouter credit exhausted"))

    verifier = AutonomousVerifier(search_engine=mock_search)
    rep = await verifier.execute(
        {
            "target_profile": {
                "username": "lemandavran",
                "name": "Leman Davran",
                "category": "Oyuncu",
                "bio": "🎭🎈🗝️",
            }
        },
        memory=None,
        llm_gateway=mock_gw,
    )
    assert rep.status == "VERIFIED"
    assert rep.data_confidence is True
    assert len(rep.verifications) == 1
    v = rep.verifications[0]
    assert v.claim_text == "Oyuncu"
    assert v.truth_status == VOTE_VERIFIED
    assert v.decision_rule == "coklu_bagimsiz_kaynak_meslek_teyidi"
    assert "imdb.com" in v.evidence_url

    # Single-domain hit must NOT corroborate when jurors error (homonym/noise guard)
    mock_search.search = AsyncMock(
        return_value=SearchOutcome(
            status="ok",
            available=True,
            results=[
                SearchResult(
                    query="Leman Davran Oyuncu",
                    source_url="https://www.imdb.com/name/nm9876543/",
                    content="Leman Davran is known as an Actress in cinema.",
                ),
            ],
        )
    )
    rep_single = await verifier.execute(
        {
            "target_profile": {
                "username": "lemandavran",
                "name": "Leman Davran",
                "category": "Oyuncu",
                "bio": "🎭",
            }
        },
        memory=None,
        llm_gateway=mock_gw,
    )
    assert rep_single.status == "UNVERIFIED"
    assert rep_single.verifications[0].truth_status == VOTE_UNKNOWN
