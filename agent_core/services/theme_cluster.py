"""GÖREV 2.1 — Denetimsiz semantik kumeleme: profil-spesifik temalar.

Statik sozluk YOK, es-anlamli listesi YOK, LLM YOK, rastgelelik YOK.
Yontem (deterministik, saf stdlib):
  1. Her metin -> karakter 3-gram TF vektoru (kucuk harf, bosluk normalize).
  2. Ciftler arasi kosinus benzerligi; esik-ici ciftler birlestirilir
     (union-find; kok secimi index-kucuge, sira bagimsiz ve kararli).
  3. Kume = tema. K SABITI YOKTUR: tema sayisi veriden dogar (1..n).
  4. En buyuk kume payi = tekrar skoru (kompulsif tekrar olcusu);
     tekil kumeler = izole anomali.

THEME_SIM_THRESHOLD v1 sezgiselidir; davranisi testlerle kilitlidir.
Cikti JSON-serializable'dir; exemplar'lar kaynak metinden BIREBIR kesittir
(alinti uydurulmaz, en fazla 120 karakter).
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Dict, List

THEME_SIM_THRESHOLD = 0.30
_NGRAM_N = 3
_EXEMPLAR_LEN = 120


def _normalize(text: str) -> str:
    folded = str(text or "").replace("İ", "i").replace("I", "ı").lower().replace("\u0307", "")
    return " ".join(folded.split())


def _ngrams(text: str, n: int = _NGRAM_N) -> Counter:
    norm = _normalize(text)
    if len(norm) < n:
        return Counter([norm]) if norm else Counter()
    return Counter(norm[i:i + n] for i in range(len(norm) - n + 1))


def _cosine(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(count * b.get(gram, 0) for gram, count in a.items())
    if dot == 0:
        return 0.0
    na = math.sqrt(sum(c * c for c in a.values()))
    nb = math.sqrt(sum(c * c for c in b.values()))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def cluster_texts(texts) -> Dict:
    """Metinleri profil-spesifik temalara kumeler (saf fonksiyon)."""
    clean = [t for t in (texts or []) if isinstance(t, str) and t.strip()]
    n = len(clean)
    base = {
        "method": "char3gram-cosine-unionfind",
        "threshold": THEME_SIM_THRESHOLD,
        "n_texts": n,
        "n_themes": 0,
        "themes": [],
        "repetition_score": 0.0,
        "anomaly_indices": [],
        "isolated_anomaly_count": 0,
    }
    if n == 0:
        return base

    vecs = [_ngrams(t) for t in clean]
    parent = list(range(n))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _union(a: int, b: int) -> None:
        ra, rb = _find(a), _find(b)
        if ra == rb:
            return
        if rb < ra:
            ra, rb = rb, ra
        parent[rb] = ra

    for i in range(n):
        for j in range(i + 1, n):
            if _cosine(vecs[i], vecs[j]) >= THEME_SIM_THRESHOLD:
                _union(i, j)

    groups: Dict[int, List[int]] = {}
    for idx in range(n):
        groups.setdefault(_find(idx), []).append(idx)

    ordered = sorted(groups.values(), key=lambda m: (-len(m), m[0]))
    themes = [
        {
            "id": tid,
            "size": len(members),
            "members": members,
            "exemplar": clean[members[0]][:_EXEMPLAR_LEN],
        }
        for tid, members in enumerate(ordered)
    ]
    # [GENESIS G1.3] Tek metin (n == 1) "grup tekrarı" (birden fazla metin aynı
    # temada) üretmez; ama TEK metnin KENDİ İÇİNDEKİ tekrar ölçülür: tekrar eden
    # (en az 2 kez görünen) sözcüklerin toplam token payı. "mükemmel x8" -> 1.0;
    # "tek bir metin" (hepsi ayrı) -> 0.0.
    if n == 1:
        anomalies: List[int] = []
        words = [w for w in _normalize(clean[0]).split() if w]
        if words:
            freq = Counter(words)
            repeated_tokens = sum(c for w, c in freq.items() if c >= 2)
            rep_score = round(repeated_tokens / len(words), 3)
        else:
            rep_score = 0.0
    else:
        anomalies = sorted(
            idx for members in ordered if len(members) == 1 for idx in members
        )
        rep_score = round(len(ordered[0]) / n, 3)
    base["n_themes"] = len(themes)
    base["themes"] = themes
    base["repetition_score"] = rep_score
    base["anomaly_indices"] = anomalies
    base["isolated_anomaly_count"] = len(anomalies)
    return base
