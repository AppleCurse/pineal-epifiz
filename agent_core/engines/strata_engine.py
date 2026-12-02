"""STRATA longitudinal layers and fossil records — 3-tertile, zero-floor & coverage gated.

PR #204 ve PR #205 dürüstlük düzeltmelerinin birleşimi:

* **Üç katman, hiçbir şey atılmaz** — seri ``np.array_split`` ile erken/orta/geç
  katmanlara bölünür; orta katman raporlanır ve bir kayma yalnız eşiği aşıp
  orta katman yönle ÇELİŞMİYORSA (``monotonic``) anlamlıdır.
* **Sıfır-taban koruması** — oranlar metriğe özgü tabanla yumuşatılır
  (``(b + f) / (a + f)``); 0→0 = 1.0 ve ``base_was_zero`` işaretlenir.
* **Varyans koruması** — mutlak fark hem metrik tabanını hem de havuzlanmış
  standart hatanın 1.5 katını geçmelidir (küçük katmandaki tek aykırı gönderi
  boylamsal kayma sayılmaz).
* **Tam Unicode emoji** — emoji *kümeleri* sayılır (❤️, 🎭, 🇹🇷, ZWJ aileleri,
  ten rengi düzenleyicileri tek küme).
* **Temiz seri** — keşfet etiketleri ayıklanır, sayfalama yinelemeleri atılır,
  sabitlenmiş gönderiler kronolojiden çıkarılır; zaman derinliği 0 ise
  ``INSUFFICIENT_DATA``.
* **Örneklem gücü** — beyan edilen gönderi sayısının küçük bir payı görüldüyse
  (ör. 12/439) rapor ``LOW_POWER``'dır, asla ``OBSERVED`` değil.
"""

import asyncio
import re

import numpy as np

from agent_core.domain.evidence_models import SamplingWindow
from agent_core.domain.pillar_models import EvidenceStatus
from agent_core.domain.pillar_wave2_models import FossilRecord, IdentityDrift, StrataReport
from agent_core.services.post_units import split_caption_and_hashtags

from .frequency_engine import extract_post_series_with_pinned
from .void_engine import CATEGORY_LEXICON, _morphological_presence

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

#: Sıfır-taban koruması için metrik ölçekli "gürültü tabanı".
_RATIO_FLOOR = {
    "text_length": 5.0,
    "emoji_density": 0.005,
    "punctuation_intensity": 0.005,
    "engagement_level": 1.0,
}
#: Anlamlılık için asgari mutlak fark (metrik birimiyle).
_MIN_ABS_DELTA = {
    "text_length": 15.0,
    "emoji_density": 0.015,
    "punctuation_intensity": 0.015,
    "engagement_level": 5.0,
}

LOW_POWER_MIN_RATIO = 0.25


def count_emoji(text: str) -> int:
    """Emoji *kümeleri* (👨‍👩‍👧 = 1, ❤️ = 1, 🇹🇷 = bir çift gösterge → 1)."""
    clusters = EMOJI_CLUSTER.findall(text or "")
    # Bölgesel gösterge çiftleri (bayraklar) tek tek eşleşir; çiftler katlanır.
    flags = sum(1 for c in clusters if len(c) == 1 and "\U0001F1E6" <= c <= "\U0001F1FF")
    return len(clusters) - flags // 2


def smoothed_ratio(metric: str, a: float, b: float) -> tuple[float, bool]:
    floor = _RATIO_FLOOR.get(metric, 1e-3)
    base_zero = abs(a) < floor * 1e-3
    return float((b + floor) / (a + floor)), base_zero


def _safe_num(val) -> float:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    if isinstance(val, str):
        try:
            return float(val.strip())
        except ValueError:
            return 0.0
    return 0.0


def _declared_total(tp) -> int | None:
    for key in ("total_posts_declared", "post_count"):
        value = tp.get(key) if isinstance(tp, dict) else None
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return value
    return None


class StrataEngine:
    def __init__(self, min_posts=6, full_sample_posts=12, extinction_threshold=0.05):
        self.min_posts = min_posts
        self.full_sample_posts = full_sample_posts
        self.extinction_threshold = extinction_threshold

    async def analyze(self, d):
        return await asyncio.to_thread(self._sync, d)

    def _sync(self, d):
        raw_series, pinned_excluded = extract_post_series_with_pinned(d)
        # Keşfet etiketlerini ayıkla, etkileşimi güvenle sayıya çevir ve birebir
        # (zaman, metin) sayfalama yinelemelerini at.
        s = []
        seen_post_keys = set()
        for ts, txt, likes, comments in raw_series:
            clean_body = split_caption_and_hashtags(txt)[0]
            dedup_key = (ts.isoformat(), clean_body.strip())
            if dedup_key in seen_post_keys:
                continue
            seen_post_keys.add(dedup_key)
            s.append((ts, clean_body, _safe_num(likes), _safe_num(comments)))

        tp = (d.get("target_profile") or {}) if isinstance(d, dict) else {}
        declared = _declared_total(tp)
        window = SamplingWindow.build(
            posts_captured=len(s) + pinned_excluded,
            total_posts_declared=declared,
            timestamps=[x[0] for x in s],
            has_pinned_outlier=pinned_excluded > 0,
            pinned_count=pinned_excluded,
        )
        sample_fields = dict(
            posts_captured=window.posts_captured,
            total_posts_declared=declared,
            coverage_ratio=window.coverage_ratio,
            pinned_excluded=pinned_excluded,
        )
        if len(s) < self.min_posts:
            return StrataReport(machine_note=f"STRATA: {len(s)} gönderi < min {self.min_posts}.", **sample_fields)

        depth = (s[-1][0] - s[0][0]).total_seconds() / 86400
        if depth <= 0.0:
            return StrataReport(
                status=EvidenceStatus.INSUFFICIENT_DATA,
                machine_note="STRATA: zaman derinliği 0d — gönderiler aynı zaman noktasında, katman analizi yapılamaz.",
                **sample_fields,
            )

        # Kesişmeyen ve TÜM seriyi kapsayan üç katman (orta katman atılmaz).
        e, mid, late = (list(part) for part in np.array_split(np.arange(len(s)), 3))
        e, mid, late = [s[i] for i in e], [s[i] for i in mid], [s[i] for i in late]
        dr = []

        def add(name, fn, hi, lo):
            ev = [fn(x) for x in e]
            mv = [fn(x) for x in mid]
            lv = [fn(x) for x in late]
            a, m, b = float(np.mean(ev)), float(np.mean(mv)), float(np.mean(lv))
            std_a, std_b = float(np.std(ev)), float(np.std(lv))
            pooled_se = float(np.sqrt(std_a ** 2 / max(len(ev), 1) + std_b ** 2 / max(len(lv), 1)))
            r, base_zero = smoothed_ratio(name, a, b)
            crosses = r > hi or r < lo
            tol = 0.05 * max(abs(a), abs(b), _RATIO_FLOOR.get(name, 1e-3))
            monotonic = (a - tol <= m <= b + tol) if b >= a else (a + tol >= m >= b - tol)
            abs_delta = abs(b - a)
            stable = abs_delta >= _MIN_ABS_DELTA.get(name, 0.0) and abs_delta >= 1.5 * pooled_se
            dr.append(
                IdentityDrift(
                    metric=name,
                    early_value=a,
                    late_value=b,
                    middle_value=m,
                    drift_ratio=r,
                    monotonic=bool(monotonic),
                    base_was_zero=base_zero,
                    is_significant=bool(crosses and monotonic and stable),
                    observable=f"{name}: {a:.3f}(±{std_a:.3f})→{m:.3f}→{b:.3f}(±{std_b:.3f}) · Δ={b - a:+.3f}"
                    + (" (erken taban≈0; oran yumuşatıldı)" if base_zero else "")
                    + ("" if monotonic else " (orta katman yönle çelişiyor)")
                    + ("" if stable or not crosses else " (katman içi varyans/fark eşiği altında)")
                    + ".",
                )
            )

        add("text_length", lambda x: len(x[1]), 1.6, 0.55)
        add("emoji_density", lambda x: count_emoji(x[1]) / max(1, len(x[1])), 2.5, 0.3)
        add("punctuation_intensity", lambda x: (x[1].count("!") + x[1].count("?")) / max(1, len(x[1])), 2.0, 0.35)
        add("engagement_level", lambda x: x[2] + x[3], 2.5, 0.3)

        ec = " ".join(x[1] for x in e)
        mc = " ".join(x[1] for x in mid)
        lc = " ".join(x[1] for x in late)
        f = []
        for cat, spec in CATEGORY_LEXICON.items():
            ep = _morphological_presence(ec, cat, spec["cues"])[0]
            mp = _morphological_presence(mc, cat, spec["cues"])[0] if mc else 0.0
            lp = _morphological_presence(lc, cat, spec["cues"])[0]
            if max(ep, mp) > 0.35 and lp < self.extinction_threshold:
                last = max(
                    (x[0] for x in s if _morphological_presence(x[1], cat, spec["cues"])[0] > 0.1),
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
                            f"'{cat}' erken/orta katmanda aktif (erken={ep:.2f}, orta={mp:.2f}), "
                            "geç katmanda örneklemde görülmedi."
                        ],
                        evidence_refs=[f"fossil:{cat}"],
                    )
                )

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
                f"düşük güç / düşük kapsama: {window.posts_captured}/{declared} gönderi "
                f"(%{window.coverage_ratio * 100:.1f})"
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
            machine_note=f"STRATA: derinlik={depth:.0f}d · 3 katman · {len(f)} fosil · {sig}/{len(dr)} kritik drift{sample_note}",
            evidence_refs=[f"strata:depth_days={depth:.0f}"],
            **sample_fields,
        )
