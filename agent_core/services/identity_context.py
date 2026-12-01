"""Always-on Open-Web IdentityContext with Syndication Dedup & Homonym Guard (P1).

Even when direct Instagram/X scraping succeeds, public figures and professionals
(e.g., actors, architects, journalists, founders) carry crucial biographical
context outside their short profile bio. Conversely, naive web search suffers
from two severe failure modes:

1. **Syndicated Biography Copy-Paste**: Dozens of portal sites copy the exact
   same 2-sentence biography; counting URLs inflates "5 sources confirm X" when
   all 5 are a single syndicated text (`shingle_jaccard >= 0.60`).
2. **Homonym / Namesake Contamination**: Searching a common 2-word name pulls
   another person's profession/city into the target's profile unless anchored
   by `@username`, declared category, external domain, or multi-part rare name.

This deterministic service performs zero LLM calls.
"""

from __future__ import annotations

import asyncio
import re
import unicodedata
from typing import Any
from urllib.parse import urlsplit

__all__ = [
    "registrable_domain",
    "shingle_jaccard",
    "deduplicate_syndicated_snippets",
    "grade_entity_match",
    "build_identity_context_from_results",
    "enrich_public_identity_context",
]

_WORD_RE = re.compile(r"[a-z0-9çğıöşü]{2,}", re.IGNORECASE)
_CONFLICTING_ROLE_CUES = frozenset({
    "futbolcu", "milletvekili", "belediye başkanı", "hakim", "savcı", "cerrah",
    "diş hekimi", "emlakçı", "muhasebeci",
})


def _fold(text: str) -> str:
    norm = unicodedata.normalize("NFKD", str(text or "").casefold())
    norm = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return norm.translate(str.maketrans({"ı": "i"}))


def _tokens(text: str) -> list[str]:
    return _WORD_RE.findall(_fold(text))


def registrable_domain(url: str) -> str:
    try:
        host = (urlsplit(str(url or "")).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""
    if host.startswith("www."):
        host = host[4:]
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in {"com", "org", "net", "gov", "edu", "co"} and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return host


def _shingles(text: str, k: int = 3) -> set[tuple[str, ...]]:
    toks = _tokens(text)
    if not toks:
        return set()
    if len(toks) < k:
        return {tuple(toks)}
    return {tuple(toks[i:i + k]) for i in range(len(toks) - k + 1)}


def shingle_jaccard(text_a: str, text_b: str, *, k: int = 3) -> float:
    sa = _shingles(text_a, k=k)
    sb = _shingles(text_b, k=k)
    if not sa or not sb:
        return 0.0
    union = len(sa | sb)
    return (len(sa & sb) / union) if union else 0.0


def grade_entity_match(
    *,
    title: str,
    snippet: str,
    url: str,
    username: str,
    full_name: str,
    declared_category: str = "",
    bio: str = "",
) -> str:
    """Return `'anchored_high' | 'anchored_medium' | 'homonym_risk' | 'unmatched'`."""
    combined_fold = _fold(f"{title} {snippet} {url}")
    clean_handle = username.strip().lstrip("@").lower()
    handle_fold = _fold(clean_handle)

    if handle_fold and len(handle_fold) >= 4 and handle_fold in combined_fold:
        return "anchored_high"

    name_tokens = [t for t in _tokens(full_name) if len(t) >= 2]
    if not name_tokens:
        return "unmatched"

    if not all(nt in combined_fold for nt in name_tokens):
        return "unmatched"

    cat_tokens = [t for t in _tokens(declared_category) if len(t) >= 3]
    bio_tokens = [
        t for t in _tokens(bio)
        if len(t) >= 4 and t not in set(name_tokens) and t not in {"kategori"}
    ]

    has_cat_overlap = bool(cat_tokens) and any(ct in combined_fold for ct in cat_tokens)
    has_bio_overlap = any(bt in combined_fold for bt in bio_tokens[:12])

    if has_cat_overlap:
        return "anchored_high"
    if len(name_tokens) >= 3 or has_bio_overlap:
        return "anchored_medium"

    # 2-token common name with zero handle/category/bio overlap: check conflicting role cues
    if cat_tokens and any(
        _fold(cue) in combined_fold and _fold(cue) not in _fold(declared_category)
        for cue in _CONFLICTING_ROLE_CUES
    ):
        return "homonym_risk"
    return "homonym_risk"


def deduplicate_syndicated_snippets(
    candidates: list[dict[str, Any]],
    *,
    similarity_threshold: float = 0.60,
) -> list[dict[str, Any]]:
    """Cluster near-identical syndicated biography snippets (`jaccard >= 0.60`)."""
    clusters: list[dict[str, Any]] = []
    for cand in candidates:
        body = f"{cand.get('title') or ''} {cand.get('snippet') or ''}".strip()
        if not body:
            continue
        url = str(cand.get("url") or "").strip()
        dom = registrable_domain(url)
        matched_cluster = None
        for cluster in clusters:
            sim = shingle_jaccard(body, cluster["_canonical_body"])
            if sim >= similarity_threshold:
                matched_cluster = cluster
                break
        if matched_cluster is not None:
            if url and url not in matched_cluster["cluster_urls"]:
                matched_cluster["cluster_urls"].append(url)
            if dom and dom not in matched_cluster["domains"]:
                matched_cluster["domains"].append(dom)
            matched_cluster["syndicated_duplicate_count"] += 1
            if cand.get("entity_match_grade") == "anchored_high":
                matched_cluster["entity_match_grade"] = "anchored_high"
        else:
            clusters.append({
                "title": str(cand.get("title") or "").strip()[:160],
                "snippet": str(cand.get("snippet") or "").strip()[:360],
                "primary_url": url,
                "cluster_urls": [url] if url else [],
                "domains": [dom] if dom else [],
                "syndicated_duplicate_count": 0,
                "entity_match_grade": cand.get("entity_match_grade", "unmatched"),
                "_canonical_body": body,
            })

    out: list[dict[str, Any]] = []
    for cl in clusters:
        clean = {k: v for k, v in cl.items() if not k.startswith("_")}
        out.append(clean)
    return out


def build_identity_context_from_results(
    raw_results: list[Any],
    target_profile: dict[str, Any],
) -> dict[str, Any]:
    """Build structured `IdentityContext` from raw search items + homonym/syndication filters."""
    username = str(target_profile.get("username") or "").strip()
    full_name = str(target_profile.get("name") or "").strip()
    bio = str(target_profile.get("bio") or "").strip()
    declared_cat = str(
        target_profile.get("category") or target_profile.get("category_name") or ""
    ).strip()
    if not declared_cat:
        m = re.search(r"(?:^|\n)\s*Kategori\s*:\s*([^\n|]+)", bio, re.IGNORECASE)
        if m:
            declared_cat = m.group(1).strip()

    anchored_candidates: list[dict[str, Any]] = []
    quarantined_homonyms: list[dict[str, Any]] = []

    for res in raw_results:
        if isinstance(res, dict):
            url = str(res.get("source_url") or res.get("url") or "").strip()
            title = str(res.get("title") or "").strip()
            snippet = str(res.get("content") or res.get("snippet") or "").strip()
        else:
            url = str(getattr(res, "source_url", "") or getattr(res, "url", "") or "").strip()
            title = str(getattr(res, "title", "") or "").strip()
            snippet = str(getattr(res, "content", "") or getattr(res, "snippet", "") or "").strip()

        if not snippet and not title:
            continue
        grade = grade_entity_match(
            title=title,
            snippet=snippet,
            url=url,
            username=username,
            full_name=full_name,
            declared_category=declared_cat,
            bio=bio,
        )
        rec = {
            "url": url,
            "title": title,
            "snippet": snippet,
            "entity_match_grade": grade,
        }
        if grade in ("anchored_high", "anchored_medium"):
            anchored_candidates.append(rec)
        elif grade == "homonym_risk":
            quarantined_homonyms.append(rec)

    deduped_clusters = deduplicate_syndicated_snippets(anchored_candidates)
    distinct_independent_domains: set[str] = set()
    for cl in deduped_clusters:
        # Each deduplicated shingle cluster contributes at most 1 independent narrative unit!
        if cl["domains"]:
            distinct_independent_domains.add(cl["domains"][0])

    syndicated_total = sum(cl["syndicated_duplicate_count"] for cl in deduped_clusters)
    return {
        "schema_version": "identity-context-v1",
        "username": username,
        "full_name": full_name,
        "declared_category": declared_cat,
        "clusters": deduped_clusters[:8],
        "independent_source_count": len(deduped_clusters),
        "independent_domains": sorted(distinct_independent_domains),
        "syndicated_duplicates_collapsed": syndicated_total,
        "homonym_quarantined_count": len(quarantined_homonyms),
        "homonym_samples": [
            {"url": h["url"], "title": h["title"][:120]}
            for h in quarantined_homonyms[:3]
        ],
    }


async def enrich_public_identity_context(
    target_profile: dict[str, Any],
    search_engine: Any,
) -> dict[str, Any]:
    """Run lightweight provider-backed open-web identity discovery for any public profile."""
    if not isinstance(target_profile, dict) or search_engine is None:
        return {}
    has_provider = bool(
        getattr(search_engine, "tavily_key", None)
        or getattr(search_engine, "serpapi_key", None)
        or getattr(search_engine, "exa_key", None)
    )
    if not has_provider:
        return {}

    username = str(target_profile.get("username") or "").strip().lstrip("@")
    full_name = str(target_profile.get("name") or "").strip()
    bio = str(target_profile.get("bio") or "").strip()
    declared_cat = str(
        target_profile.get("category") or target_profile.get("category_name") or ""
    ).strip()
    if not declared_cat:
        m = re.search(r"(?:^|\n)\s*Kategori\s*:\s*([^\n|]+)", bio, re.IGNORECASE)
        if m:
            declared_cat = m.group(1).strip()

    queries: list[str] = []
    if full_name and declared_cat:
        queries.append(f'"{full_name}" {declared_cat}')
    if full_name and username:
        queries.append(f'"{full_name}" "{username}"')
    elif username:
        queries.append(f'"{username}"')
    if full_name and len(queries) < 2:
        queries.append(f'"{full_name}" biyografi röportaj')

    if not queries:
        return {}

    outcomes = await asyncio.gather(
        *(search_engine.search(q, num_results=5) for q in queries[:2]),
        return_exceptions=True,
    )
    collected: list[Any] = []
    for out in outcomes:
        if isinstance(out, Exception) or not getattr(out, "available", False):
            continue
        collected.extend(list(getattr(out, "results", None) or []))

    ctx = build_identity_context_from_results(collected, target_profile)
    # Populate `search_snippets` ONLY with anchored, deduplicated clusters (never homonyms!)
    existing_snippets = list(target_profile.get("search_snippets") or [])
    existing_urls = {
        str(s.get("source_url") or s.get("url") or "")
        for s in existing_snippets
        if isinstance(s, dict)
    }
    for cl in ctx.get("clusters") or []:
        url = cl.get("primary_url") or ""
        if url and url in existing_urls:
            continue
        title = cl.get("title") or ""
        body = cl.get("snippet") or ""
        text = f"{title}: {body}".strip(": ")
        if text:
            existing_snippets.append({
                "text": text,
                "source_url": url,
                "provider": "identity_context",
                "entity_match_grade": cl.get("entity_match_grade"),
            })
            if url:
                existing_urls.add(url)
    if existing_snippets:
        target_profile["search_snippets"] = existing_snippets[:12]
    if declared_cat and not target_profile.get("category"):
        target_profile["category"] = declared_cat
    return ctx
