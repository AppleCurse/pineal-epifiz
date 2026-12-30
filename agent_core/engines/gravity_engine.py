"""GRAVITY narrative attractor engine (engagement + text-density modes)."""

import asyncio
import re
from collections import defaultdict

import numpy as np

from agent_core.domain.pillar_models import EvidenceStatus
from agent_core.domain.pillar_wave2_models import GravityReport, GravityWell
from agent_core.engines.void_engine import _tr_norm

STOPS = {"ve", "bir", "bu", "ile", "için", "çok", "the", "and", "that", "from", "olan", "daha"}


class GravityEngine:
    def __init__(self, min_word_len=4, min_recurrence=3, black_hole_pull=2, max_wells=12):
        self.min_word_len = min_word_len
        self.min_recurrence = min_recurrence
        self.black_hole_pull = black_hole_pull
        self.max_wells = max_wells

    async def analyze(self, d):
        return await asyncio.to_thread(self._sync, d)

    def _sync(self, d):
        p = d.get("target_profile") or {}
        posts = p.get("posts") or []
        meta = p.get("posts_meta") or []
        if len(posts) < 3:
            return GravityReport(machine_note="GRAVITY: Yetersiz gönderi (< 3).")

        has_engagement_meta = len(meta) >= 3
        n = min(len(posts), len(meta)) if has_engagement_meta else len(posts)
        bucket = defaultdict(list)
        likes = []
        for i in range(n):
            x = posts[i]
            t = x if isinstance(x, str) else str(x.get("text") or x.get("caption") or "")
            m = meta[i] if (has_engagement_meta and i < len(meta) and isinstance(meta[i], dict)) else (x if isinstance(x, dict) else {})
            lk = float(m.get("like_count") or m.get("likes") or 0)
            likes.append(lk)
            norm_t = _tr_norm(t)
            for w in sorted(set(re.findall(rf"\b\w{{{self.min_word_len},}}\b", norm_t)) - STOPS):
                bucket[w].append(lk)

        positive_likes = [lk for lk in likes if lk > 0]
        text_density_mode = len(positive_likes) == 0
        if not text_density_mode:
            # Medyan taban: tek bir viral aykırı gönderinin tüm çekim kuyularını bastırmasını önler
            med_likes = float(np.median(likes))
            baseline_pull = med_likes if med_likes > 0 else (float(np.mean(likes)) or 1.0)
        else:
            baseline_pull = 1.0

        wells = []
        mean_recurrence = (
            float(np.mean([len(v) for v in bucket.values()])) if bucket else 1.0
        ) or 1.0
        for word, a in sorted(bucket.items()):
            if len(a) < self.min_recurrence:
                continue
            mass = len(a) / n
            if text_density_mode:
                pull = round(float(len(a)) / mean_recurrence, 4)
                density = round(float(mass), 4)
            else:
                pull = float(np.median(a)) / baseline_pull
                if pull <= 0:
                    pull = float(np.mean(a)) / baseline_pull
                density = float(np.std(a))
            if mass < 0.08 and pull < 1.3:
                continue
            wells.append(
                GravityWell(
                    anchor=word,
                    mass=mass,
                    density=density,
                    pull=pull,
                    recurrence=len(a),
                    is_black_hole=pull >= self.black_hole_pull and mass >= 0.05,
                    observables=[
                        f"'{word}': {len(a)} geçiş, pull=×{pull:.2f}"
                        + (" (metin yoğunluğu modu)." if text_density_mode else ".")
                    ],
                    evidence_refs=[f"gravity:{word}:n={len(a)}"],
                )
            )
        wells.sort(key=lambda x: (-x.pull, -x.mass, x.anchor))
        wells = wells[: self.max_wells]
        dom = wells[0].anchor if wells else None
        mode_tag = " [text-density]" if text_density_mode else ""
        return GravityReport(
            status=EvidenceStatus.OBSERVED if wells else EvidenceStatus.WEAK,
            wells=wells,
            dominant_attractor=dom,
            total_anchors_scanned=len(bucket),
            machine_note=f"GRAVITY{mode_tag}: {len(wells)}/{len(bucket)} kuyu · dominant={dom or '—'}",
            evidence_refs=[f"gravity:total_anchors={len(bucket)}"],
        )
