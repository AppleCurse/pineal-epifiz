"""IdentityContext — who the open-web results are actually about.

[P1] Three failure modes this closes:

1. **Skipped enrichment** — when the Instagram scrape succeeded, the API never
   ran the open-source dossier (``effective_type != "cross"``), so a declared
   identity ("Kategori: Oyuncu") was never cross-checked against the web.
   The dossier now runs in *enrich* mode: the scraped profile is kept intact
   and the web findings land in ``target_profile["identity_context"]``.
2. **Bio-copy echo** — mirror/viewer sites (picuki, imginn, …) republish the
   target's own bio. They look like independent confirmation but are the same
   statement copied. A result whose word-shingle Jaccard similarity with the
   bio is ``>= 0.60`` is flagged ``bio_copy`` and never counts as independent.
3. **Homonyms** — "Ayşe Yılmaz" on a news page is not necessarily the target.
   Each result gets an ``entity_match_grade``:

   * ``handle``           — the exact handle appears (URL or text)
   * ``name_and_context`` — full name + a declared context token (category, bio
     keyword, linked domain)
   * ``name_only``        — full name only → homonym risk, not evidence
   * ``none``             — unrelated

   Only non-copy ``handle`` / ``name_and_context`` results are independent.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field

EntityMatchGrade = Literal["handle", "name_and_context", "name_only", "none"]
BIO_COPY_JACCARD = 0.60
SHINGLE_SIZE = 3

_TR_FOLD = str.maketrans({"ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
                          "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c"})
_WORD = re.compile(r"[a-z0-9]+")
_STOP_CONTEXT = frozenset({
    "kategori", "category", "instagram", "official", "resmi", "hesap", "hesabi", "ve", "the",
    "and", "ile", "icin", "bir", "bu", "da", "de", "www", "com", "http", "https",
})
_CATEGORY_RE = re.compile(r"(?:Kategori|Category)\s*:\s*([^\n]+)", re.IGNORECASE)


def fold(text: Any) -> str:
    value = str(text or "").translate(_TR_FOLD)
    value = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in value if not unicodedata.combining(ch)).casefold()


def words(text: Any) -> list[str]:
    return _WORD.findall(fold(text))


def shingles(text: Any, size: int = SHINGLE_SIZE) -> set[tuple[str, ...]]:
    tokens = words(text)
    if len(tokens) < size:
        return {tuple(tokens)} if tokens else set()
    return {tuple(tokens[i:i + size]) for i in range(len(tokens) - size + 1)}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def bio_similarity(bio: str, text: str) -> float:
    """Containment-aware similarity: a snippet that *contains* the bio copies it.

    Plain Jaccard punishes a mirror page that adds a header around the bio;
    we therefore take the max of Jaccard and the share of the bio's shingles
    found in the snippet (containment), both over word 3-shingles.
    """
    bio_sh = shingles(bio)
    text_sh = shingles(text)
    if not bio_sh or not text_sh:
        return 0.0
    containment = len(bio_sh & text_sh) / len(bio_sh)
    return round(max(jaccard(bio_sh, text_sh), containment), 3)


class IdentitySource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str
    host: str = ""
    entity_match_grade: EntityMatchGrade = "none"
    bio_copy: bool = False
    bio_similarity: float = 0.0
    independent: bool = False
    snippet: str = ""


class IdentityContext(BaseModel):
    """Identity cross-check over open-web results (never a truth verdict)."""

    model_config = ConfigDict(extra="forbid")

    handle: str = ""
    display_name: str = ""
    declared_category: str = ""
    mode: Literal["dossier", "enrich"] = "dossier"
    sources: list[IdentitySource] = Field(default_factory=list)
    independent_source_count: int = 0
    bio_copy_count: int = 0
    homonym_risk: bool = False
    status: Literal["OK", "NO_RESULTS", "HOMONYM_ONLY", "BIO_COPIES_ONLY", "UNAVAILABLE"] = "UNAVAILABLE"
    note: str = (
        "Kimlik çapraz kontrolü; doğruluk hükmü DEĞİLDİR. bio_copy kaynaklar hedefin "
        "kendi beyanının kopyasıdır, name_only eşleşmeler adaş riski taşır."
    )


def declared_category_of(target_profile: dict) -> str:
    raw = str(target_profile.get("category") or "").strip()
    if raw:
        return raw[:60]
    match = _CATEGORY_RE.search(str(target_profile.get("bio") or ""))
    return match.group(1).strip()[:60] if match else ""


def _host(url: str) -> str:
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def grade_entity_match(
    text: str,
    url: str,
    *,
    handle: str,
    name: str,
    context_tokens: Iterable[str],
) -> EntityMatchGrade:
    blob_words = set(words(f"{text} {url}"))
    blob_folded = fold(f"{text} {url}")
    h = fold(handle).lstrip("@").strip()
    if h and len(h) >= 3:
        if re.search(rf"(?<![a-z0-9_.]){re.escape(h)}(?![a-z0-9_])", blob_folded):
            return "handle"
    name_tokens = [t for t in words(name) if len(t) > 1]
    if len(name_tokens) >= 2 and all(t in blob_words for t in name_tokens):
        ctx = {t for t in context_tokens if t and t not in name_tokens}
        if ctx & blob_words:
            return "name_and_context"
        return "name_only"
    return "none"


def build_identity_context(
    results: Iterable[Any],
    *,
    target_profile: dict,
    handle: str,
    mode: Literal["dossier", "enrich"] = "dossier",
    search_available: bool = True,
    max_sources: int = 12,
) -> IdentityContext:
    """Grade, de-copy and dedupe open-web results against the scraped identity."""
    bio = str(target_profile.get("bio") or "")
    name = str(target_profile.get("name") or "").strip()
    category = declared_category_of(target_profile)
    context_tokens = {
        t for t in words(f"{category} {bio}") if len(t) > 3 and t not in _STOP_CONTEXT
    }
    for link in target_profile.get("external_urls") or []:
        host = _host(str(link))
        if host:
            context_tokens.update(words(host.split(".")[0]))

    sources: list[IdentitySource] = []
    seen_shingles: list[set] = []
    seen_urls: set[str] = set()
    for result in results:
        url = str(getattr(result, "source_url", None) or (result.get("source_url") if isinstance(result, dict) else "") or "").strip()
        text = str(getattr(result, "content", None) or (result.get("text") if isinstance(result, dict) else "") or "").strip()
        if not url or url in seen_urls or not text:
            continue
        seen_urls.add(url)
        sim = bio_similarity(bio, text) if bio else 0.0
        own_sh = shingles(text)
        # Near-duplicate of an already kept result (syndicated copy) → skip.
        if any(jaccard(own_sh, prev) >= BIO_COPY_JACCARD for prev in seen_shingles):
            continue
        seen_shingles.append(own_sh)
        grade = grade_entity_match(text, url, handle=handle, name=name, context_tokens=context_tokens)
        bio_copy = sim >= BIO_COPY_JACCARD
        sources.append(IdentitySource(
            url=url,
            host=_host(url),
            entity_match_grade=grade,
            bio_copy=bio_copy,
            bio_similarity=sim,
            independent=(not bio_copy) and grade in {"handle", "name_and_context"},
            snippet=text[:240],
        ))
        if len(sources) >= max_sources:
            break

    independent_hosts = {s.host for s in sources if s.independent and s.host}
    bio_copies = sum(1 for s in sources if s.bio_copy)
    has_name_only = any(s.entity_match_grade == "name_only" for s in sources)
    if not search_available:
        status = "UNAVAILABLE"
    elif not sources:
        status = "NO_RESULTS"
    elif independent_hosts:
        status = "OK"
    elif bio_copies:
        status = "BIO_COPIES_ONLY"
    elif has_name_only:
        status = "HOMONYM_ONLY"
    else:
        status = "NO_RESULTS"
    return IdentityContext(
        handle=handle,
        display_name=name,
        declared_category=category,
        mode=mode,
        sources=sources,
        independent_source_count=len(independent_hosts),
        bio_copy_count=bio_copies,
        homonym_risk=has_name_only and not independent_hosts,
        status=status,
    )
