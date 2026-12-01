"""VOID negative-space engine.

[P2] Two honesty fixes:

* **Turkish morphology** — cue matching was whole-token only, so ``ailemle``,
  ``kariyerim``, ``sevgilim``, ``sağlığım`` never counted as the family/career/
  romance/health topic and the engine reported a *void* where the target
  actually talked about it. :func:`_presence_tr` accepts a cue stem followed by
  a closed chain of Turkish suffixes (with final-consonant softening:
  ``sağlık → sağlığım``). Cues shorter than 4 letters stay exact-match
  (``din`` must not match ``dinle``).
* **Negation** — ``sevgilim yok`` / ``ailem değil`` / ``ailesiz`` still put the
  topic in discourse but do not affirm it; such hits count at half weight and
  are reported separately.
* **Status** — a topic missing from the corpus is ``NOT_OBSERVED_IN_SAMPLE``,
  never ``OBSERVED``: absence from a scraped sample is not an observed fact
  about the person's life.
"""

import asyncio
import re
import unicodedata

import numpy as np

from agent_core.domain.pillar_models import AbsenceHypothesis, EvidenceStatus, VoidReport, VoidSignal

CATEGORY_LEXICON = {
    "politics": {"cues": {"siyaset", "seçim", "politics", "vote"}, "baseline": 0.18},
    "religion": {"cues": {"inanç", "dua", "faith", "din"}, "baseline": 0.12},
    "family": {"cues": {"aile", "family", "annem", "babam"}, "baseline": 0.22},
    "romance": {"cues": {"aşk", "sevgili", "dating"}, "baseline": 0.15},
    "career": {"cues": {"kariyer", "job", "ofis", "iş"}, "baseline": 0.28},
    "money": {"cues": {"para", "money", "yatırım"}, "baseline": 0.16},
    "health": {"cues": {"sağlık", "health", "spor", "uyku"}, "baseline": 0.2},
    "art_creation": {"cues": {"sanat", "müzik", "tasarım", "fotoğraf", "art"}, "baseline": 0.25},
    "travel": {"cues": {"seyahat", "travel", "tatil"}, "baseline": 0.18},
    "conflict": {"cues": {"kavga", "fight", "tartışma"}, "baseline": 0.1},
}


def _presence(corpus, cues):
    # `cues` bir küme: yineleme sırası hash tohumuna bağlıdır. Sıralı liste
    # deterministik çıktı garantisi verir (7 motor deterministik diye beyan
    # ediliyor; [RÖNTGEN 2026-09-23]).
    counts = {c: len(re.findall(rf"(?<!\w){re.escape(c)}(?!\w)", corpus, flags=re.IGNORECASE)) for c in cues}
    hits = sorted(c for c, count in counts.items() if count)
    n = sum(counts[c] for c in hits)
    return float(1 - np.exp(-0.45 * n)), n, hits[:8]


_V = "[aeıioöuü]"
_H = "[ıiuü]"  # dar ünlüler (4'lü uyum)
_TR_SUFFIX = (
    "(?:"
    + "|".join([
        "l[ae]r",                                   # çoğul
        f"{_H}?m{_H}z", f"{_H}?n{_H}z",             # -ımız, -ınız
        f"{_H}?m", f"{_H}?n", f"s?{_H}",            # -ım, -ın, -(s)ı
        f"[yn]?{_H}", "[yn]?[ae]",                  # belirtme / yönelme
        "n?[dt][ae]n", "n?[dt][ae]", f"n?{_H}n",    # ayrılma, bulunma, ilgi
        "y?l[ae]", "k[ıi]",                         # vasıta, -ki
        f"s{_H}z",                                  # yokluk (-sız)
        f"l{_H}[kğ]", f"l{_H}",                     # -lık/-lığ, -lı
        f"[cç]{_H}",                                # -cı (meslek)
        f"[dt]{_H}r", f"y?d{_H}", f"y?{_H}m",      # ek-fiil
    ])
    + ")"
)
_SUFFIX_CHAIN = re.compile(rf"^(?:{_TR_SUFFIX}){{1,4}}$")
_PRIVATIVE = re.compile(rf"s{_H}z")
_NEGATORS = frozenset({
    "yok", "yoktur", "yoktu", "değil", "değilim", "değilsin", "değiliz", "değildir",
    "değildi", "olmadı", "olmaz", "olmayan", "istemiyorum",
})
_SOFTEN = {"k": "ğ", "p": "b", "t": "d", "ç": "c"}
_MIN_STEM = 4


def _tr_norm(text):
    """Türkçe küçük harf + NFC (``İ``→``i``, ``I``→``ı``; birleşik nokta düşer)."""
    value = str(text or "").replace("İ", "i").replace("I", "ı")
    value = unicodedata.normalize("NFC", value.lower()).replace("\u0307", "")
    return value


def _stems(cue):
    cue = _tr_norm(cue)
    stems = {cue}
    if cue and cue[-1] in _SOFTEN:
        stems.add(cue[:-1] + _SOFTEN[cue[-1]])
    return stems


def _token_match(token, cue):
    """(eşleşti mi, yokluk eki mi). Kısa ipuçları yalnız tam eşleşir."""
    if token == cue:
        return True, False
    if len(cue) < _MIN_STEM:
        return False, False
    for stem in _stems(cue):
        if token.startswith(stem) and len(token) > len(stem):
            rest = token[len(stem):]
            if stem != cue and not re.match(_V, rest):
                continue  # yumuşama yalnız ünlüyle başlayan ekten önce
            if _SUFFIX_CHAIN.match(rest):
                return True, bool(_PRIVATIVE.search(rest))
    return False, False


def _presence_tr(corpus, cues):
    """Türkçe ek- ve olumsuzluk-duyarlı varlık ölçüsü.

    Dönüş: ``(skor, etkin_sayı, isabetler, olumsuz_sayı)``. Olumsuz isabet
    (``sevgilim yok``, ``ailesiz``) yarım ağırlıkla sayılır. Kısa ipuçları
    (``din``, ``iş``) için kelime-sınırlı :func:`_presence` kullanılır.
    """
    text = _tr_norm(corpus)
    tokens = re.findall(r"[^\W\d_]+", text)
    short = {c for c in cues if len(_tr_norm(c)) < _MIN_STEM}
    long_cues = sorted(_tr_norm(c) for c in cues if c not in short)
    positive = 0
    negated = 0
    hits = set()
    for i, tok in enumerate(tokens):
        for cue in long_cues:
            matched, privative = _token_match(tok, cue)
            if not matched:
                continue
            window = tokens[i + 1:i + 3]
            if privative or any(w in _NEGATORS for w in window):
                negated += 1
            else:
                positive += 1
            hits.add(cue)
            break
    if short:
        _, n_short, short_hits = _presence(text, short)
        positive += n_short
        hits.update(short_hits)
    effective = positive + 0.5 * negated
    return float(1 - np.exp(-0.45 * effective)), effective, sorted(hits)[:8], negated


class VoidEngine:
    def __init__(self, min_tokens=40, void_threshold=0.22, strong_void=0.4, interest_boost=0.2):
        self.min_tokens = min_tokens
        self.void_threshold = void_threshold
        self.strong_void = strong_void
        self.interest_boost = interest_boost

    async def analyze(self, d):
        return await asyncio.to_thread(self._sync, d)

    def _sync(self, d):
        p = d.get("target_profile") or {}
        corpus = " ".join(
            [str(p.get("bio") or "")]
            + [x if isinstance(x, str) else str(x.get("text") or x.get("caption") or "") for x in p.get("posts") or []]
        ).lower()
        tokens = re.findall(r"[^\W\d_]+", corpus)
        if len(tokens) < self.min_tokens:
            return VoidReport(machine_note=f"VOID: {len(tokens)} token < min {self.min_tokens}.")
        interests = {str(x).lower() for x in p.get("interests") or p.get("following_topics") or []}
        out = []
        for cat, spec in CATEGORY_LEXICON.items():
            interest = cat in interests or any(any(c in it for c in spec["cues"]) for it in interests)
            expected = min(1, spec["baseline"] + (self.interest_boost if interest else 0))
            actual, n, hits, negated = _presence_tr(corpus, spec["cues"])
            delta = expected - actual
            score = float(np.clip(delta / max(expected, 1e-6), 0, 1)) if delta > 0 else 0
            if score < 0.12:
                continue
            # [P2] Güçlü boşluk "gözlendi" değil, "örneklemde görülmedi"dir.
            status = (
                EvidenceStatus.NOT_OBSERVED_IN_SAMPLE
                if score >= self.strong_void and (interest or expected >= 0.2)
                else EvidenceStatus.WEAK
                if score >= self.void_threshold
                else EvidenceStatus.INCONCLUSIVE
            )
            hy = (
                [AbsenceHypothesis.AUDIENCE_FILTER, AbsenceHypothesis.ROLE_BOUNDARY]
                if interest
                else [AbsenceHypothesis.DISINTEREST, AbsenceHypothesis.UNKNOWN]
            )
            out.append(
                VoidSignal(
                    topic=cat,
                    category=cat,
                    expected_presence=expected,
                    actual_presence=actual,
                    absence_delta=delta,
                    absence_score=score,
                    status=status,
                    hypotheses=hy,
                    observables=[
                        f"Kategori '{cat}': beklenen≈{expected:.2f}, gözlenen≈{actual:.2f}.",
                        f"Cue hit={n:g}" + (f" (olumsuz anılma={negated})." if negated else "."),
                        "Örneklemde görülmemesi hedefin hayatında yokluğu anlamına gelmez.",
                    ],
                    evidence_refs=[f"void:{cat}:hits={n:g}"],
                )
            )
        out.sort(key=lambda x: -x.absence_score)
        top = [x.topic for x in out[:5] if x.absence_score >= self.void_threshold]
        idx = float(np.mean([x.absence_score for x in out])) if out else 0
        return VoidReport(
            status=EvidenceStatus.NOT_OBSERVED_IN_SAMPLE
            if any(x.status == EvidenceStatus.NOT_OBSERVED_IN_SAMPLE for x in out)
            else EvidenceStatus.WEAK
            if out
            else EvidenceStatus.INCONCLUSIVE,
            signals=out,
            top_voids=top,
            global_absence_index=idx,
            covered_categories=list(CATEGORY_LEXICON),
            machine_note=f"VOID: {len(out)} sinyal · idx={idx:.2f} · top={','.join(top) or '—'}",
            evidence_refs=[f"corpus_tokens:{len(tokens)}"],
        )
