"""Comprehensive unit & architectural contract tests for P0 + P1 + P2 overhaul."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
from openai import AsyncOpenAI

from agent_core.agents.autonomous_verifier import AutonomousVerifier
from agent_core.agents.depth_analyst import DepthAnalyst
from agent_core.agents.human_behavior import DigitalColdReading
from agent_core.capabilities.base import make_evidence
from agent_core.domain.evidence_models import Claim, PostUnit, SamplingWindow
from agent_core.domain.pillar_models import EvidenceStatus
from agent_core.engines.seismos_engine import SeismosEngine
from agent_core.engines.strata_engine import StrataEngine
from agent_core.engines.void_engine import VoidEngine
from agent_core.services import memory_crystal
from agent_core.services.claim_aggregator import aggregate_task_claims, stable_claim_id
from agent_core.services.claim_decision_gate import (
    DIRECT_REFUTATION_BASIS,
    build_claim_decision_gate,
    filter_message_for_claim_gate,
)
from agent_core.services.evidence_timeline import build_evidence_timeline
from agent_core.services.identity_context import (
    build_identity_context_from_results,
    enrich_public_identity_context,
)
from agent_core.services.llm_gateway import LLMGateway, SpendCapExceeded
from agent_core.services.post_units import (
    attach_visual_to_post_units,
    build_post_units,
    build_sampling_window,
    split_caption_and_hashtags,
)
from agent_core.services.report_factory import render_markdown
from agent_core.services.tier2_evidence_adapter import canonicalize_tier2_output
from agent_core.services.uncertainty_engine import UncertaintyEngine
from agent_core.services.upstream_findings import upstream_findings_block
from agent_core.services.verdict_synthesizer import (
    build_evidence_digest,
    build_synthesis_decision,
    build_verdict_digest,
)


# ---------------------------------------------------------------------------
# P0 — DepthAnalyst Quote Integrity + LLMGateway Preflight Ceilings
# ---------------------------------------------------------------------------

def test_depth_analyst_never_smuggles_contradiction_detail_into_evidence_quote():
    ctx = DepthAnalyst._structured_verification_context({
        "verifications": {
            "verifications": [
                {
                    "claim_id": "clm_0123456789abcdefabcd",
                    "claim_origin": "bio_extracted",
                    "claim_text": "Oyuncu",
                    "truth_status": "BİLİNMİYOR",
                    "evidence_url": "https://example.org/bio",
                    "evidence_quote": "",
                    "contradiction_detail": "[Açık Web Bulgusu] Tiyatro oyuncusu özeti",
                }
            ],
            "canonical_observation_checks": [],
        }
    })
    assert len(ctx["bio_claims"]) == 1
    claim = ctx["bio_claims"][0]
    assert claim["evidence_quote"] == ""
    assert claim["contradiction_detail"] == "[Açık Web Bulgusu] Tiyatro oyuncusu özeti"


@pytest.mark.asyncio
async def test_llm_gateway_blocks_oversized_prompt_and_excessive_single_call_cost(monkeypatch):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setenv("LIVE_LLM_E2E", "1")
    monkeypatch.setenv("PINEAL_MAX_PROMPT_BYTES", "5000")
    monkeypatch.setenv("PINEAL_MAX_CALL_COST_USD", "0.0001")
    gw = LLMGateway()
    gw.set_key("sk-or-v1-test", unlock_live=True)
    gw.client = AsyncOpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key="sk-or-v1-test",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        max_retries=0,
    )

    with pytest.raises(SpendCapExceeded, match="PINEAL_PROMPT_CEILING_EXCEEDED"):
        await gw.query("x" * 6000, model="upstage/solar-pro4")
    assert calls["n"] == 0

    with pytest.raises(SpendCapExceeded, match="PINEAL_CALL_COST_CEILING_EXCEEDED"):
        await gw.query("kisa prompt", model="anthropic/claude-sonnet-5")
    assert calls["n"] == 0
    assert gw.budget_status()["max_prompt_bytes"] == 5000


# ---------------------------------------------------------------------------
# P0 — Epistemic Gating: Tier-2 Unreferenced Assertions, Verdict, Uncertainty, Category Gate
# ---------------------------------------------------------------------------

def test_unreferenced_tier2_observations_are_never_rendered_as_gozlem_in_reports():
    cold = DigitalColdReading(
        observations=["Kişi içe dönük bir savunma hattı kuruyor."],
        possible_interpretations=["Sosyal mesafe tercihi olabilir."],
        alternative_interpretations=[],
        unsupported_claims=["Gece uykusuzluğu kesinleşti."],
        micro_signals=[],
        confidence=0.8,
        achilles_score=40.0,
        resonance_potential=0.6,
        data_confidence=True,
    )
    tier2_items = canonicalize_tier2_output("human_behavior", cold)
    real_obs = make_evidence(
        content="Açık profilde 50 gönderi ve 'Oyuncu' kategorisi okundu.",
        source_engine="instagram_scraper",
        epistemic_type="observation",
        provenance_refs=["https://www.instagram.com/lemandavran/"],
        confidence=0.95,
        # [PR #205] Güven yalnız kalibrasyon beyanıyla taşınabilir.
        calibration_method="uncalibrated:test_fixture",
    )
    timeline = build_evidence_timeline([real_obs, *tier2_items])
    by_id = {e.evidence_id: e for e in timeline.entries}
    assert by_id[real_obs.evidence_id].confidence == 0.95
    assert by_id[real_obs.evidence_id].provenance_grounded is True
    assert all(by_id[it.evidence_id].provenance_grounded is False for it in tier2_items)

    md = render_markdown(
        title="Epistemik Rapor",
        subject="@lemandavran",
        created_at="2026-11-28T12:00:00Z",
        entries=list(timeline.entries),
        stats={"rejected_item_count": 0, "excluded_strategy_count": 0},
    )
    assert "**GÖZLEM (Kaynaktan Doğrudan Okunan):** 1 kayıt" in md
    assert "**YORUM (Olası Değerlendirme — kesin kanıt değildir):** 2 kayıt" in md
    assert "[GÖZLEM] Kişi içe dönük" not in md


def test_verdict_synthesizer_excludes_unsupported_claims_sorts_by_timestamp_and_links_evidence():
    older_inserted_later = SimpleNamespace(
        status="completed",
        updated_at="2026-11-28T09:00:00Z",
        evidence_chain=[{"agent": "mirror_truth", "evidence_type": "agent_output", "result": {"summary": "Eski görev bulgusu burada yer alıyor"}}],
    )
    newer_inserted_first = SimpleNamespace(
        status="completed",
        updated_at="2026-11-28T11:30:00Z",
        evidence_timeline={
            "entries": [
                {
                    "evidence_id": "ev_abcdef0123456789abcd",
                    "epistemic_type": "observation",
                    "content": "Instagram profil başlığında Oyuncu kategorisi okundu.",
                    "provenance_refs": ["https://www.instagram.com/lemandavran/"],
                    "provenance_grounded": True,
                }
            ]
        },
        evidence_chain=[
            {
                "agent": "human_behavior",
                "evidence_type": "agent_output",
                "result": {
                    "observations": ["Sahne arkası paylaşımları yoğun."],
                    "unsupported_claims": ["BU DESTEKSİZ İDDİA ASLA SIZMAMALI"],
                    "fallback_reason": "BU FALLBACK METNİ SIZMAMALI",
                },
            }
        ],
    )
    room = {"active_tasks": {"op_newest": newer_inserted_first, "op_older": older_inserted_later}}
    ev_digest = build_evidence_digest(room)
    full_digest = build_verdict_digest(room)
    assert "GÖREV op_newest" in ev_digest
    assert "BU DESTEKSİZ İDDİA ASLA SIZMAMALI" not in full_digest
    assert "BU FALLBACK METNİ SIZMAMALI" not in full_digest
    assert "ev_abcdef0123456789abcd" in full_digest

    decision = build_synthesis_decision(newer_inserted_first)
    assert decision["decision_ready"] is True
    assert decision["sentences"][0]["evidence_ids"] == ["ev_abcdef0123456789abcd"]


def test_uncertainty_engine_ignores_unsupported_claims_and_discounts_unquoted_findings():
    ue = UncertaintyEngine()
    score_meta_only, _ = ue.calculate_data_score(
        {"unsupported_claims": ["desteksiz bir iddia"], "fallback_reason": "no_bio"},
        "unknown_custom_agent",
    )
    assert score_meta_only == 0.0

    unquoted_score = ue._score_field_value(
        [{"topic": "vitrin", "observation": "sahneleme var", "evidence_quotes": []}],
        0.0,
    )
    quoted_score = ue._score_field_value(
        [{"topic": "vitrin", "observation": "sahneleme var", "evidence_quotes": ["birebir alıntı"]}],
        0.0,
    )
    assert unquoted_score < quoted_score
    assert unquoted_score == pytest.approx(0.35)
    assert quoted_score == pytest.approx(1.0)


@pytest.mark.asyncio
async def test_category_only_profile_is_verified_and_refuted_single_word_category_blocks_role_attribution():
    captured_queries = []

    class _FakeSearch:
        tavily_key = "tvly-test"
        serpapi_key = None
        exa_key = None

        async def search(self, query, num_results=5):
            captured_queries.append(query)
            return SimpleNamespace(available=True, results=[])

    class _NoopGateway:
        def get_agent_chain(self, *args, **kwargs):
            return []

    verifier = AutonomousVerifier(_FakeSearch())
    await verifier.execute(
        {"target_profile": {"username": "@lemandavran", "name": "Özlem Leman Davran", "bio": "", "category": "Oyuncu"}},
        memory=None,
        llm_gateway=_NoopGateway(),
    )
    assert any("Oyuncu" in q for q in captured_queries), "Bio boşken bile beyan edilen kategori araştırılmalı!"

    # Refuted single-word declared category blocks direct role attribution but NOT generic plural topic
    gate = build_claim_decision_gate({
        "verifications": [
            {
                "claim_id": "clm_9999999999abcdefabcd",
                "claim_origin": "bio_extracted",
                "claim_text": "Doktor",
                "claim_source_refs": ["target_profile.bio", "target_profile.category"],
                "truth_status": "YALAN",
                "evidence_url": "https://example.org/registry",
                "evidence_quote": "Kayıtlarda doktor unvanı bulunmamaktadır.",
                "contradiction_detail": "Resmi kayıt iddiayı çürütüyor.",
                "juror_votes": {"a": "YALAN", "b": "YALAN"},
                "vote_audit": {"a": "kanit_kapisi_gecildi:1.0", "b": "kanit_kapisi_gecildi:1.0"},
                "invalid_votes": {},
                "seat_errors": {},
                "direct_refutation_confirmed": True,
                "direct_refutation_basis": DIRECT_REFUTATION_BASIS,
            }
        ]
    })
    assert gate.decisions[0].decision_state == "BLOCK_SAME_CLAIM"
    assert filter_message_for_claim_gate("Bir doktor olarak görüşünü merak ettim.", gate) == (
        "",
        ["clm_9999999999abcdefabcd"],
    )
    generic_msg = "Doktorlarla ilgili yeni bir belgesel izledim."
    assert filter_message_for_claim_gate(generic_msg, gate) == (generic_msg, [])


# ---------------------------------------------------------------------------
# P1 — PostUnit, IdentityContext (Syndication + Homonym), Upstream & ClaimAggregator
# ---------------------------------------------------------------------------

def test_post_unit_strips_reach_hashtags_maps_vision_roles_and_isolates_pinned_outliers():
    clean, content_tags, reach_tags, mentions = split_caption_and_hashtags(
        "Yeni tiyatro oyunumuz bu akşam prömiyerde @devlettiyatrolari #tiyatro #sahne #keşfet #explore #fyp"
    )
    assert "#keşfet" not in clean and "#explore" not in clean
    assert content_tags == ["tiyatro", "sahne"]
    assert set(reach_tags) == {"keşfet", "explore", "fyp"}
    assert mentions == ["devlettiyatrolari"]

    # Grid slot 0 is a 2019 pinned post; slots 1..7 are recent Nov 2026 posts
    base = datetime(2026, 11, 25, 18, 0, tzinfo=timezone.utc)
    times = [(datetime(2019, 4, 10, 12, 0, tzinfo=timezone.utc)).isoformat()] + [
        (base - timedelta(days=i * 3)).isoformat() for i in range(7)
    ]
    tp = {
        "username": "@lemandavran",
        "post_count": 439,
        "posts": ["Eski sabitlenmiş ödül gecesi"] + [f"Yeni set günü {i} #dizi #keşfet" for i in range(7)],
        "post_times": times,
        "posts_meta": [{"like_count": 500, "comment_count": 20} for _ in range(8)],
        "images": [f"https://cdn.example.com/img_{i}.jpg" for i in range(8)],
    }
    visual_ev = {
        "post_visual_items": [
            {"image_index": 1, "source_url": "https://cdn.example.com/img_1.jpg", "visual_role": "set", "summary": "Dizi seti karavan ve kamera arkası"}
        ]
    }
    window: SamplingWindow = build_sampling_window(tp)
    assert window.has_pinned_outlier is True
    assert window.pinned_count == 1
    assert window.coverage_ratio == pytest.approx(8 / 439, rel=1e-2)
    assert window.low_power is True

    units: list[PostUnit] = attach_visual_to_post_units(build_post_units(tp), visual_ev)
    assert units[0].is_pinned is True
    assert units[1].is_pinned is False
    assert units[1].visual_role == "set"
    assert "karavan" in units[1].visual_summary


@pytest.mark.asyncio
async def test_seismos_does_not_hallucinate_multi_year_silence_from_pinned_post():
    base = datetime(2026, 11, 25, 18, 0, tzinfo=timezone.utc)
    times = [(datetime(2018, 5, 1, 12, 0, tzinfo=timezone.utc)).isoformat()] + [
        (base - timedelta(days=i * 2)).isoformat() for i in range(8)
    ]
    tp = {
        "platform": "instagram",
        "posts": ["2018 sabit post"] + [f"2026 düzenli paylaşım {i}" for i in range(8)],
        "post_times": times,
        "posts_meta": [{"like_count": 100, "comment_count": 5} for _ in range(9)],
    }
    rep = await SeismosEngine(min_silence_hours=48, silence_factor=3).analyze({"target_profile": tp})
    # Without pinned isolation, 2018 -> 2026 produced a ~3,100-day SILENCE_GAP!
    assert all(ev.metrics.get("gap_hours", 0) < 500 for ev in rep.events)


@pytest.mark.asyncio
async def test_identity_context_collapses_syndicated_bios_and_quarantines_homonyms():
    syndicated_text = (
        "Özlem Leman Davran, İstanbul doğumlu tiyatro ve dizi oyuncusudur. "
        "Seksenler dizisinde rol almış ve Devlet Tiyatroları sahnesinde yer almıştır."
    )
    raw_results = [
        {"url": "https://biyografya.example.com/ozlem-leman-davran", "title": "Özlem Leman Davran Kimdir?", "snippet": syndicated_text},
        {"url": "https://kimnereli.example.net/ozlem-leman-davran", "title": "Özlem Leman Davran Biyografisi", "snippet": syndicated_text},
        {"url": "https://haberportali.example.org/ozlem-leman-davran", "title": "Özlem Leman Davran Hayatı", "snippet": syndicated_text},
        # Homonym trap: 2-word common name with conflicting profession and zero handle/category anchor
        {"url": "https://klinik.example.com/leman-davran", "title": "Diş Hekimi Leman Davran", "snippet": "Ankara'da diş hekimi olarak görev yapmaktadır."},
    ]
    tp = {
        "username": "@lemandavran",
        "name": "Özlem Leman Davran",
        "bio": "Özlem Leman Davran\nKategori: Oyuncu",
        "category": "Oyuncu",
    }
    ctx = build_identity_context_from_results(raw_results, tp)
    assert ctx["independent_source_count"] == 1
    assert ctx["syndicated_duplicates_collapsed"] == 2
    assert len(ctx["clusters"][0]["cluster_urls"]) == 3

    # Test homonym quarantine on a 2-word name
    tp_common = {"username": "@denizkaya_stage", "name": "Deniz Kaya", "bio": "", "category": "Oyuncu"}
    ctx_common = build_identity_context_from_results(
        [{"url": "https://belediye.example.com/deniz-kaya", "title": "Deniz Kaya", "snippet": "Deniz Kaya muhasebeci olarak çalışmaktadır."}],
        tp_common,
    )
    assert ctx_common["independent_source_count"] == 0
    assert ctx_common["homonym_quarantined_count"] == 1

    # enrich_public_identity_context populates search_snippets cleanly
    class _StubSearch:
        tavily_key = "tvly-live"
        serpapi_key = None
        exa_key = None

        async def search(self, q, num_results=5):
            return SimpleNamespace(available=True, results=raw_results[:2])

    tp_live = dict(tp, search_snippets=[])
    enriched = await enrich_public_identity_context(tp_live, _StubSearch())
    assert enriched["independent_source_count"] == 1
    assert len(tp_live["search_snippets"]) == 1


def test_upstream_findings_surfaces_verified_context_and_claim_aggregator_flags_conflicts():
    cid = stable_claim_id("@hedef", "declared_claim", "Kıdemli Mimar")
    payload = {
        "target_profile": {"username": "@hedef", "name": "Ada Örnek"},
        "verifications": {
            "verifications": [
                {
                    "claim_id": cid,
                    "claim_origin": "bio_extracted",
                    "claim_text": "Kıdemli Mimar",
                    "truth_status": "YALAN",
                    "evidence_url": "https://oda.example.org/kayit",
                }
            ]
        },
        "_upstream_findings": [
            {"agent": "mirror_truth", "core": "Hedef sakin bir dil kullanıyor ve gece yazıyor.", "epistemic_type": "inference", "verification_status": "unverified", "origin": "task_executor"},
            {"agent": "human_behavior", "core": "Hedef sakin bir dil kullanıyor ve gece yazıyor!", "epistemic_type": "inference", "verification_status": "unverified", "origin": "task_executor"},
        ],
    }
    block = upstream_findings_block(payload)
    assert "DOĞRULANMIŞ / ÇÜRÜTÜLMÜŞ KİMLİK VE HAKEM BAĞLAMI" in block
    assert "YALAN" in block
    # Near-duplicate inference line from second agent was deduplicated!
    assert block.count("sakin bir dil kullanıyor") == 1

    # Claim aggregator links conflict_ids when canonical/tier2 item repeats the refuted claim
    chain = [
        {
            "agent": "tier2_evidence_adapter",
            "evidence_type": "canonical_evidence",
            "result": {
                "items": [
                    {
                        "evidence_id": "ev_11111111112222222222",
                        "epistemic_type": "observation",
                        "source_engine": "human_behavior",
                        "content": "Kıdemli Mimar olarak projeler yürütüyor",
                        "provenance_refs": [],
                        "scope": {"unreferenced_agent_assertion": True},
                    }
                ]
            },
        }
    ]
    claims: list[Claim] = aggregate_task_claims(payload, chain)
    hyp = next(c for c in claims if c.source_agent == "human_behavior")
    refuted = next(c for c in claims if c.source_agent == "autonomous_verifier")
    assert hyp.epistemic_type == "hypothesis"
    assert hyp.verification_state == "refuted"
    assert hyp.do_not_promote is True
    assert hyp.confidence == 0.0
    assert refuted.claim_id in hyp.conflict_ids


# ---------------------------------------------------------------------------
# P2 — StrataEngine, VoidEngine Turkish Morphology & MemoryCrystal Epistemic Gate
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_strata_zero_floor_full_emoji_and_low_power_coverage():
    t0 = datetime(2026, 9, 1, 12, tzinfo=timezone.utc)
    posts = []
    times = []
    meta = []
    for i in range(12):
        times.append((t0 + timedelta(days=i * 3)).isoformat())
        # Early posts have 0 emojis; late posts have theatrical/sparkle emojis outside [😀-🙏]
        posts.append("Sade metin paylaşımı" if i < 8 else "Yeni sahne heyecanı 🎭🗝️💫❤️")
        meta.append({"like_count": 0, "comment_count": 0})

    rep = await StrataEngine().analyze({
        "target_profile": {
            "platform": "instagram",
            "post_count": 439,  # 12 / 439 = 2.7% coverage -> LOW_POWER!
            "posts": posts,
            "post_times": times,
            "posts_meta": meta,
        }
    })
    assert rep.status == EvidenceStatus.LOW_POWER
    assert "düşük kapsama" in rep.machine_note
    emoji_drift = next(d for d in rep.drifts if d.metric == "emoji_density")
    assert emoji_drift.late_value > 0.0, "🎭🗝️💫❤️ emojileri sayılmalı!"
    assert emoji_drift.drift_ratio < 100.0, "0 tabanında r=20000 patlaması olmamalı!"
    assert "→" in emoji_drift.observable and emoji_drift.observable.count("→") == 2


@pytest.mark.asyncio
async def test_void_engine_turkish_morphology_and_not_observed_in_sample_status():
    # Inflected Turkish forms ('ailemle', 'annemin', 'sevgilimle', 'kariyerimde', 'işimde')
    rich_tr_posts = [
        "Bugün ailemle ve annemin yanında harika vakit geçirdik, sevgilimle akşam yemeği yedik.",
        "Kariyerimde ve işimde yeni tiyatro sahnesi projeleriyle çok yoğun bir dönem başladı.",
        "Ailemizle tatilde yürüyüş yaptık, sağlığımız ve uykumuz yerinde çok şükür.",
    ] * 3
    rep = await VoidEngine(min_tokens=20).analyze({
        "target_profile": {
            "bio": "Oyuncu ve sahne sanatçısı",
            "posts": rich_tr_posts,
            "interests": ["politics"],  # politics is absent in corpus!
        }
    })
    void_topics = {s.topic for s in rep.signals if s.absence_score >= 0.4}
    assert "family" not in void_topics, "'ailemle/ailemizle' varken family boşluk sayılmamalı!"
    assert "career" not in void_topics, "'kariyerimde/işimde/sahnesi' varken career boşluk sayılmamalı!"
    assert "politics" in void_topics
    assert rep.status == EvidenceStatus.NOT_OBSERVED_IN_SAMPLE


def test_memory_crystal_blocks_unverified_inferences_and_persists_grounded_observations(tmp_path):
    base = str(tmp_path)
    evidence_chain = [
        {
            "evidence_id": "ev_grounded000000000001",
            "epistemic_type": "observation",
            "source_engine": "instagram_scraper",
            "content": "Özlem Leman Davran profilinde Oyuncu kategorisi okundu.",
            "provenance_refs": ["https://www.instagram.com/lemandavran/"],
        },
        {
            "evidence_id": "ev_unreferenced00000002",
            "epistemic_type": "observation",
            "source_engine": "human_behavior",
            "content": "Kaynaksız ajan gözlemi kristale girmemeli.",
            "provenance_refs": [],
            "scope": {"unreferenced_agent_assertion": True},
        },
        {
            "evidence_id": "ev_inference00000000003",
            "epistemic_type": "inference",
            "source_engine": "depth_analyst",
            "content": "Doğrulanmamış psikolojik çıkarım kristale girmemeli.",
            "provenance_refs": ["agent:depth_analyst"],
        },
        {
            "evidence_id": "ev_refuted0000000000004",
            "epistemic_type": "observation",
            "source_engine": "autonomous_verifier",
            "content": "Çürütülmüş iddia kristale girmemeli.",
            "verification_state": "refuted",
            "do_not_promote": True,
            "provenance_refs": ["https://example.org/refute"],
        },
    ]
    crystal = memory_crystal.crystallize("lemandavran", "tsk_epistemic_1", evidence_chain, base=base)
    assert len(crystal.fragments) == 1
    assert "Oyuncu kategorisi okundu" in crystal.fragments[0].text
