"""[P2] STRATA / VOID dürüstlük sözleşmeleri.

STRATA:
1. Üç katman (erken/orta/geç) tüm seriyi kapsar; orta üçte bir atılmaz.
2. Erken değer 0 iken oran ~10⁶'ya fırlamaz (yumuşatılmış oran + bayrak).
3. Emoji sayımı tam Unicode (❤️ 🎭 🎬 🇹🇷 ZWJ aileleri), yalnız [😀-🙏] değil.
4. Düşük kapsam (12/439) + sabitlenmiş aykırı → LOW_POWER, asla OBSERVED.

VOID:
5. Türkçe çekimli biçimler eşleşir (ailemle, kariyerim, sevgilim).
6. Olumsuzlama ("sevgilim yok") varlık kanıtı sayılmaz.
7. Güçlü boşluk durumu NOT_OBSERVED_IN_SAMPLE'dır, OBSERVED değil.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from agent_core.domain.pillar_models import EvidenceStatus
from agent_core.engines.strata_engine import StrataEngine, count_emoji, smoothed_ratio
from agent_core.engines.void_engine import CATEGORY_LEXICON, VoidEngine, _presence_tr, _token_match


def _profile(texts, *, likes=None, declared=None, pinned=None):
    t0 = datetime(2025, 1, 1, 12, tzinfo=timezone.utc)
    times = [(t0 + timedelta(days=3 * i)).isoformat() for i in range(len(texts))]
    likes = likes or [10] * len(texts)
    meta = [{"like_count": lk, "comment_count": 0, "created_at": ts} for lk, ts in zip(likes, times)]
    profile = {"platform": "instagram", "posts": list(texts), "post_times": times, "posts_meta": meta}
    if declared is not None:
        profile["total_posts_declared"] = declared
    if pinned is not None:
        profile["posts_pinned"] = pinned
    return {"target_profile": profile}


# ------------------------------------------------------------------ STRATA
@pytest.mark.asyncio
async def test_strata_uses_three_tertiles_covering_middle():
    texts = ["kısa"] * 4 + ["orta uzunlukta bir metin burada"] * 4 + ["kısa"] * 4
    r = await StrataEngine().analyze(_profile(texts))
    assert r.early_range and r.middle_range and r.late_range
    tl = next(d for d in r.drifts if d.metric == "text_length")
    assert tl.middle_value is not None and tl.middle_value > tl.early_value
    # Erken = geç ama orta katman tepe yapıyor: yön tutarlı değil.
    assert tl.monotonic is False
    assert tl.is_significant is False


@pytest.mark.asyncio
async def test_strata_non_monotonic_crossing_is_not_significant():
    texts = ["a" * 10] * 4 + ["a" * 200] * 4 + ["a" * 40] * 4
    r = await StrataEngine().analyze(_profile(texts))
    tl = next(d for d in r.drifts if d.metric == "text_length")
    assert tl.drift_ratio > 1.6
    assert tl.monotonic is False and tl.is_significant is False
    assert "orta katman" in tl.observable


@pytest.mark.asyncio
async def test_strata_monotonic_crossing_is_significant():
    texts = ["a" * 10] * 4 + ["a" * 25] * 4 + ["a" * 60] * 4
    r = await StrataEngine().analyze(_profile(texts))
    tl = next(d for d in r.drifts if d.metric == "text_length")
    assert tl.monotonic is True and tl.is_significant is True


def test_zero_base_ratio_is_smoothed_and_flagged():
    r, zero = smoothed_ratio("emoji_density", 0.0, 0.02)
    assert zero is True
    assert r < 10, "erken taban 0 iken oran 10^6'ya fırlamamalı"
    assert smoothed_ratio("emoji_density", 0.0, 0.0) == (1.0, True)
    assert smoothed_ratio("text_length", 100.0, 50.0)[1] is False


@pytest.mark.asyncio
async def test_strata_zero_engagement_base_does_not_explode():
    texts = ["gönderi metni burada"] * 12
    likes = [0] * 4 + [5] * 4 + [10] * 4
    r = await StrataEngine().analyze(_profile(texts, likes=likes))
    eng = next(d for d in r.drifts if d.metric == "engagement_level")
    assert eng.base_was_zero is True
    assert eng.drift_ratio <= 11.0
    assert "taban≈0" in eng.observable


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Teşekkürler ❤️", 1),
        ("Set günü 🎭🎬", 2),
        ("🇹🇷", 1),
        ("👨\u200d👩\u200d👧 ailecek", 1),
        ("👍🏽 tamam", 1),
        ("😀 klasik", 1),
        ("emoji yok", 0),
    ],
)
def test_full_unicode_emoji_clusters(text, expected):
    assert count_emoji(text) == expected


@pytest.mark.asyncio
async def test_strata_low_coverage_with_pinned_outlier_is_low_power():
    texts = ["Sabitlenmiş eski duyuru!!! 🎬"] + ["Yeni dizi seti, harika ekip 🎭"] * 11 + ["son"]
    pinned = [True] + [False] * 12
    r = await StrataEngine().analyze(_profile(texts, declared=439, pinned=pinned))
    assert r.status == EvidenceStatus.LOW_POWER
    assert r.status != EvidenceStatus.OBSERVED
    assert r.pinned_excluded == 1
    assert r.posts_captured == 13 and r.total_posts_declared == 439
    assert r.coverage_ratio == pytest.approx(13 / 439, abs=1e-6)
    assert "düşük güç" in r.machine_note and "sabitlenmiş" in r.machine_note


@pytest.mark.asyncio
async def test_strata_full_coverage_keeps_previous_semantics():
    texts = ["a" * 10] * 4 + ["a" * 25] * 4 + ["a" * 60] * 4
    r = await StrataEngine().analyze(_profile(texts, declared=12))
    assert r.status == EvidenceStatus.OBSERVED
    assert r.coverage_ratio == 1.0


# ------------------------------------------------------------------ VOID
@pytest.mark.parametrize(
    "token,cue",
    [("ailemle", "aile"), ("kariyerim", "kariyer"), ("sevgilim", "sevgili"), ("müziği", "müzik")],
)
def test_void_matches_turkish_inflections(token, cue):
    matched, privative = _token_match(token, cue)
    assert matched and not privative


@pytest.mark.parametrize("token,cue", [("paralel", "para"), ("dinle", "din")])
def test_void_rejects_false_stems(token, cue):
    assert not _token_match(token, cue)[0]


def test_void_privative_suffix_is_flagged():
    matched, privative = _token_match("sevgilisiz", "sevgili")
    assert matched and privative


def test_void_negation_is_not_presence():
    cues = CATEGORY_LEXICON["romance"]["cues"]
    _, eff_neg, _, negated = _presence_tr("Sevgilim yok.", cues)
    _, eff_pos, _, _ = _presence_tr("Sevgilimle tatildeyiz.", cues)
    assert negated >= 1
    assert eff_neg < eff_pos


@pytest.mark.asyncio
async def test_void_strong_absence_is_not_observed_in_sample():
    posts = ["Bugün yine set günü, kamera ışık aksiyon, sahne provası çok iyi geçti."] * 10
    r = await VoidEngine(min_tokens=20).analyze({"target_profile": {"bio": "Oyuncu", "posts": posts}})
    assert r.signals
    assert all(s.status != EvidenceStatus.OBSERVED for s in r.signals)
    assert any(s.status == EvidenceStatus.NOT_OBSERVED_IN_SAMPLE for s in r.signals)
