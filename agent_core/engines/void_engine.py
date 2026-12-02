"""VOID negative-space engine — Turkish agglutinative morphology & negation aware."""

import asyncio
import re
import unicodedata

import numpy as np

from agent_core.domain.pillar_models import (
    AbsenceHypothesis,
    EvidenceStatus,
    VoidReport,
    VoidSignal,
)
from agent_core.services.post_units import split_caption_and_hashtags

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

#: Türkçe sondan eklemeli kök önekleri (örn. aile -> ailem, ailemle, ailemizde;
#: sevgili -> sevgilim, sevgilimle; kariyer -> kariyerim, kariyerimde).
#: Kısa kökler ('iş', 'din') yalancı eşleşme üretmemesi için tam çekim listesiyle tutulur.
_TURKISH_STEM_PREFIXES = {
    "politics": ("siyaset", "siyasi", "seçim", "secim", "meclis", "demokrasi"),
    "religion": ("inanç", "inanc", "dua", "ibadet", "şükür", "sukur", "dini"),
    "family": ("aile", "anne", "baba", "kardeş", "kardes", "oğul", "oglum", "kızım", "kizim", "evlat"),
    "romance": ("aşk", "askim", "sevgili", "nişanlı", "nisanli", "evlilik", "eşim", "esim"),
    "career": (
        "kariyer", "ofis", "meslek", "proje", "sahne", "çekim", "cekim",
        "tiyatro", "oyuncu", "toplantı", "toplanti",
    ),
    "money": ("para", "yatırım", "yatirim", "finans", "ekonomi", "maaş", "maas", "kazanç"),
    "health": ("sağlık", "saglik", "spor", "antrenman", "uyku", "terapi", "koşu", "kosu", "egzersiz"),
    "art_creation": (
        "sanat", "müzik", "muzik", "tasarım", "tasarim", "fotoğraf", "fotograf",
        "resim", "sergi", "sinema", "edebiyat", "şiir",
    ),
    "travel": ("seyahat", "tatil", "yolculuk", "gezi", "havaliman", "uçuş", "ucus"),
    "conflict": ("kavga", "tartışma", "tartisma", "itiraz", "öfke", "ofke", "çatışma"),
}

_SHORT_INFLECTED_EXACT = {
    "career": frozenset({
        "iş", "işim", "işimde", "işimiz", "işler", "işten", "işe", "işte", "set", "sette",
    }),
    "religion": frozenset({"din", "dinim", "dinde"}),
}

_NEGATION_MARKERS = frozenset({
    "yok", "değil", "degil", "konuşmam", "konusmam", "girmem",
    "sevmem", "ilgilenmem", "istemiyorum", "uzak", "asla",
})


def _presence(corpus, cues):
    """Exact token-boundary presence matcher (preserved deterministic contract)."""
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
#: [PR #205] Olumsuzluk işaretleri (PR #204 kümesi ∪ PR #205 kümesi).
_NEGATORS = _NEGATION_MARKERS | frozenset({
    "yoktur", "yoktu", "değilim", "değilsin", "değiliz", "değildir",
    "değildi", "olmadı", "olmaz", "olmayan",
})
_SOFTEN = {"k": "ğ", "p": "b", "t": "d", "ç": "c"}
_MIN_STEM = 4
_NEGATION_WINDOW = 3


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
    """(eşleşti mi, yokluk eki mi). Kısa ipuçları yalnız tam eşleşir.

    Kök + kapalı Türkçe ek zinciri (en çok 4 ek, ünsüz yumuşaması dahil:
    ``sağlık → sağlığım``) kabul edilir; ``para → paralel`` gibi sahte kökler
    ek zinciri tutmadığı için reddedilir.
    """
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


def _morphological_presence(corpus: str, category: str | None, cues: set[str]) -> tuple[float, float, list[str], int]:
    """Türkçe ek-, kök- ve olumsuzluk-duyarlı konu varlığı.

    Dönüş: ``(skor, etkin_sayı, isabetler, olumsuz_sayı)``.

    * Tam eşleşme: ipuçları + kısa çekimli tam biçimler (``işimde``, ``sette``).
    * Kök eşleşmesi: ipuçları ve kategori kök listesi, YALNIZ geçerli bir
      Türkçe ek zinciriyle (:func:`_token_match`); kısa kökler (<4) tam eşleşir.
    * Olumsuzluk: sonraki ``_NEGATION_WINDOW`` kelimede olumsuzlayıcı ya da
      yokluk eki (``-sız``) → isabet konuşulmuş ama onaylanmamıştır ve YARIM
      ağırlıkla sayılır.
    """
    words = re.findall(r"[^\W\d_]+", _tr_norm(corpus), flags=re.UNICODE)
    if not words:
        return 0.0, 0.0, [], 0

    exact_cues = {_tr_norm(c) for c in cues} | {
        _tr_norm(c) for c in _SHORT_INFLECTED_EXACT.get(category or "", ())
    }
    stems = sorted(
        {c for c in exact_cues if len(c) >= _MIN_STEM}
        | {_tr_norm(pref) for pref in _TURKISH_STEM_PREFIXES.get(category or "", ())}
    )

    hit_counts: dict[str, int] = {}
    positive = 0
    negated_hits = 0
    for idx, word in enumerate(words):
        matched_key = None
        privative = False
        if word in exact_cues:
            matched_key = word
        else:
            for stem in stems:
                ok, priv = _token_match(word, stem)
                if ok:
                    matched_key, privative = stem, priv
                    break
        if matched_key is None:
            continue
        window_after = words[idx + 1 : idx + 1 + _NEGATION_WINDOW]
        if privative or any(w in _NEGATORS for w in window_after):
            negated_hits += 1
        else:
            positive += 1
        hit_counts[matched_key] = hit_counts.get(matched_key, 0) + 1

    effective = positive + 0.5 * negated_hits
    hits = sorted(hit_counts)
    return float(1 - np.exp(-0.45 * effective)), effective, hits[:8], negated_hits


def _presence_tr(corpus, cues):
    """Kategori kökleri olmadan, yalnız ipuçlarıyla :func:`_morphological_presence`."""
    return _morphological_presence(corpus, None, cues)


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
        cleaned_posts = []
        for x in p.get("posts") or []:
            raw = x if isinstance(x, str) else str(x.get("text") or x.get("caption") or "")
            clean_body, _, _, _ = split_caption_and_hashtags(raw)
            cleaned_posts.append(clean_body)

        corpus = " ".join([str(p.get("bio") or ""), *cleaned_posts]).lower()
        tokens = re.findall(r"[^\W\d_]+", corpus, flags=re.UNICODE)
        if len(tokens) < self.min_tokens:
            return VoidReport(machine_note=f"VOID: {len(tokens)} token < min {self.min_tokens}.")

        interests = {str(x).lower() for x in p.get("interests") or p.get("following_topics") or []}
        declared_role = str(
            p.get("category") or p.get("category_name") or p.get("business_category_name") or ""
        ).strip().lower()
        id_ctx = d.get("identity_context") if isinstance(d, dict) else None
        has_anchored_role = bool(
            (declared_role and declared_role not in {"none", "null", "unknown"})
            or (
                isinstance(id_ctx, dict)
                and int(id_ctx.get("independent_source_count") or 0) >= 1
            )
        )
        private_sphere_cats = frozenset({
            "romance",
            "family",
            "health",
            "money",
            "religion",
            "politics",
            "conflict",
        })

        observed_cats: list[str] = []
        not_observed_cats: list[str] = []
        out = []
        for cat, spec in CATEGORY_LEXICON.items():
            interest = cat in interests or any(any(c in it for c in spec["cues"]) for it in interests)
            expected = min(1.0, spec["baseline"] + (self.interest_boost if interest else 0.0))
            actual, n, hits, neg_n = _morphological_presence(corpus, cat, spec["cues"])
            if n > 0 and actual > 0.0:
                observed_cats.append(cat)
            else:
                not_observed_cats.append(cat)
            delta = expected - actual
            score = float(np.clip(delta / max(expected, 1e-6), 0.0, 1.0)) if delta > 0 else 0.0
            if score < 0.12:
                continue
            status = (
                EvidenceStatus.NOT_OBSERVED_IN_SAMPLE
                if score >= self.strong_void and (interest or expected >= 0.2)
                else EvidenceStatus.WEAK
                if score >= self.void_threshold
                else EvidenceStatus.INCONCLUSIVE
            )
            if interest or (has_anchored_role and cat in private_sphere_cats):
                hy = [AbsenceHypothesis.ROLE_BOUNDARY, AbsenceHypothesis.AUDIENCE_FILTER]
            else:
                hy = [AbsenceHypothesis.DISINTEREST, AbsenceHypothesis.UNKNOWN]
            obs = [
                f"Kategori '{cat}' incelenen örneklemde düşük/gözlenmedi: beklenen≈{expected:.2f}, gözlenen≈{actual:.2f}.",
                f"Morfolojik kök eşleşmesi={n:g} (olumsuz bağlam={neg_n}).",
                "Örneklemde görülmemesi hedefin hayatında yokluğu anlamına gelmez.",
            ]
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
                    observables=obs,
                    evidence_refs=[f"void:{cat}:hits={n:g}"],
                )
            )
        out.sort(key=lambda x: -x.absence_score)
        top = [x.topic for x in out[:5] if x.absence_score >= self.void_threshold]
        idx = float(np.mean([x.absence_score for x in out])) if out else 0.0

        declared_total = p.get("post_count")
        if not isinstance(declared_total, int) or isinstance(declared_total, bool):
            declared_total = p.get("total_posts_declared")
        captured_posts = len(p.get("posts") or [])
        low_power_sample = bool(
            len(tokens) < 80
            and isinstance(declared_total, int)
            and declared_total > 20
            and captured_posts < declared_total * 0.15
        )
        if low_power_sample:
            report_status = EvidenceStatus.LOW_POWER
        elif any(x.status == EvidenceStatus.NOT_OBSERVED_IN_SAMPLE for x in out):
            report_status = EvidenceStatus.NOT_OBSERVED_IN_SAMPLE
        elif out:
            report_status = EvidenceStatus.WEAK
        else:
            report_status = EvidenceStatus.INCONCLUSIVE

        return VoidReport(
            status=report_status,
            signals=out,
            top_voids=top,
            global_absence_index=idx,
            covered_categories=list(CATEGORY_LEXICON),
            observed_categories=observed_cats,
            not_observed_categories=not_observed_cats,
            machine_note=(
                f"VOID: {len(out)} örneklem-boşluk sinyali · gözlenen={len(observed_cats)}/{len(CATEGORY_LEXICON)} · "
                f"idx={idx:.2f} · top={','.join(top) or '—'}"
            ),
            evidence_refs=[f"corpus_tokens:{len(tokens)}"],
        )
