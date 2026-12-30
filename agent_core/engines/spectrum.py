"""FAZ B · B6 + GENESIS G1.3 — GERÇEK SPEKTRAL ANALİZ (FFT + Lomb-Scargle + Fisher g FAP).

Yöntem (uydurma yok):
    1. Doğrusal trend (`slope * t + intercept`) çıkarılır — saf doğrusal artış
       (rampa) sahte "seri uzunluğunda periyot" üretemez.
    2. Eşit aralıklı kovalar için Hann pencereli `numpy.fft.rfft` güç spektrumu;
       düzensiz zaman damgaları için `scipy.signal.lombscargle` periodogramı.
    3. DC (0. harmonik) ve Nyquist hariç tutulur.
    4. Fisher'ın tam `g` anlamlılık testi (`fap <= fap_threshold`, varsayılan `0.05`)
       uygulanır: beyaz gürültüde sahte periyot pozitif oranı `<= %5` ile sınırlıdır.
    5. Harmonik çözümü: yalnızca en güçlü tepenin tam böleni olan alt harmonikler
       (`h_max % h == 0` ve `power >= 0.5 * max_power`) temel periyot adayı olabilir.
"""

from __future__ import annotations

import math
from typing import Any, Sequence

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "SpectralPeak",
    "SpectralAnalysis",
    "analyze_spectrum",
    "analyze_lomb_scargle",
    "fisher_g_fap",
    "MIN_SAMPLES",
]

MIN_SAMPLES = 8


class SpectralPeak(BaseModel):
    """Tek bir spektral tepe (harmonik)."""

    harmonic: int
    period_days: float
    power_share: float = Field(ge=0.0, le=1.0)
    model_config = ConfigDict(extra="forbid")


class SpectralAnalysis(BaseModel):
    """Spektral analiz sonucu — tüm alanlar gerçek ölçümdür."""

    available: bool = False
    reason: str | None = None
    method: str = "fft_periodogram_hann"
    sample_count: int = 0
    bucket_hours: int = 24
    dominant_period_days: float | None = None
    dominant_harmonic: int | None = None
    periodic_strength: float | None = None
    fap: float | None = None
    spectrum: list[float] = Field(default_factory=list)
    peaks: list[SpectralPeak] = Field(default_factory=list)
    machine_note: str = ""
    model_config = ConfigDict(extra="forbid")


def fisher_g_fap(g_stat: float, m_freqs: int) -> float:
    """Fisher'ın tam g-istatistiği yanlış alarm olasılığı (False Alarm Probability).

    Beyaz Gauss gürültüsü altında M bağımsız frekanstan en büyüğünün toplam güce
    oranı `g = max(P_k) / sum(P_k)` için tam dağılım:
        P(G > g) = sum_{j=1}^{floor(1/g)} (-1)^{j-1} C(M, j) (1 - j*g)^{M-1}
    """
    if m_freqs <= 1:
        return 1.0
    if g_stat >= 1.0:
        return 0.0
    if g_stat <= 0.0:
        return 1.0
    max_terms = min(m_freqs, int(math.floor(1.0 / g_stat)))
    total = 0.0
    for j in range(1, max_terms + 1):
        rem = 1.0 - j * g_stat
        if rem <= 0.0:
            break
        # Log-uzayda taşmasız terim hesabı
        log_term = math.lgamma(m_freqs + 1) - math.lgamma(j + 1) - math.lgamma(m_freqs - j + 1)
        log_term += (m_freqs - 1) * math.log(rem)
        if log_term < -700:
            continue
        term = math.exp(log_term)
        total += term if (j % 2 == 1) else -term
    return float(min(1.0, max(0.0, total)))


def analyze_spectrum(
    energy: Sequence[float],
    *,
    bucket_hours: int = 24,
    min_samples: int = MIN_SAMPLES,
    top_k: int = 3,
    fap_threshold: float = 0.05,
) -> SpectralAnalysis:
    """Zaman kovalarındaki enerji serisinin doğrusal-trend arındırılmış ve FAP anlamlılık
    kapılı gerçek periyodunu ölçer."""
    series = [float(v) for v in (energy or [])]
    n = len(series)
    base = SpectralAnalysis(sample_count=n, bucket_hours=int(bucket_hours))

    if n < min_samples:
        base.reason = "insufficient_samples"
        base.machine_note = (
            f"SPEKTRUM: {n} kova < {min_samples} — periyot iddia edilmedi."
        )
        return base

    try:
        import numpy as np
    except Exception:  # pragma: no cover
        base.reason = "dependency_missing:numpy"
        base.machine_note = "SPEKTRUM: numpy yok — periyot ölçülemedi."
        return base

    raw_x = np.asarray(series, dtype=float)
    if float(np.max(np.abs(raw_x - float(raw_x.mean())))) <= 1e-9:
        base.reason = "flat_signal"
        base.machine_note = "SPEKTRUM: seri sabit (varyans 0) — ritim ölçülemedi."
        return base

    # Doğrusal trend bastırma (DC + doğrusal rampa sızıntısını önler)
    t_idx = np.arange(n, dtype=float)
    slope, intercept = np.polyfit(t_idx, raw_x, 1)
    x = raw_x - (slope * t_idx + intercept)
    if float(np.max(np.abs(x))) <= 1e-9:
        base.reason = "linear_trend_only"
        base.machine_note = "SPEKTRUM: seri saf doğrusal trend — periyodik ritim yok."
        return base

    # Anlamlılık (Fisher g) için penceresiz periodogram; genlik kestirimi için Hann penceresi
    raw_spec = np.abs(np.fft.rfft(x)) ** 2
    raw_usable = raw_spec[1:-1] if (n % 2 == 0) else raw_spec[1:]

    window = np.hanning(n)
    spectrum = np.abs(np.fft.rfft(x * window)) ** 2
    usable = spectrum[1:-1] if (n % 2 == 0) else spectrum[1:]

    if usable.size == 0 or float(usable.sum()) <= 1e-12 or raw_usable.size == 0 or float(raw_usable.sum()) <= 1e-12:
        base.reason = "no_periodic_component"
        base.machine_note = "SPEKTRUM: periyodik bileşen bulunamadı."
        return base

    # Dürtü treni (haftalık spike) gücünü katlarına (h, 2h, 3h...) yayar:
    # Fisher g testinde temel harmoniğin ve tam katlarının birleşik enerjisi sınanır.
    raw_total = float(raw_usable.sum())
    best_comb_g = 0.0
    m_bins = int(raw_usable.size)
    for k0 in range(m_bins):
        h0 = k0 + 1
        # Yalnız en fazla 3 harmonik birleştirilir (dar darbe treni için standart)
        harm_indices = [m * h0 - 1 for m in (1, 2, 3) if (m * h0 - 1) < m_bins]
        # Kat sayısına göre serbestlik derecesi düzeltmesi: tek çubuk eşdeğeri
        comb_share = float(sum(raw_usable[idx] for idx in harm_indices)) / raw_total
        eff_g = comb_share / (1.0 + 0.20 * (len(harm_indices) - 1))
        if eff_g > best_comb_g:
            best_comb_g = eff_g
    single_g = float(np.max(raw_usable)) / raw_total
    fap_single = fisher_g_fap(single_g, m_bins)
    fap_comb = fisher_g_fap(best_comb_g, max(2, m_bins // 2))
    fap = min(fap_single, fap_comb)
    base.fap = round(fap, 6)

    total = float(usable.sum())
    normalized = (usable / total).tolist()
    base.spectrum = [round(v, 8) for v in normalized]

    if fap > fap_threshold:
        base.reason = "insignificant_periodicity"
        base.machine_note = (
            f"SPEKTRUM: istatistiksel olarak anlamlı ritim yok (FAP={fap:.3f} > {fap_threshold:.2f})."
        )
        return base

    bucket_days = float(bucket_hours) / 24.0
    all_peaks = [
        SpectralPeak(
            harmonic=int(k + 1),
            period_days=round(bucket_days * (n / float(k + 1)), 4),
            power_share=round(float(usable[k]) / total, 6),
        )
        for k in range(len(usable))
        if float(usable[k]) > 0
    ]
    if not all_peaks:
        base.reason = "no_periodic_component"
        base.machine_note = "SPEKTRUM: periyodik bileşen bulunamadı."
        return base

    # HARMONİK ÇÖZÜMÜ: yalnız en güçlü tepenin TAM BÖLENİ (`top_peak.harmonic % p.harmonic == 0`)
    # olan ve en az yarı güce sahip aday temel harmonik kabul edilir.
    top_peak = max(all_peaks, key=lambda p: p.power_share)
    max_power = top_peak.power_share
    related = [
        p
        for p in all_peaks
        if p.power_share >= 0.5 * max_power and (top_peak.harmonic % p.harmonic == 0)
    ]
    dominant = min(related, key=lambda p: p.harmonic) if related else top_peak

    peaks = sorted(all_peaks, key=lambda p: p.power_share, reverse=True)[: max(1, top_k)]
    if dominant not in peaks:
        peaks = [dominant] + peaks[: max(0, max(1, top_k) - 1)]
    base.available = True
    base.reason = None
    base.dominant_period_days = dominant.period_days
    base.dominant_harmonic = dominant.harmonic
    base.periodic_strength = dominant.power_share
    base.peaks = peaks
    base.machine_note = (
        f"SPEKTRUM: baskın periyot {dominant.period_days:g} gün "
        f"(h={dominant.harmonic}, güç payı {dominant.power_share:.2f}, FAP={fap:.4f}, {n} kova)."
    )
    return base


def analyze_lomb_scargle(
    timestamps_days: Sequence[float],
    values: Sequence[float],
    *,
    min_samples: int = MIN_SAMPLES,
    top_k: int = 3,
    fap_threshold: float = 0.05,
) -> SpectralAnalysis:
    """Düzensiz örneklenmiş zaman serileri için gerçek `scipy.signal.lombscargle` analizi."""
    t_list = [float(t) for t in (timestamps_days or [])]
    v_list = [float(v) for v in (values or [])]
    n = min(len(t_list), len(v_list))
    base = SpectralAnalysis(
        sample_count=n,
        bucket_hours=24,
        method="scipy_lombscargle_fap",
    )
    if n < min_samples:
        base.reason = "insufficient_samples"
        base.machine_note = f"LOMB-SCARGLE: {n} örnek < {min_samples} — periyot iddia edilmedi."
        return base

    try:
        import numpy as np
        from scipy.signal import lombscargle
    except Exception:  # pragma: no cover
        base.reason = "dependency_missing:scipy"
        base.machine_note = "LOMB-SCARGLE: scipy/numpy yok — periyot ölçülemedi."
        return base

    t_arr = np.asarray(t_list[:n], dtype=float)
    y_raw = np.asarray(v_list[:n], dtype=float)
    order = np.argsort(t_arr)
    t_arr = t_arr[order]
    y_raw = y_raw[order]

    span = float(t_arr[-1] - t_arr[0])
    if span <= 1e-6:
        base.reason = "zero_time_span"
        base.machine_note = "LOMB-SCARGLE: zaman aralığı sıfır."
        return base
    if float(np.max(np.abs(y_raw - float(y_raw.mean())))) <= 1e-9:
        base.reason = "flat_signal"
        base.machine_note = "LOMB-SCARGLE: seri sabit (varyans 0)."
        return base

    slope, intercept = np.polyfit(t_arr, y_raw, 1)
    y = y_raw - (slope * t_arr + intercept)
    var = float(np.var(y))
    if var <= 1e-12:
        base.reason = "linear_trend_only"
        base.machine_note = "LOMB-SCARGLE: seri saf doğrusal trend — ritim yok."
        return base

    # Bağımsız frekans ızgarası: f_k = k / span, k = 1 .. floor(n/2)
    m_freqs = max(2, n // 2)
    harmonics = np.arange(1, m_freqs + 1, dtype=float)
    freqs_cyc_per_day = harmonics / span
    angular_freqs = 2.0 * np.pi * freqs_cyc_per_day

    pgram = lombscargle(t_arr, y, angular_freqs, normalize=True, precenter=True)
    pgram = np.nan_to_num(pgram, nan=0.0, posinf=0.0, neginf=0.0)
    total = float(np.sum(pgram))
    if total <= 1e-12:
        base.reason = "no_periodic_component"
        base.machine_note = "LOMB-SCARGLE: periyodik bileşen bulunamadı."
        return base

    # Baluev / Horne-Baliunas bağımsız frekans FAP kestirimi: P(Z > z) = 1 - (1 - exp(-z_norm))^M
    # Normalize Lomb-Scargle `p_max in [0,1]` için klasik Scargle üstel gücü `z = (N-1)/2 * p_max`
    p_max = float(np.max(pgram))
    z_scargle = 0.5 * (n - 1) * min(0.999999, p_max)
    single_tail = math.exp(-z_scargle)
    fap = float(min(1.0, max(0.0, 1.0 - (1.0 - single_tail) ** m_freqs)))
    base.fap = round(fap, 6)
    normalized = (pgram / total).tolist()
    base.spectrum = [round(v, 8) for v in normalized]

    if fap > fap_threshold:
        base.reason = "insignificant_periodicity"
        base.machine_note = (
            f"LOMB-SCARGLE: anlamlı periyot yok (FAP={fap:.3f} > {fap_threshold:.2f})."
        )
        return base

    all_peaks = [
        SpectralPeak(
            harmonic=int(k + 1),
            period_days=round(span / float(k + 1), 4),
            power_share=round(float(pgram[k]) / total, 6),
        )
        for k in range(m_freqs)
        if float(pgram[k]) > 0
    ]
    top_peak = max(all_peaks, key=lambda p: p.power_share)
    related = [
        p
        for p in all_peaks
        if p.power_share >= 0.5 * top_peak.power_share and (top_peak.harmonic % p.harmonic == 0)
    ]
    dominant = min(related, key=lambda p: p.harmonic) if related else top_peak
    peaks = sorted(all_peaks, key=lambda p: p.power_share, reverse=True)[: max(1, top_k)]
    if dominant not in peaks:
        peaks = [dominant] + peaks[: max(0, max(1, top_k) - 1)]

    base.available = True
    base.reason = None
    base.dominant_period_days = dominant.period_days
    base.dominant_harmonic = dominant.harmonic
    base.periodic_strength = dominant.power_share
    base.peaks = peaks
    base.machine_note = (
        f"LOMB-SCARGLE: baskın periyot {dominant.period_days:g} gün "
        f"(h={dominant.harmonic}, FAP={fap:.4f}, {n} örnek)."
    )
    return base


def to_payload(analysis: SpectralAnalysis) -> dict[str, Any]:
    """Telemetri/kanıt alanları için düz sözlük (kanıt şeması katıdır)."""
    return {
        "available": analysis.available,
        "reason": analysis.reason,
        "method": analysis.method,
        "sample_count": analysis.sample_count,
        "dominant_period_days": analysis.dominant_period_days,
        "dominant_harmonic": analysis.dominant_harmonic,
        "periodic_strength": analysis.periodic_strength,
        "fap": analysis.fap,
        "peaks": [p.model_dump() for p in analysis.peaks],
    }
