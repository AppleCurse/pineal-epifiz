"""STRATA longitudinal layers and fossil records — 3-tertile, zero-floor & coverage gated."""

import asyncio
import re

import numpy as np

from agent_core.domain.pillar_models import EvidenceStatus
from agent_core.domain.pillar_wave2_models import FossilRecord, IdentityDrift, StrataReport
from agent_core.services.post_units import split_caption_and_hashtags

from .frequency_engine import extract_post_series
from .void_engine import CATEGORY_LEXICON, _morphological_presence

#: Tam Unicode emoji aralığı (🎭, 🎈, 🗝️, 💫, ❤️, ✨, 🔥, 🤍, 🧿 dahil; dar [😀-🙏] hatası giderildi).
_FULL_EMOJI_RE = re.compile(
    r"[\U0001F300-\U0001FAFF\u2600-\u27BF\u2764\uFE0F]"
)


def _emoji_count(text: str) -> int:
    if not text:
        return 0
    # Variation selector \uFE0F tek başına sayılmasın
    return len([ch for ch in _FULL_EMOJI_RE.findall(text) if ch != "\uFE0F"])


class StrataEngine:
    def __init__(self, min_posts=6, full_sample_posts=12, extinction_threshold=0.05):
        self.min_posts = min_posts
        self.full_sample_posts = full_sample_posts
        self.extinction_threshold = extinction_threshold

    async def analyze(self, d):
        return await asyncio.to_thread(self._sync, d)

    def _sync(self, d):
        raw_series = extract_post_series(d)
        # Strip reach/discover hashtag spam before computing text/emoji/lexical strata
        s = [
            (ts, split_caption_and_hashtags(txt)[0], likes, comments)
            for ts, txt, likes, comments in raw_series
        ]
        if len(s) < self.min_posts:
            return StrataReport(machine_note=f"STRATA: {len(s)} gönderi < min {self.min_posts}.")

        # Full 3-tertile partition (early, middle, late) — middle third is no longer discarded
        n = max(2, len(s) // 3)
        e = s[:n]
        mid = s[n:-n] if len(s) >= 2 * n + 1 else s[n // 2 : len(s) - n // 2]
        late = s[-n:]
        dr = []

        def add(name, a, m_val, b, hi, lo, *, eps_floor: float, min_abs_delta: float):
            # Zero-baseline safe ratio: `(b + eps_floor) / (a + eps_floor)` prevents
            # `b / 1e-6 -> 20000` explosions when early baseline is 0.0.
            r = float((b + eps_floor) / max(a + eps_floor, 1e-6))
            significant = bool(
                abs(b - a) >= min_abs_delta and (r > hi or r < lo)
            )
            dr.append(
                IdentityDrift(
                    metric=name,
                    early_value=float(a),
                    late_value=float(b),
                    drift_ratio=r,
                    is_significant=significant,
                    observable=f"{name}: {a:.3f}→{m_val:.3f}→{b:.3f}.",
                )
            )

        add(
            "text_length",
            np.mean([len(x[1]) for x in e]),
            np.mean([len(x[1]) for x in mid]) if mid else np.mean([len(x[1]) for x in s]),
            np.mean([len(x[1]) for x in late]),
            1.6,
            0.55,
            eps_floor=10.0,
            min_abs_delta=15.0,
        )
        add(
            "emoji_density",
            np.mean([_emoji_count(x[1]) / max(1, len(x[1])) for x in e]),
            np.mean([_emoji_count(x[1]) / max(1, len(x[1])) for x in mid]) if mid else 0.0,
            np.mean([_emoji_count(x[1]) / max(1, len(x[1])) for x in late]),
            2.5,
            0.3,
            eps_floor=0.01,
            min_abs_delta=0.015,
        )
        add(
            "punctuation_intensity",
            np.mean([(x[1].count("!") + x[1].count("?")) / max(1, len(x[1])) for x in e]),
            np.mean([(x[1].count("!") + x[1].count("?")) / max(1, len(x[1])) for x in mid]) if mid else 0.0,
            np.mean([(x[1].count("!") + x[1].count("?")) / max(1, len(x[1])) for x in late]),
            2.0,
            0.35,
            eps_floor=0.01,
            min_abs_delta=0.015,
        )
        add(
            "engagement_level",
            np.mean([x[2] + x[3] for x in e]),
            np.mean([x[2] + x[3] for x in mid]) if mid else 0.0,
            np.mean([x[2] + x[3] for x in late]),
            2.5,
            0.3,
            eps_floor=2.0,
            min_abs_delta=5.0,
        )

        ec = " ".join(x[1] for x in e).lower()
        mc = " ".join(x[1] for x in mid).lower()
        lc = " ".join(x[1] for x in late).lower()
        f = []
        for cat, spec in CATEGORY_LEXICON.items():
            ep, _, _, _ = _morphological_presence(ec, cat, spec["cues"])
            mp, _, _, _ = _morphological_presence(mc, cat, spec["cues"]) if mc else (0.0, 0, [], 0)
            lp, _, _, _ = _morphological_presence(lc, cat, spec["cues"])
            if max(ep, mp) > 0.35 and lp < self.extinction_threshold:
                last = max(
                    (x[0] for x in s if _morphological_presence(x[1].lower(), cat, spec["cues"])[0] > 0.1),
                    default=e[-1][0],
                )
                f.append(
                    FossilRecord(
                        topic=cat,
                        last_seen_iso=last.isoformat(),
                        extinction_confidence=min(1.0, max(ep, mp) * (1.0 - lp)),
                        early_presence=ep,
                        late_presence=lp,
                        observables=[
                            f"'{cat}' erken/orta katmanda aktif (erken={ep:.2f}, orta={mp:.2f}), son katmanda gözlenmedi."
                        ],
                        evidence_refs=[f"fossil:{cat}"],
                    )
                )

        depth = (s[-1][0] - s[0][0]).total_seconds() / 86400
        sig = sum(x.is_significant for x in dr)
        low_sample = len(s) < self.full_sample_posts

        tp = (d.get("target_profile") or {}) if isinstance(d, dict) else {}
        declared_total = tp.get("post_count")
        coverage_ratio = (
            len(s) / declared_total
            if isinstance(declared_total, int) and declared_total > 0
            else None
        )
        low_coverage = bool(
            coverage_ratio is not None and coverage_ratio < 0.15 and len(s) < 24
        )

        if low_sample:
            status = EvidenceStatus.WEAK
        elif low_coverage:
            status = EvidenceStatus.LOW_POWER
        else:
            status = EvidenceStatus.OBSERVED if f or sig else EvidenceStatus.WEAK

        notes = []
        if low_sample:
            notes.append(f"düşük örneklem ({len(s)}<{self.full_sample_posts})")
        if low_coverage and coverage_ratio is not None:
            notes.append(f"düşük kapsama ({len(s)}/{declared_total} = %{coverage_ratio * 100:.1f})")
        sample_note = (" · " + " · ".join(notes)) if notes else ""

        return StrataReport(
            status=status,
            fossils=f,
            drifts=dr,
            layer_count=3,
            archaeological_depth_days=depth,
            early_range=f"{e[0][0].date()}→{e[-1][0].date()}",
            late_range=f"{late[0][0].date()}→{late[-1][0].date()}",
            machine_note=f"STRATA: derinlik={depth:.0f}d · 3 katman · {len(f)} fosil · {sig}/{len(dr)} kritik drift{sample_note}",
            evidence_refs=[f"strata:depth_days={depth:.0f}"],
        )
