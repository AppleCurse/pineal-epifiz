"""AK-2 — Operation Genesis Faz G1 deterministik matematik, morfoloji ve Yaşam Kırılması kabul testleri."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from agent_core.domain.pillar_models import (
    EvidenceStatus,
    FrequencyReport,
    SeismosReport,
    VoidReport,
)
from agent_core.domain.pillar_wave2_models import GravityReport, PulseReport, StrataReport
from agent_core.engines.frequency_engine import FrequencyEngine
from agent_core.engines.key_engine import KeyEngine
from agent_core.engines.spectrum import analyze_lomb_scargle, analyze_spectrum
from agent_core.engines.void_engine import VoidEngine, _morphological_presence
from agent_core.lifecycle.observation_adapter import AdapterInputs, VisualFrameExtractor
from agent_core.lifecycle.pipeline import analyze_life_rupture
from agent_core.lifecycle.rare_event import assess_rate_shift
from agent_core.psychology.dark_triad import DarkTriadAnalyzer
from agent_core.services.change_tracker import build_snapshot, diff_snapshots
from agent_core.services.follower_audit import audit_followers
from agent_core.services.graph_builder import build_evidence_graph
from agent_core.services.language import detect_language
from agent_core.services.psychodynamic_depth import analyze_depth
from agent_core.services.quote_guard import audit_narrative_quotes
from agent_core.services.theme_cluster import cluster_texts


def test_spectrum_fisher_g_fap_white_noise_false_positive_rate_bounded():
    rng = np.random.default_rng(42)
    false_positives = 0
    trials = 100
    for _ in range(trials):
        noise = rng.normal(0.0, 1.0, size=64).tolist()
        res = analyze_spectrum(noise, bucket_hours=24, fap_threshold=0.05)
        if res.available:
            false_positives += 1
    assert false_positives <= 5, f"white-noise false positive rate too high: {false_positives}/100"


def test_spectrum_linear_ramp_rejected_as_trend_only():
    ramp = [float(i) * 2.5 + 1.0 for i in range(60)]
    res = analyze_spectrum(ramp, bucket_hours=24)
    assert res.available is False
    assert res.reason == "linear_trend_only"
    assert res.dominant_period_days is None


def test_lomb_scargle_recovers_7d_period_from_irregular_timestamps():
    offsets = sorted(
        {0.0, 1.2, 2.5, 3.5, 5.1, 7.0, 8.3, 10.5, 12.1, 14.0, 15.6, 17.5, 19.2, 21.0, 22.8, 24.5, 26.2, 28.0}
    )
    values = [2.0 + 1.5 * np.sin(2.0 * np.pi * d / 7.0) for d in offsets]
    res = analyze_lomb_scargle(offsets, values, fap_threshold=0.05)
    assert res.available is True
    assert res.dominant_period_days is not None
    assert abs(res.dominant_period_days - 7.0) <= 1.2


@pytest.mark.asyncio
async def test_frequency_engine_rejects_two_posts_and_epoch_zero():
    engine = FrequencyEngine(min_samples=8)
    rep_two = await engine.analyze({
        "target_profile": {
            "posts": ["a", "b"],
            "post_times": ["2025-01-01T10:00:00Z", "2025-01-31T10:00:00Z"],
        }
    })
    assert rep_two.status == EvidenceStatus.INSUFFICIENT_DATA
    assert rep_two.dominant_period_days is None

    rep_epoch = await engine.analyze({
        "target_profile": {
            "posts": ["old"] * 10,
            "post_times": ["1970-01-01T00:00:00Z"] * 10,
        }
    })
    assert rep_epoch.status == EvidenceStatus.INSUFFICIENT_DATA


@pytest.mark.asyncio
async def test_void_engine_turkish_uppercase_short_stems_and_negation():
    from agent_core.engines.void_engine import CATEGORY_LEXICON

    for cat in ("family", "romance", "religion"):
        eff, raw, _, _ = _morphological_presence(
            "İSTANBUL AİLEMLE GÜZEL, AŞKIM VE DUALARIM BURADA.",
            cat,
            CATEGORY_LEXICON[cat]["cues"],
        )
        assert raw > 0.0 and eff > 0.0

    engine = VoidEngine(min_tokens=4)
    rep = await engine.analyze({"target_profile": {"posts": ["İSTANBUL AİLEMLE GÜZEL, AŞKIM VE DUALARIM BURADA."]}})
    void_cats = {s.category for s in rep.signals}
    assert "family" not in void_cats
    assert "romance" not in void_cats
    assert "religion" not in void_cats

    neg_eff, _neg_raw, _hits, neg_count = _morphological_presence(
        "Sevgilim yok, hiç aşk olmadı.", "romance", {"aşk", "sevgili"}
    )
    assert neg_count >= 1
    assert neg_eff == 0.0


def test_language_detect_handles_all_caps_turkish():
    finding = detect_language("İSTANBUL VE ANKARA İÇİN BU ÇOK GÜZEL BİR GÜN AMA YARIN İŞE GİDİYORUZ")
    assert finding.language == "tr"


@pytest.mark.asyncio
async def test_key_engine_honesty_no_fabricated_daytime_and_no_weak_promotion():
    key = KeyEngine()
    rep = await key.analyze(
        FrequencyReport(status=EvidenceStatus.INSUFFICIENT_DATA),
        SeismosReport(status=EvidenceStatus.LOW_POWER, event_count=1, max_intensity=2.4),
        VoidReport(status=EvidenceStatus.WEAK, top_voids=["politics"]),
        StrataReport(status=EvidenceStatus.LOW_POWER),
        GravityReport(status=EvidenceStatus.INSUFFICIENT_DATA),
        PulseReport(status=EvidenceStatus.INSUFFICIENT_DATA),
    )
    assert rep.timing_window == "Zaman verisi yetersiz."
    assert rep.status != EvidenceStatus.OBSERVED
    assert rep.rule_trace

    rep_seismos = await key.analyze(
        FrequencyReport(status=EvidenceStatus.OBSERVED, night_energy_share=0.5),
        SeismosReport(status=EvidenceStatus.OBSERVED, event_count=3, max_intensity=4.2),
        VoidReport(status=EvidenceStatus.OBSERVED, top_voids=["conflict"]),
        StrataReport(status=EvidenceStatus.NOT_OBSERVED_IN_SAMPLE),
        GravityReport(status=EvidenceStatus.INSUFFICIENT_DATA),
        PulseReport(status=EvidenceStatus.INSUFFICIENT_DATA),
    )
    assert "Sismik kırılma" in rep_seismos.core_tension
    assert any(v.dimension == "seismic_pacing" for v in rep_seismos.vectors)


def test_dark_triad_psychodynamic_theme_follower_graph_change_quote_and_hook():
    dt = DarkTriadAnalyzer().analyze(
        {"posts": [{"caption": "kısa"}]},
        depth={
            "verdict": "ok",
            "reaction_formation_index": True,
            "evidence_quotes": ["   ", ""],
            "channels": {"declaration": {"signals": {"repetition_score": True}}, "rhythm": {"signals": {"n_ruptures": True}}},
        },
    )
    assert dt.narcissism == 0.0
    assert dt.non_diagnostic_notice

    d1 = analyze_depth({"target_profile": {"posts": [{"caption": "Aynı tema sürekli tekrar ediyor."}]}})
    d2 = analyze_depth({
        "target_profile": {"posts": [{"caption": "Aynı tema sürekli tekrar ediyor."}], "images": ["a.jpg"]},
        "visual_evidence": {"detected_objects": ["desk"]},
    })
    d4 = analyze_depth({
        "target_profile": {"posts": [{"caption": "Aynı tema sürekli tekrar ediyor."}], "images": ["a.jpg"]},
        "visual_evidence": {"detected_objects": ["desk"]},
        "timing_forensics": {"samples": 20, "trajectory": {"ruptures": [{"kind": "gap"}], "regimes": [{"id": 0}]}},
        "follower_audit": {"verdict": "normal", "data_completeness": 1.0, "engagement_rate": 0.05},
    })
    assert 0.0 < d1["confidence"] < d2["confidence"] < d4["confidence"] <= 1.0

    tc = cluster_texts(["Tek bir metin"])
    assert tc["repetition_score"] == 1.0
    assert tc["anomaly_indices"] == []

    fa = audit_followers(50000, 100, [{"like_count": 5, "comment_count": 0}] * 20)
    assert fa.verdict_code == "inflated"
    assert "BOT" not in fa.verdict
    assert "SATIN ALINMIŞ" not in fa.verdict

    g = build_evidence_graph(
        [
            {"source_engine": "void", "provenance_refs": ["void:romance", "https://example.com/a"], "observed_at": "2025-01-01T00:00:00Z"},
            {"source_engine": "post", "provenance_refs": ["post:123", "https://cdn.example.com/b"], "observed_at": "2025-01-02T00:00:00Z"},
            {"source_engine": "gravity", "provenance_refs": ["gravity:core"], "observed_at": "2025-01-03T00:00:00Z"},
        ],
        {"username": "target_x"},
        max_nodes=3,
    )
    node_ids = {n.id for n in g.nodes}
    assert "target:target_x" in node_ids
    assert not any(nid.startswith("host:void") or nid.startswith("host:post") for nid in node_ids)

    s1 = build_snapshot(
        [{"agent": "void", "result": {"items": [{"source_engine": "void", "provenance_refs": ["ref:a"], "content": "a"}]}}],
        task_id="t1",
    )
    s2 = build_snapshot(
        [
            {
                "agent": "void",
                "result": {
                    "items": [
                        {"source_engine": "void", "provenance_refs": ["ref:a"], "content": "a"},
                        {"source_engine": "void", "provenance_refs": ["ref:b"], "content": "b"},
                    ]
                },
            }
        ],
        task_id="t2",
    )
    delta = diff_snapshots(s1, s2)
    assert len(delta.added) >= 1

    audit = audit_narrative_quotes(
        {"summary": "Analiz", "findings": [{"claim": "test", "evidence_quote": "gizli stüdyo duvarı"}]},
        {
            "target_profile": {"posts": [{"caption": "bugün sahildeyim"}]},
            "visual_evidence": {"visual_evidence_summary": "gizli stüdyo duvarı"},
        },
    )
    assert audit["verified_count"] == 0


def test_hook_studio_confidence_clamp_and_fallback_honesty():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from backend.routes.hook_studio import HookResult, register_hook_studio_routes

    app = FastAPI()

    class _FakeGW:
        mode = "zero"

        async def query_json_chain(self, **kwargs):
            if self.mode == "fail":
                raise RuntimeError("llm down")
            return HookResult(
                opening_message="Merhaba",
                opening_topic="Müzik",
                rationale="Gözleme dayalı",
                archetype="warm",
                confidence=0.0,
            )

    gw = _FakeGW()
    register_hook_studio_routes(
        app,
        rate_limit=lambda _k, _r: True,
        rate_identity=lambda _req: "root",
        gateway_provider=lambda: gw,
    )
    client = TestClient(app)

    r_zero = client.post(
        "/api/hook/generate",
        json={"target_name": "testuser", "intent": "warm", "target_profile": {"posts": ["müzik"]}},
    )
    assert r_zero.status_code == 200
    assert r_zero.json()["confidence"] == 0.0
    assert r_zero.json()["evidence_verification_status"] == "unverified"

    gw.mode = "fail"
    r_fail = client.post(
        "/api/hook/generate",
        json={"target_name": "testuser", "intent": "warm", "target_profile": {"posts": ["müzik"]}},
    )
    assert r_fail.status_code == 200
    assert r_fail.json()["confidence"] == 0.0
    assert r_fail.json()["data_confidence"] is False
    assert r_fail.json()["evidence_verification_status"] == "unverified"


def test_life_rupture_250d_confirms_rupture_with_unknown_root_cause_and_short_horizon():
    t0 = datetime(2025, 1, 1, tzinfo=timezone.utc)
    rng = np.random.default_rng(7)
    posts = []
    post_times = []
    frames = []

    baseline_texts = [
        "Bugün arkadaşlarla güneşli parkta harika bir yürüyüş yaptık ve çok mutluyuz!",
        "Ekibimizle beraber yeni projemizi kutladık, harika bir akşam yemeği oldu.",
        "Ailemizle sahilde kahvaltı yaptık, güneş ve deniz bize çok iyi geldi.",
        "Dostlarla konserde buluşup şarkılar söyledik, keyfimiz yerinde.",
    ]
    target_texts = [
        "Ben yalnızım.",
        "Kendimi yorgun hissediyorum.",
        "Benim için zor bir gece.",
        "Yalnız kaldım.",
    ]

    # 180 gün baseline (bağımsız varyanslı gündüz saatleri + sosyal metin + yüksek parlaklık)
    for idx, day in enumerate(range(0, 180, 3)):
        hour = int(rng.integers(10, 17))
        ts = t0 + timedelta(days=day, hours=hour)
        post_times.append(ts.isoformat())
        posts.append(baseline_texts[idx % len(baseline_texts)] + ("!" * int(rng.integers(0, 3))))
        frames.append(
            {
                "frame_id": f"fr_b_{idx}",
                "observed_at": ts.isoformat(),
                "data_confidence": True,
                "capture_class": "camera_incidental",
                "corroboration_checked": False,
                "detected_objects": [],
                "environment_and_places": [],
                "visual_stats": {
                    "brightness": float(0.78 + rng.normal(0.0, 0.04)),
                    "contrast": float(0.55 + rng.normal(0.0, 0.04)),
                },
            }
        )

    # 75 gün kalıcı kırılma (gece saatleri + kısa ben-odaklı metin + karanlık/kurgu medya)
    for idx, day in enumerate(range(180, 255, 3)):
        hour = int(rng.integers(1, 4))
        ts = t0 + timedelta(days=day, hours=hour)
        post_times.append(ts.isoformat())
        posts.append(target_texts[idx % len(target_texts)])
        frames.append(
            {
                "frame_id": f"fr_t_{idx}",
                "observed_at": ts.isoformat(),
                "data_confidence": True,
                "capture_class": "camera_staged",
                "corroboration_checked": False,
                "detected_objects": [],
                "environment_and_places": [],
                "visual_stats": {
                    "brightness": float(0.18 + rng.normal(0.0, 0.03)),
                    "contrast": float(0.22 + rng.normal(0.0, 0.03)),
                },
            }
        )

    obs = VisualFrameExtractor().extract(
        AdapterInputs(
            aligned_posts=[],
            visual_evidence={"frames": frames},
        )
    )
    assert not any(o.signal_id.startswith("ritual.obj.") or o.signal_id == "visual.object_richness" for o in obs)

    report = analyze_life_rupture(
        {
            "posts": posts,
            "post_times": post_times,
            "post_evidence_types": ["platform_post"] * len(posts),
        },
        visual_evidence={"frames": frames},
        subject_id="ak2_250d",
    )
    assert report.status == "RUPTURE_CONFIRMED", (report.status, report.machine_note)
    assert report.root_cause == "UNKNOWN"
    assert report.family_count >= 3

    # 120 günlük seri: RUPTURE_CONFIRMED üretmez, ancak short_horizon_exploratory doldurulur.
    short_report = analyze_life_rupture(
        {
            "posts": posts[-40:],
            "post_times": post_times[-40:],
            "post_evidence_types": ["platform_post"] * 40,
        },
        subject_id="ak2_120d",
    )
    assert short_report.status != "RUPTURE_CONFIRMED"
    assert short_report.short_horizon_exploratory.get("available") is True
    assert short_report.short_horizon_exploratory.get("confirms_rupture") is False

    # İki yönlü assess_rate_shift (%20 -> %90 artışı yakalar)
    shift = assess_rate_shift(
        "test.rate",
        [1.0] * 4 + [0.0] * 16,
        [1.0] * 18 + [0.0] * 2,
    )
    assert shift.status == "increased"
