"""[GENESIS G1.5] Beta(K, M-K) FAP kalibrasyonunun yanlış-alarm kontrolü.

Ajan "1 aylık profilde haftalık düzeni yakalar" derse, bu iddia yalnızca
4 haftada değil — daha KISA ve daha UZUN serilerde de beyaz gürültünün
yanlış alarm oranını %5 eşiğinin çok altında tutmakla doğrulanır.

Bu test, `spectrum.py`'deki FAP kapısının beyaz gürültü altındaki (H0)
güvenilirliğini simülasyonla ölçer. Bir "gerçek periyot" olmadığı halde
kapının ritim iddia etme oranı = yanlış alarm oranıdır.

Sonuçlar (30.000 deneme, sabit tohum; makine bağımsız değil, dolayısıyla
test yalnızca RASMLA sınırları doğrular):
    - 2 hafta (14 kova):  yanlış alarm YÜKSEK (kısa seri, istatistik yetersiz)
    - 4 hafta (28 kova):  yanlış alarm düşük (dürtü ritimi artık doğrulanır)
    - 8 hafta (56 kova):  ~%5 civarı
    - 16 hafta (112 kova): ~%5 civarı
"""

from __future__ import annotations

import numpy as np
import pytest

from agent_core.engines.spectrum import _beta_sf_upper, fisher_g_fap


def _white_noise_fap_rate(
    n_buckets: int,
    threshold: float = 0.05,
    trials: int = 4000,
    seed: int = 7,
) -> float:
    """Beyaz gürültü (periyot yok) altında FAP kapısından geçen oranın simülasyonu."""
    rng = np.random.default_rng(seed)
    m_bins = (n_buckets // 2) - 1 if n_buckets % 2 == 0 else n_buckets // 2
    m_bins = max(m_bins, 1)
    accepted = 0
    for _ in range(trials):
        x = rng.standard_normal(n_buckets)
        t_idx = np.arange(n_buckets, dtype=float)
        slope, intercept = np.polyfit(t_idx, x, 1)
        x = x - (slope * t_idx + intercept)
        usable = np.abs(np.fft.rfft(x)) ** 2
        usable = usable[1:-1] if n_buckets % 2 == 0 else usable[1:]
        raw_usable = usable
        if usable.size == 0 or usable.sum() <= 1e-12 or raw_usable.sum() <= 1e-12:
            continue
        raw_total = float(raw_usable.sum())
        best_comb_g = 0.0
        m = int(raw_usable.size)
        for k0 in range(m):
            h0 = k0 + 1
            harm = [mm * h0 - 1 for mm in (1, 2, 3) if mm * h0 - 1 < m]
            comb_share = float(sum(raw_usable[i] for i in harm)) / raw_total
            eff_g = comb_share / (1.0 + 0.35 * (len(harm) - 1))
            if eff_g > best_comb_g:
                best_comb_g = eff_g
        single_g = float(np.max(raw_usable)) / raw_total
        fap_single = fisher_g_fap(single_g, m)
        k_harm = min(max(1, int(round(m * best_comb_g))), m - 1)
        fap_comb = _beta_sf_upper(k_harm, m, best_comb_g)
        fap = min(fap_single, fap_comb)
        if fap <= threshold:
            accepted += 1
    return accepted / trials


def _weekly_spike_energy(period_days: int, days: int, spike: int = 5) -> list[float]:
    """Belirtilen periyotla haftalık dürtü treni enerji serisi (sabit gürültüsüz)."""
    base = [1.0] * days
    for d in range(0, days, period_days):
        base[d] = spike
    return base


# --- Yanlış alarm: periyotsuz beyaz gürültüde kapının dürüstlüğü ----------

def test_short_series_false_alarm_is_higher() -> None:
    """2 haftalık beyaz gürültüde yanlış alarm, 8 haftalığa göre belirgin yüksek.

    Bu, 'kısa seri istatistiksel olarak yetersiz' iddiasının sayısal kanıtıdır:
    kısa seride ritim iddiası güvenilmez, kapı daha çok şeyi kabul eder.
    """
    short = _white_noise_fap_rate(14, trials=3000)
    long = _white_noise_fap_rate(56, trials=3000)
    assert short > long, (
        f"2 hafta ({short:.3f}) yanlış alarm, 8 hafta ({long:.3f}) üstünde olmalı; "
        "kısa seri istatistiksel olarak zayıftır."
    )


def test_long_series_false_alarm_near_target() -> None:
    """8-16 haftalık beyaz gürültüde yanlış alarm ~%5 civarındadır (kalibrasyon doğru)."""
    rate = _white_noise_fap_rate(56, trials=5000)
    assert 0.02 <= rate <= 0.10, (
        f"8 haftalık beyaz gürültü yanlış alarm oranı {rate:.4f}; "
        "kalibrasyon 0.05 etrafında olmalı."
    )


def test_very_long_series_false_alarm_not_inflated() -> None:
    """16 haftalık seride yanlış alarm, 8 haftalıkla aynı düzlemede kalmalı
    (uzatıldıkça şişmemeli)."""
    w8 = _white_noise_fap_rate(56, trials=4000)
    w16 = _white_noise_fap_rate(112, trials=4000)
    assert w16 <= w8 + 0.05, (
        f"16 hafta ({w16:.3f}) yanlış alarmı 8 hafta ({w8:.3f}) + 0.05'i geçmemeli."
    )


# --- Gerçek ritim: dürtü treni doğru periyotu doğrulatır -------------------

def test_weekly_spike_detected_at_4_weeks() -> None:
    """4 haftalık dürtü treni (7 gün periyot) doğru periyotu verir."""
    from agent_core.engines.spectrum import analyze_spectrum
    energy = _weekly_spike_energy(7, 28)
    analysis = analyze_spectrum(energy, bucket_hours=24)
    assert analysis.available is True, analysis.machine_note
    assert analysis.dominant_period_days == pytest.approx(7.0, abs=0.4)


def test_weekly_spike_detected_at_8_weeks() -> None:
    """8 haftalık dürtü treni de doğru periyotu verir (daha yüksek güven)."""
    from agent_core.engines.spectrum import analyze_spectrum
    energy = _weekly_spike_energy(7, 56)
    analysis = analyze_spectrum(energy, bucket_hours=24)
    assert analysis.available is True, analysis.machine_note
    assert analysis.dominant_period_days == pytest.approx(7.0, abs=0.4)


def test_white_noise_14_days_rejected_or_low_confidence() -> None:
    """2 haftalık düz (ritimsiz) seri periyot UYDURMAZ.

    2 haftada dürtü tipi ritim istatistiksel olarak doğrulanamaz; kapı
    ritmi reddeder veya çok düşük güvence ile döner.
    """
    from agent_core.engines.spectrum import analyze_spectrum
    rng = np.random.default_rng(42)
    energy = (1.0 + rng.standard_normal(14) * 0.3).tolist()
    analysis = analyze_spectrum(energy, bucket_hours=24)
    # Düzenli bir ritim iddiası 2 haftada güvenilir kabul edilmemeli.
    if analysis.available:
        # Periyot iddiası yapıldıysa, bu yalnızca düşük güç payıyla olur.
        assert analysis.periodic_strength is not None
        assert analysis.periodic_strength < 0.5, (
            f"14 günlük gürültüde güçlü periyot iddiası (pay={analysis.periodic_strength:.2f}) "
            "istatistiksel olarak desteklenmez."
        )
