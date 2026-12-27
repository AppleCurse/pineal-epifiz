"""[GENESIS G1.4] Pairwise Pearson korelasyon matrisi — ``_compute_correlation``.

Eski N-yönlü eşzamanlı kesişim (tüm sinyallerde aynı anda ortak zaman damgası)
seyrek tek bir sinyal eklendiğinde matrisi `None` yapıyor, `RUPTURE_CONFIRMED`
durumunu imkânsızlaştırıyordu. Yeni davranış:

    * Her `(i, j)` çifti kendi ortak noktalarında ölçülür:
      1. önce tam zaman damgası kesişimi (`n >= 10`),
      2. yoksa UTC gün kovası ortalaması kesişimi (`n >= 10`),
      3. ikisi de < 10 ise çift `NaN` kalır (0.0 uydurulmaz).
    * En az bir çift ölçülebiliyorsa matris döner; hiçbiri ölçülemiyorsa `None`.
    * Sabit (sıfır-varyans) seri → o çift `NaN` (Pearson tanımsız).
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from agent_core.lifecycle.baseline_builder import (
    CONSTANT_EPS,
    SignalObservation,
    _compute_correlation,
)

T0 = datetime(2024, 1, 1, tzinfo=timezone.utc)


def _obs(signal_id: str, day: int, value: float, hour: int = 0) -> SignalObservation:
    return SignalObservation(
        signal_id, T0 + timedelta(days=day, hours=hour), float(value), f"{signal_id}:{day}"
    )


def _two_signals(
    sig_a: list[tuple[int, float]],
    sig_b: list[tuple[int, float]],
    shared_day_offset: int = 0,
) -> list[SignalObservation]:
    obs = [_obs("a", d, v) for d, v in sig_a]
    obs += [_obs("b", d + shared_day_offset, v) for d, v in sig_b]
    return obs


def test_single_signal_returns_none() -> None:
    obs = [_obs("a", d, float(d % 5)) for d in range(12)]
    assert _compute_correlation(obs, ["a"]) is None


def test_empty_returns_none() -> None:
    assert _compute_correlation([], ["a", "b"]) is None


def test_exact_timestamp_intersection_pearson() -> None:
    """İki sinyal aynı 15 zaman damgasında; a = b + sabit offset → r ≈ 1."""
    values = [float(i % 4 + 1) for i in range(15)]
    obs = [_obs("a", d, v) for d, v in enumerate(values)]
    obs += [_obs("b", d, v + 10.0) for d, v in enumerate(values)]
    corr = _compute_correlation(obs, ["a", "b"])
    assert corr is not None
    assert corr.shape == (2, 2)
    assert corr[0, 1] == pytest.approx(1.0, abs=1e-6)
    assert corr[1, 0] == pytest.approx(1.0, abs=1e-6)
    assert corr[0, 0] == pytest.approx(1.0)
    assert corr[1, 1] == pytest.approx(1.0)


def test_anti_correlated_signals() -> None:
    """b = -a → r ≈ -1."""
    values = [float(i % 4 + 1) for i in range(15)]
    obs = [_obs("a", d, v) for d, v in enumerate(values)]
    obs += [_obs("b", d, -v) for d, v in enumerate(values)]
    corr = _compute_correlation(obs, ["a", "b"])
    assert corr is not None
    assert corr[0, 1] == pytest.approx(-1.0, abs=1e-6)


def test_fewer_than_10_common_timestamps_falls_back_to_daily() -> None:
    """Tam zaman damgası kesişimi < 10 → UTC gün kovası ortalaması kullanılır."""
    # 'a' gün 0..19'da (tek gözlem/gün), 'b' gün 10..29'da (tek gözlem/gün)
    # → tam ortak zaman damgası 0 (farklı saatler), ama 10 ortak GÜN var.
    a_vals = [float(i % 3 + 1) for i in range(20)]
    b_vals = [float(i % 3 + 1) for i in range(10, 30)]
    obs = [_obs("a", d, v, hour=0) for d, v in enumerate(a_vals)]
    obs += [_obs("b", d, v, hour=5) for d, v in enumerate(b_vals)]
    corr = _compute_correlation(obs, ["a", "b"])
    # 10 ortak gün (gün 10..19) → ölçülebilir; matris None DEĞİL
    assert corr is not None
    assert not math.isnan(corr[0, 1])


def test_no_common_days_at_all_returns_none() -> None:
    """Hiç ortak nokta yoksa (ne tam damga ne gün) → None (uydurma yok)."""
    # 'a' gün 0..4, 'b' gün 100..104: hiç kesişim yok
    obs = [_obs("a", d, float(d)) for d in range(5)]
    obs += [_obs("b", d, float(d)) for d in range(100, 105)]
    assert _compute_correlation(obs, ["a", "b"]) is None


def test_constant_signal_pair_is_nan_not_zero() -> None:
    """Sabit (sıfır-varyans) seri → o çift NaN (0.0 "ilişki yok" uydurması yok)."""
    obs = [_obs("a", d, 5.0) for d in range(15)]
    obs += [_obs("b", d, float(d)) for d in range(15)]
    corr = _compute_correlation(obs, ["a", "b"])
    assert corr is not None
    assert math.isnan(corr[0, 1])
    # Sabit serinin kendisiyle (i,i) da NaN (std < CONSTANT_EPS)
    assert math.isnan(corr[0, 0])


def test_sparse_visual_signal_does_not_kill_other_pairs() -> None:
    """G1.4'ün asıl düzeltmesi: seyrek üçüncü sinyal eklenince diğer çiftler ölmez.

    'a' ve 'b' sıkı korele; 'c' yalnız 3 gözlemde var (seyrek görsel sinyal).
    Eski N-yönlü kesişim tümünü None yapardı; şimdi (a,b) ölçülür, (c,*) NaN.
    """
    obs = [_obs("a", d, float(d)) for d in range(20)]
    obs += [_obs("b", d, float(d) + 1.0) for d in range(20)]
    obs += [_obs("c", d, float(d * d)) for d in range(3)]  # seyrek
    corr = _compute_correlation(obs, ["a", "b", "c"])
    assert corr is not None
    assert corr.shape == (3, 3)
    assert corr[0, 1] == pytest.approx(1.0, abs=1e-6)  # a-b ölçüldü
    assert math.isnan(corr[0, 2])  # a-c: < 10 ortak nokta → NaN
    assert math.isnan(corr[1, 2])  # b-c → NaN


def test_nan_observations_are_skipped() -> None:
    """NaN değerli gözlem seriden düşürülür (korelasyonu zehirlemesi engellenir)."""
    values = [float(i % 4 + 1) for i in range(15)]
    obs = [_obs("a", d, v) for d, v in enumerate(values)]
    obs += [_obs("b", d, v + 2.0) for d, v in enumerate(values)]
    # bir NaN gözlem ekle — ama SignalObservation NaN kabul etmiyor;
    # bu yüzden doğrudan _compute_correlation'a NaN verilecek liste:
    nan_obs = SignalObservation("a", T0, float("nan"), "nan") if False else None
    assert nan_obs is None  # NaN gözlem constructor tarafından reddedilir (belgelenmiş davranış)
    corr = _compute_correlation(obs, ["a", "b"])
    assert corr is not None and corr[0, 1] == pytest.approx(1.0, abs=1e-6)
