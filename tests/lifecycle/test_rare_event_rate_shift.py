"""[GENESIS G1.4] İki yönlü ikili oran kayması: ``assess_rate_shift``.

``assess_rate_decline`` yalnızca düşüşü (%80 → %10) yakalıyor; bir seyrek
sinyalin baskın hâle sıçraması (%20 → %90) görünmezdi. ``assess_rate_shift``
bu ikinci yönü ("increased" / "emerged") kapatır; mevcut düşüş kararlarına
dokunmadan, üstüne ekler.

Kilitlenen iddialar:
    * düşüş/``disappeared``/``not_binary``/``insufficient_data`` kararları
      birebir korunur (shift, decline'ın üstüne bindirir, altını bozmaz),
    * artan oran çift kapıyla (etki ≥ MIN_ABSOLUTE_DROP VE z ≥ +THRESHOLD)
      "increased" üretir,
    * baseline'da hiç görülmemiş (0/n) + karşılaştırmada ≥ %80 → "emerged",
    * artış etkisi eşiğinin altındaysa iddia üretilmez (stable),
    * ``two_proportion_z`` işaret sözleşmesinin shift'te de tutarlılığı
      (artış POZİTİF z üretir),
    * sıfır-varyans (iki pencere aynı) → ``insufficient_data``.
"""

from __future__ import annotations

import pytest

from agent_core.lifecycle.rare_event import (
    MIN_BASELINE_SAMPLES,
    MIN_COMPARISON_SAMPLES,
    RATE_Z_THRESHOLD,
    assess_rate_decline,
    assess_rate_shift,
    two_proportion_z,
)


def _series(success: int, total: int) -> list[float]:
    return [1.0] * success + [0.0] * (total - success)


# --- 1 · Düşüş kararları korunur ------------------------------------------


def test_decline_is_not_rewritten_by_shift() -> None:
    """Bir norm düşüşü (declined) shift'te de declined kalır; artışa çevrilmez."""
    baseline = _series(20, 26)
    comparison = _series(2, 20)
    result = assess_rate_shift("s", baseline, comparison)
    assert result.status == "declined"
    assert result.is_decline
    expected = assess_rate_decline("s", baseline, comparison)
    assert result.status == expected.status
    assert result.z == expected.z


def test_disappearance_is_preserved() -> None:
    result = assess_rate_shift("s", _series(26, 26), _series(0, 20))
    assert result.status == "disappeared"
    assert result.is_decline


def test_not_binary_is_preserved() -> None:
    # Sürekli (0/1 dışı) değer → not_binary; shift bu kararı korur
    result = assess_rate_shift("s", [0.3, 0.4] * 10, [0.9] * 20)
    assert result.status == "not_binary"


def test_insufficient_baseline_is_preserved() -> None:
    # baseline < MIN_BASELINE_SAMPLES → insufficient_data
    result = assess_rate_shift(
        "s", _series(1, MIN_BASELINE_SAMPLES - 1), _series(10, MIN_COMPARISON_SAMPLES)
    )
    assert result.status == "insufficient_data"


# --- 2 · Artış / beliren örüntü ------------------------------------------


def test_sparse_to_dominant_is_increased() -> None:
    """Seyrek (%20) → baskın (%90): "increased"."""
    baseline = _series(4, 20)
    comparison = _series(18, 20)
    result = assess_rate_shift("ritual.obj.dua", baseline, comparison)
    assert result.status == "increased"
    assert not result.is_decline
    assert result.baseline_rate == pytest.approx(0.20)
    assert result.comparison_rate == pytest.approx(0.90)
    assert result.absolute_drop is not None
    assert result.absolute_drop == pytest.approx(0.20 - 0.90)
    assert result.z is not None and result.z > 0


def test_zero_to_dominant_is_emerged() -> None:
    """Baseline'da hiç yok (0/n) + karşılaştırmada ≥ %80 → "emerged"."""
    baseline = _series(0, 20)
    comparison = _series(18, 20)
    result = assess_rate_shift("visual.obj.new", baseline, comparison)
    assert result.status == "emerged"
    assert result.baseline_rate == 0.0
    assert result.comparison_rate == pytest.approx(0.90)
    assert result.z is not None and result.z > 0


def test_emerged_requires_high_comparison_rate() -> None:
    """0 → < %80 artış "emerged" değil, "increased"."""
    baseline = _series(0, 20)
    comparison = _series(10, 20)  # 0.50 → ≥ MIN_BASELINE_RATE(0.5) ama < 0.8
    result = assess_rate_shift("s", baseline, comparison)
    assert result.status == "increased"


def test_increase_below_effect_gate_is_not_flagged() -> None:
    """Artış MIN_ABSOLUTE_DROP altındaysa "increased" iddiası yok."""
    baseline = _series(10, 20)    # 0.50
    comparison = _series(11, 20)  # 0.55; rise = 0.05 < 0.30
    result = assess_rate_shift("s", baseline, comparison)
    assert result.status != "increased"
    assert result.status != "emerged"


# --- 3 · İşaret sözleşmesi -------------------------------------------------


def test_increase_produces_positive_z() -> None:
    """Artış POZİTİF z üretir (düşüşün aynası); işaret hatası sessizdir."""
    result = assess_rate_shift("s", _series(2, 20), _series(16, 20))
    assert result.z is not None and result.z > 0


def test_two_proportion_z_sign_contract() -> None:
    """z = (p_a - p_b)/se; a=comparison, b=baseline → artış pozitif, düşüş negatif."""
    z_rise = two_proportion_z(16, 20, 2, 20)
    z_fall = two_proportion_z(2, 20, 16, 20)
    assert z_rise is not None and z_fall is not None
    assert z_rise == pytest.approx(-z_fall)
    assert z_rise > 0 and z_fall < 0


# --- 4 · Sıfır varyans / aynı pencereler -----------------------------------


def test_identical_pools_are_insufficient() -> None:
    """İki pencere de aynı oranda (0/0 varyansı) → insufficient_data (uydurma yok)."""
    result = assess_rate_shift("s", [0.0] * 20, [0.0] * 20)
    assert result.status == "insufficient_data"
    assert result.z is None
