"""STRATA longitudinal layers and fossil records.

[P2] Honesty fixes over the original first-third / last-third comparison:

* **Three tertiles, nothing dropped** — the series is split with
  ``np.array_split`` into early / middle / late layers that together cover
  every post. The middle layer is reported and a drift is only *significant*
  when it crosses the threshold AND the middle layer does not contradict the
  direction (``monotonic``).
* **Zero-base guard** — ``b / max(a, 1e-6)`` turned an early value of 0 into a
  ratio of ~10⁶. Ratios are now smoothed with a metric-specific floor
  (``(b + f) / (a + f)``); 0→0 is 1.0 and ``base_was_zero`` is flagged.
* **Full Unicode emoji** — ``[😀-🙏]`` only covered the emoticons block
  (no ❤️, 🎭, 🎬, flags, ZWJ families). Emoji clusters are counted over the
  pictographic blocks, with skin tones / variation selectors / ZWJ joins folded
  into one cluster.
* **Sampling power** — pinned posts are curated, out-of-order outliers and are
  excluded from the chronological series. If the captured share of the declared
  post count is low (e.g. 12 / 439) the report is ``LOW_POWER``, never
  ``OBSERVED``.
"""

import asyncio
import re

import numpy as np

from agent_core.domain.evidence_models import SamplingWindow
from agent_core.domain.pillar_models import EvidenceStatus
from agent_core.domain.pillar_wave2_models import FossilRecord, IdentityDrift, StrataReport

from .frequency_engine import extract_post_series
from .void_engine import CATEGORY_LEXICON, _presence_tr

_PICTO = (
    "\U0001F000-\U0001F02F"  # mahjong / domino
    "\U0001F0A0-\U0001F0FF"  # playing cards
    "\U0001F100-\U0001F1FF"  # enclosed alphanumerics (incl. regional indicators)
    "\U0001F200-\U0001F2FF"  # enclosed ideographic
    "\U0001F300-\U0001F5FF"  # misc symbols & pictographs
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F680-\U0001F6FF"  # transport & map
    "\U0001F700-\U0001F77F"  # alchemical
    "\U0001F780-\U0001F7FF"  # geometric shapes ext.
    "\U0001F800-\U0001F8FF"  # supplemental arrows-C
    "\U0001F900-\U0001F9FF"  # supplemental symbols & pictographs
    "\U0001FA00-\U0001FAFF"  # symbols & pictographs ext.-A
    "\u2600-\u27BF"          # misc symbols + dingbats (❤ ☀ ✨ ✈)
    "\u2B00-\u2BFF"          # stars / arrows (⭐ ⬆)
    "\u2300-\u23FF"          # misc technical (⌚ ⏰)
    "\u3030\u303D\u3297\u3299\u00A9\u00AE\u203C\u2049\u2122\u2139\u2194-\u2199\u21A9\u21AA"
)
_MOD = "\uFE0F\uFE0E\U0001F3FB-\U0001F3FF\u20E3"
EMOJI_CLUSTER = re.compile(rf"[{_PICTO}][{_MOD}]*(?:\u200D[{_PICTO}][{_MOD}]*)*")

#: Smoothing floors for the zero-base guard (metric-scale "noise level").
_RATIO_FLOOR = {
    "text_length": 5.0,
    "emoji_density": 0.005,
    "punctuation_intensity": 0.005,
    "engagement_level": 1.0,
}

LOW_POWER_MIN_RATIO = 0.25


def count_emoji(text: str) -> int:
    """Emoji *clusters* (👨‍👩‍👧 = 1, ❤️ = 1, 🇹🇷 = 1 pair of indicators → 1)."""
    clusters = EMOJI_CLUSTER.findall(text or "")
    # Regional indicator pairs (flags) are matched one by one; fold pairs.
    flags = sum(1 for c in clusters if len(c) == 1 and "\U0001F1E6" <= c <= "\U0001F1FF")
    return len(clusters) - flags // 2


def smoothed_ratio(metric: str, a: float, b: float) -> tuple[float, bool]:
    floor = _RATIO_FLOOR.get(metric, 1e-3)
    base_zero = abs(a) < floor * 1e-3
    return float((b + floor) / (a + floor)), base_zero


def _strip_pinned(d):
    """Remove pinned posts (index-aligned) from a copy of the payload."""
    p = dict(d.get("target_profile") or {})
    pinned = p.get("posts_pinned")
    if not isinstance(pinned, list) or not any(x is True for x in pinned):
        return d, 0
    keep = [i for i in range(len(p.get("posts") or [])) if not (i < len(pinned) and pinned[i] is True)]
    for key in ("posts", "post_times", "posts_meta", "post_types", "post_ids", "images", "post_evidence_types"):
        seq = p.get(key)
        if isinstance(seq, list):
            p[key] = [seq[i] for i in keep if i < len(seq)]
    return {**d, "target_profile": p}, sum(1 for x in pinned if x is True)


class StrataEngine:
    def __init__(self, min_posts=6, full_sample_posts=12, extinction_threshold=0.05):
        self.min_posts = min_posts
        self.full_sample_posts = full_sample_posts
        self.extinction_threshold = extinction_threshold

    async def analyze(self, d):
        return await asyncio.to_thread(self._sync, d)

    def _sync(self, d):
        d, pinned_excluded = _strip_pinned(d)
        s = extract_post_series(d)
        tp = d.get("target_profile") or {}
        declared = tp.get("total_posts_declared")
        declared = declared if isinstance(declared, int) and not isinstance(declared, bool) and declared > 0 else None
        window = SamplingWindow.build(
            posts_captured=len(s) + pinned_excluded,
            total_posts_declared=declared,
            timestamps=[x[0] for x in s],
            has_pinned_outlier=pinned_excluded > 0,
        )
        if len(s) < self.min_posts:
            return StrataReport(
                machine_note=f"STRATA: {len(s)} gönderi < min {self.min_posts}.",
                posts_captured=window.posts_captured,
                total_posts_declared=declared,
                coverage_ratio=window.coverage_ratio,
                pinned_excluded=pinned_excluded,
            )
        e, mid, late = (list(part) for part in np.array_split(np.arange(len(s)), 3))
        e, mid, late = [s[i] for i in e], [s[i] for i in mid], [s[i] for i in late]
        dr = []

        def add(name, fn, hi, lo):
            a = float(np.mean([fn(x) for x in e]))
            m = float(np.mean([fn(x) for x in mid]))
            b = float(np.mean([fn(x) for x in late]))
            r, base_zero = smoothed_ratio(name, a, b)
            crosses = r > hi or r < lo
            tol = 0.05 * max(abs(a), abs(b), _RATIO_FLOOR.get(name, 1e-3))
            monotonic = (a - tol <= m <= b + tol) if b >= a else (a + tol >= m >= b - tol)
            dr.append(
                IdentityDrift(
                    metric=name,
                    early_value=a,
                    late_value=b,
                    middle_value=m,
                    drift_ratio=r,
                    monotonic=bool(monotonic),
                    base_was_zero=base_zero,
                    is_significant=bool(crosses and monotonic),
                    observable=f"{name}: {a:.3f}→{m:.3f}→{b:.3f}"
                    + (" (erken taban≈0; oran yumuşatıldı)" if base_zero else "")
                    + ("" if monotonic else " (orta katman yönle çelişiyor)")
                    + ".",
                )
            )

        add("text_length", lambda x: len(x[1]), 1.6, 0.55)
        add("emoji_density", lambda x: count_emoji(x[1]) / max(1, len(x[1])), 2.5, 0.3)
        add("punctuation_intensity", lambda x: (x[1].count("!") + x[1].count("?")) / max(1, len(x[1])), 2, 0.35)
        add("engagement_level", lambda x: x[2] + x[3], 2.5, 0.3)

        ec = " ".join(x[1] for x in e)
        mc = " ".join(x[1] for x in mid)
        lc = " ".join(x[1] for x in late)
        f = []
        for cat, spec in CATEGORY_LEXICON.items():
            ep = _presence_tr(ec, spec["cues"])[0]
            mp = _presence_tr(mc, spec["cues"])[0]
            lp = _presence_tr(lc, spec["cues"])[0]
            if ep > 0.35 and lp < self.extinction_threshold:
                last = max((x[0] for x in s if _presence_tr(x[1], spec["cues"])[0] > 0.1), default=e[-1][0])
                f.append(
                    FossilRecord(
                        topic=cat,
                        last_seen_iso=last.isoformat(),
                        extinction_confidence=min(1, ep * (1 - lp)),
                        early_presence=ep,
                        late_presence=lp,
                        observables=[
                            f"'{cat}' erken katmanda aktif (orta={mp:.2f}), geç katmanda örneklemde görülmedi."
                        ],
                        evidence_refs=[f"fossil:{cat}"],
                    )
                )
        depth = (s[-1][0] - s[0][0]).total_seconds() / 86400
        sig = sum(x.is_significant for x in dr)
        low_sample = len(s) < self.full_sample_posts
        low_coverage = window.coverage_ratio is not None and window.is_low_power(
            min_posts=0, min_ratio=LOW_POWER_MIN_RATIO
        )
        if low_coverage:
            status = EvidenceStatus.LOW_POWER
        elif low_sample:
            status = EvidenceStatus.WEAK
        else:
            status = EvidenceStatus.OBSERVED if f or sig else EvidenceStatus.WEAK
        notes = []
        if low_sample:
            notes.append(f"düşük örneklem ({len(s)}<{self.full_sample_posts})")
        if low_coverage:
            notes.append(
                f"düşük güç: {window.posts_captured}/{declared} gönderi (%{window.coverage_ratio * 100:.1f})"
            )
        if pinned_excluded:
            notes.append(f"{pinned_excluded} sabitlenmiş gönderi kronolojiden çıkarıldı")
        sample_note = "".join(f" · {n}" for n in notes)
        return StrataReport(
            status=status,
            fossils=f,
            drifts=dr,
            archaeological_depth_days=depth,
            early_range=f"{e[0][0].date()}→{e[-1][0].date()}",
            middle_range=f"{mid[0][0].date()}→{mid[-1][0].date()}",
            late_range=f"{late[0][0].date()}→{late[-1][0].date()}",
            posts_captured=window.posts_captured,
            total_posts_declared=declared,
            coverage_ratio=window.coverage_ratio,
            pinned_excluded=pinned_excluded,
            machine_note=f"STRATA: derinlik={depth:.0f}d · {len(f)} fosil · {sig}/{len(dr)} kritik drift{sample_note}",
            evidence_refs=[f"strata:depth_days={depth:.0f}"],
        )
