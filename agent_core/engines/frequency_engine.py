"""FREQUENCY temporal waveform engine."""

import asyncio
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np

from agent_core.domain.pillar_models import EvidenceStatus, FlowWindow, FrequencyReport, WaveSample

_EPOCH = re.compile(r"^\d{10,13}$")
MIN_VALID_YEAR = 2000
MAX_BUCKETS = 3650


def parse_timestamp(v: Any):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, datetime):
        dt = v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v.astimezone(timezone.utc)
        return dt if dt.year >= MIN_VALID_YEAR else None
    if isinstance(v, (int, float)):
        try:
            fv = float(v)
            if fv <= 0:
                return None
            dt = datetime.fromtimestamp(fv / (1000 if fv > 1e12 else 1), timezone.utc)
            return dt if dt.year >= MIN_VALID_YEAR else None
        except (ValueError, OSError, OverflowError):
            return None
    s = str(v).strip()
    if not s:
        return None
    if _EPOCH.match(s):
        return parse_timestamp(int(s))
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        dt = d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)
        return dt if dt.year >= MIN_VALID_YEAR else None
    except ValueError:
        m = re.search(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d)?(?:Z|[+-]\d\d:?\d\d)?", s)
        return parse_timestamp(m.group(0)) if m else None


def extract_post_series(data):
    return extract_post_series_with_pinned(data)[0]


def extract_post_series_with_pinned(data):
    """Zaman sıralı ``(ts, metin, beğeni, yorum)`` serisi + kronolojiden çıkarılan
    sabitlenmiş gönderi sayısı.

    Sabitleme bilgisi: kazıyıcının açık bayrakları (``pinned_flags`` /
    ``posts_pinned`` [PR #205]) ∪ ızgara-başı aykırı tarih sezgisi.
    """
    from agent_core.services.post_units import explicit_pinned_flags, detect_pinned_indices

    p = data.get("target_profile") or {}
    posts = p.get("posts") or []
    times = p.get("post_times") or []
    meta = p.get("posts_meta") or []
    raw_pinned = explicit_pinned_flags(p) if isinstance(p, dict) else None

    total_len = max(len(posts), len(times), len(meta))
    parsed_times = []
    for i in range(total_len):
        x = posts[i] if i < len(posts) else ""
        m = meta[i] if i < len(meta) and isinstance(meta[i], dict) else {}
        ts = (
            parse_timestamp(times[i] if i < len(times) else None)
            or (parse_timestamp(x.get("created_at") or x.get("timestamp")) if isinstance(x, dict) else None)
            or parse_timestamp(m.get("created_at") or m.get("timestamp"))
        )
        parsed_times.append(ts)

    pinned_indices = detect_pinned_indices(parsed_times, raw_pinned)
    dated_total = sum(1 for ts in parsed_times if ts is not None)
    isolate_pinned = bool(pinned_indices) and (dated_total - len(pinned_indices)) >= 4

    out = []
    excluded = 0
    for i in range(total_len):
        if isolate_pinned and i in pinned_indices:
            excluded += 1
            continue
        ts = parsed_times[i]
        if ts:
            x = posts[i] if i < len(posts) else ""
            text = x if isinstance(x, str) else str(x.get("text") or x.get("caption") or "")
            m = meta[i] if i < len(meta) and isinstance(meta[i], dict) else {}
            out.append(
                (
                    ts,
                    text,
                    float(m.get("like_count") or m.get("likes") or 0),
                    float(m.get("comment_count") or m.get("comments") or 0),
                )
            )
    return sorted(out), excluded


class FrequencyEngine:
    def __init__(self, bucket_hours=24, smooth_window=3, min_samples=4, flow_z=0.75, collapse_z=-0.75):
        self.bucket_hours = max(1, bucket_hours)
        self.smooth_window = max(1, smooth_window)
        self.min_samples = min_samples
        self.flow_z = flow_z
        self.collapse_z = collapse_z

    async def analyze(self, data):
        return await asyncio.to_thread(self._sync, data)

    def _sync(self, data):
        ev = extract_post_series(data)
        if not ev:
            return FrequencyReport(machine_note="FREQUENCY: Zaman damgalı gönderi bulunamadı.")
        platform = str((data.get("target_profile") or {}).get("platform") or "primary")
        refs = [f"post:{platform}:{x[0].isoformat()}" for x in ev]
        if len(ev) < self.min_samples:
            return FrequencyReport(
                status=EvidenceStatus.INSUFFICIENT_DATA,
                evidence_refs=refs[:64],
                machine_note=f"FREQUENCY: {len(ev)} gönderi < min {self.min_samples} — dalga/periyot iddia edilmedi.",
            )
        step = timedelta(hours=self.bucket_hours)
        end_ts = ev[-1][0].replace(minute=0, second=0, microsecond=0)
        start = ev[0][0].replace(minute=0, second=0, microsecond=0)
        max_span = step * (MAX_BUCKETS - 1)
        if end_ts - start > max_span:
            start = end_ts - max_span
            ev = [item for item in ev if item[0] >= start]
            refs = [f"post:{platform}:{x[0].isoformat()}" for x in ev]
            if len(ev) < self.min_samples:
                return FrequencyReport(
                    status=EvidenceStatus.INSUFFICIENT_DATA,
                    evidence_refs=refs[:64],
                    machine_note=f"FREQUENCY: pencere içinde {len(ev)} gönderi < min {self.min_samples}.",
                )
        grids = defaultdict(list)
        for ts, tx, lk, cm in ev:
            grids[start + step * int((ts - start).total_seconds() // step.total_seconds())].append((tx, lk, cm))
        samples = []
        t = start
        max_grid = max(grids)
        while t <= max_grid and len(samples) < MAX_BUCKETS:
            a = grids.get(t, [])
            en = sum(
                1 + 0.65 * np.log1p(len(x)) + 0.35 * np.log1p(max(0, likes) + 2 * max(0, comments))
                for x, likes, comments in a
            )
            samples.append(
                WaveSample(
                    t=t,
                    energy=round(float(en), 4),
                    post_count=len(a),
                    mean_text_len=round(float(np.mean([len(x) for x, _, _ in a])) if a else 0, 2),
                    engagement=sum(likes + 2 * comments for _, likes, comments in a),
                    platform=platform,
                )
            )
            t += step
        if len(samples) < self.min_samples:
            return FrequencyReport(
                samples=samples,
                evidence_refs=refs[:64],
                machine_note=f"FREQUENCY: {len(samples)} kova < min {self.min_samples}.",
            )
        x = np.array([s.energy for s in samples])
        w = min(self.smooth_window, len(x))
        smooth = np.convolve(np.pad(x, (w // 2, w // 2), mode="edge"), np.ones(w) / w, "valid")[: len(x)]
        mu = float(smooth.mean())
        sd = float(smooth.std())
        z = (smooth - mu) / sd if sd > 1e-9 else np.zeros_like(smooth)
        peaks = [
            i
            for i in range(1, len(x) - 1)
            if smooth[i] >= smooth[i - 1] and smooth[i] >= smooth[i + 1] and smooth[i] > mu
        ]
        troughs = [
            i
            for i in range(1, len(x) - 1)
            if smooth[i] <= smooth[i - 1] and smooth[i] <= smooth[i + 1] and smooth[i] < mu
        ]

        def wins(mask, label):
            out = []
            i = 0
            while i < len(samples):
                if not mask[i]:
                    i += 1
                    continue
                j = i + 1
                while j < len(samples) and mask[j]:
                    j += 1
                q = samples[i:j]
                vals = [s.energy for s in q]
                out.append(
                    FlowWindow(
                        start=q[0].t,
                        end=q[-1].t,
                        peak_energy=max(vals),
                        mean_energy=float(np.mean(vals)),
                        sample_count=len(q),
                        label=label,
                    )
                )
                i = j
            return out

        night = sum(ts.hour >= 23 or ts.hour < 5 for ts, *_ in ev) / len(ev)

        # [FAZ B · B6] GERÇEK spektral analiz: sin/cos modeli değil, FFT
        # periodogramı. Yetersiz/sabit seride periyot UYDURULMAZ (alan None).
        from agent_core.engines.spectrum import analyze_spectrum

        spectrum = analyze_spectrum(
            [s.energy for s in samples], bucket_hours=self.bucket_hours
        )

        note = f"FREQUENCY: {len(samples)} kova · μ={mu:.2f} σ={sd:.2f}"
        if spectrum.available:
            note += (
                f" · baskın periyot {spectrum.dominant_period_days:g} gün"
                f" (güç payı {spectrum.periodic_strength:.2f})"
            )
        else:
            note += f" · periyot ölçülemedi ({spectrum.reason})"
            if spectrum.reason == "insignificant_periodicity" and spectrum.machine_note:
                # Ürün açıklaması: kısa seride dürtü ritimi doğrulanamaz
                note += f" · {spectrum.machine_note}"

        return FrequencyReport(
            status=EvidenceStatus.OBSERVED if len(samples) >= 8 else EvidenceStatus.WEAK,
            samples=samples,
            waveform=[round(float(v), 4) for v in smooth],
            timeline=[s.t.isoformat() for s in samples],
            peak_indices=peaks,
            trough_indices=troughs,
            flow_windows=wins(z >= self.flow_z, "flow"),
            friction_collapses=wins(z <= self.collapse_z, "collapse"),
            energy_mean=round(mu, 4),
            energy_std=round(sd, 4),
            night_energy_share=round(night, 4),
            dominant_period_days=spectrum.dominant_period_days,
            periodic_strength=spectrum.periodic_strength,
            dominant_harmonic=spectrum.dominant_harmonic,
            spectral_method=spectrum.method if spectrum.available else "",
            spectral_reason=spectrum.reason,
            spectrum=spectrum.spectrum,
            machine_note=note,
            evidence_refs=refs[:64],
        )
