"""Multimodal PostUnit & SamplingWindow builder (P1).

Unifies parallel flat scraper arrays (`posts`, `post_times`, `posts_meta`,
`post_types`, `images`) into index-aligned `PostUnit` cards, strips generic
reach/discover hashtags from semantic content hashtags, detects pinned-post
chronological outliers at the top of profile grids, and computes an honest
`SamplingWindow` so longitudinal engines know whether 12/12 or 12/439 posts
were captured.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from statistics import median
from typing import Any

from agent_core.domain.evidence_models import (
    PostUnit,
    PostVisualRole,
    SamplingWindow,
)

__all__ = [
    "REACH_HASHTAGS",
    "split_caption_and_hashtags",
    "parse_iso_timestamp",
    "detect_pinned_indices",
    "explicit_pinned_flags",
    "build_sampling_window",
    "build_post_units",
    "attach_visual_to_post_units",
    "render_post_units_for_prompt",
]

def _platform_post_indices(target_profile: dict[str, Any]) -> list[int]:
    """[P1 · PR #205] Yalnız platformdan kazınmış gönderilerin sırası.

    ``post_evidence_types`` varsa ``search_snippet`` vb. kayıtlar gönderi
    kartı/örneklem sayılmaz (arama sonucu hedefin paylaşımı DEĞİLDİR).
    Diğer paralel listelerle hizayı korumak için orijinal sıra döner.
    """
    raw_posts = target_profile.get("posts")
    if not isinstance(raw_posts, list):
        return []
    types = target_profile.get("post_evidence_types")
    if not isinstance(types, list) or not types:
        return list(range(len(raw_posts)))
    return [
        i for i in range(len(raw_posts))
        if i >= len(types) or str(types[i] or "platform_post") == "platform_post"
    ]


def explicit_pinned_flags(target_profile: dict[str, Any]) -> list[bool] | None:
    """Kazıyıcının açık sabitleme bayrakları (``pinned_flags`` / ``posts_pinned``)."""
    for key in ("pinned_flags", "posts_pinned"):
        raw = target_profile.get(key)
        if isinstance(raw, list):
            return [flag is True for flag in raw]
    return None


_HASHTAG_RE = re.compile(r"#([\wçğıöşüÇĞİÖŞÜ]{2,50})", re.UNICODE)
_MENTION_RE = re.compile(r"@([A-Za-z0-9._]{2,30})")
_VALID_ROLES: frozenset[str] = frozenset({
    "editorial", "set", "portrait", "personal", "promotional", "unknown"
})

#: Keşfet / erişim şişirme etiketleri — psikolojik ilgi alanı veya konu DEĞİLDİR.
REACH_HASHTAGS: frozenset[str] = frozenset({
    "kesfet", "keşfet", "kesfetteyiz", "keşfetteyiz", "kesfetteyim", "keşfetteyim",
    "kesfetbeni", "keşfetbeni", "kesfettengelenler", "beniöneçıkart", "benionecikart",
    "explore", "explorepage", "explorer", "fyp", "foryou", "foryoupage", "viral",
    "viralvideos", "viralpost", "trending", "trend", "instagood", "instagram",
    "instalike", "instadaily", "instamood", "photooftheday", "picoftheday",
    "like4like", "likeforlikes", "likesforlike", "l4l", "f4f", "followforfollowback",
    "follow4follow", "followme", "reels", "reelsinstagram", "reelitfeelit",
    "reelsvideo", "tiktok", "kesfetalbeni",
})


def _norm_tag(tag: str) -> str:
    return tag.strip().lstrip("#").casefold()


def split_caption_and_hashtags(raw_caption: str) -> tuple[str, list[str], list[str], list[str]]:
    """Return `(caption_clean, content_hashtags, reach_hashtags, mentions)`."""
    text = str(raw_caption or "").strip()
    if not text:
        return "", [], [], []

    content_tags: list[str] = []
    reach_tags: list[str] = []
    seen_content: set[str] = set()
    seen_reach: set[str] = set()

    for match in _HASHTAG_RE.finditer(text):
        raw_tag = match.group(1)
        norm = _norm_tag(raw_tag)
        if not norm:
            continue
        if norm in REACH_HASHTAGS:
            if norm not in seen_reach:
                seen_reach.add(norm)
                reach_tags.append(raw_tag)
        else:
            if norm not in seen_content:
                seen_content.add(norm)
                content_tags.append(raw_tag)

    mentions: list[str] = []
    seen_mentions: set[str] = set()
    for m in _MENTION_RE.finditer(text):
        handle = m.group(1).strip(".")
        key = handle.lower()
        if handle and key not in seen_mentions:
            seen_mentions.add(key)
            mentions.append(handle)

    # Strip reach hashtags completely from clean caption; collapse whitespace.
    def _strip_reach(m: re.Match[str]) -> str:
        norm = _norm_tag(m.group(1))
        return "" if norm in REACH_HASHTAGS else f"#{m.group(1)}"

    cleaned = _HASHTAG_RE.sub(_strip_reach, text)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned, content_tags, reach_tags, mentions


def parse_iso_timestamp(raw: Any) -> datetime | None:
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if not isinstance(raw, str) or not raw.strip():
        return None
    val = raw.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(val)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def detect_pinned_indices(
    timestamps: list[datetime | None],
    explicit_pinned: list[bool] | None = None,
    *,
    outlier_days: float = 60.0,
) -> set[int]:
    """Identify pinned grid-head posts (slots 0..2) that predate a newest-first stream."""
    pinned: set[int] = set()
    if explicit_pinned:
        for idx, flag in enumerate(explicit_pinned):
            if flag is True:
                pinned.add(idx)

    # Heuristic applies ONLY when slots 3+ represent a reverse-chronological
    # (newest-first) profile grid, never on already ascending chronological series.
    tail_epochs = [
        ts.timestamp()
        for idx, ts in enumerate(timestamps)
        if idx >= 3 and ts is not None
    ]
    if len(tail_epochs) < 3:
        return pinned

    descending_pairs = sum(
        1 for a, b in zip(tail_epochs, tail_epochs[1:]) if a >= b
    )
    if descending_pairs < max(1, (len(tail_epochs) - 1) // 2):
        return pinned

    oldest_unpinned = min(tail_epochs)
    recent_anchor = median(tail_epochs[:6])
    threshold_sec = outlier_days * 86400.0
    for idx in range(min(3, len(timestamps))):
        ts = timestamps[idx]
        if ts is None:
            continue
        ep = ts.timestamp()
        if ep < oldest_unpinned and (recent_anchor - ep) > threshold_sec:
            pinned.add(idx)
    return pinned


def build_sampling_window(
    target_profile: dict[str, Any],
    *,
    timestamps: list[datetime | None] | None = None,
    pinned_indices: set[int] | None = None,
) -> SamplingWindow:
    posts_captured = len(_platform_post_indices(target_profile))
    raw_total = target_profile.get("post_count")
    total_declared: int | None = None
    if isinstance(raw_total, int) and raw_total >= 0:
        total_declared = max(raw_total, posts_captured)

    if timestamps is None:
        raw_times = target_profile.get("post_times")
        times_list = raw_times if isinstance(raw_times, list) else []
        timestamps = [parse_iso_timestamp(t) for t in times_list]

    if pinned_indices is None:
        pinned_indices = detect_pinned_indices(timestamps, explicit_pinned_flags(target_profile))

    unpinned_ts = [
        ts for idx, ts in enumerate(timestamps)
        if ts is not None and idx not in pinned_indices
    ]
    dated_pool = unpinned_ts if unpinned_ts else [ts for ts in timestamps if ts is not None]
    earliest = min(dated_pool) if dated_pool else None
    latest = max(dated_pool) if dated_pool else None

    coverage_ratio: float | None = None
    if total_declared is not None and total_declared > 0:
        coverage_ratio = round(min(1.0, posts_captured / total_declared), 4)
    elif total_declared == 0 and posts_captured == 0:
        coverage_ratio = 1.0

    is_contiguous = not (
        total_declared is not None
        and total_declared > posts_captured
        and coverage_ratio is not None
        and coverage_ratio < 0.8
    )
    low_power = bool(
        posts_captured < 12
        or len(dated_pool) < 6
        or (coverage_ratio is not None and coverage_ratio < 0.15 and posts_captured < 24)
    )
    return SamplingWindow(
        total_posts_declared=total_declared,
        posts_captured=posts_captured,
        coverage_ratio=coverage_ratio,
        earliest_ts=earliest,
        latest_ts=latest,
        pinned_count=len(pinned_indices),
        has_pinned_outlier=bool(pinned_indices),
        is_contiguous=is_contiguous,
        low_power=low_power,
    )


def build_post_units(
    target_profile: dict[str, Any],
    visual_evidence: dict[str, Any] | None = None,
) -> list[PostUnit]:
    """Construct index-aligned `PostUnit` records from `target_profile`."""
    if not isinstance(target_profile, dict):
        return []
    raw_posts = target_profile.get("posts")
    if not isinstance(raw_posts, list) or not raw_posts:
        return []

    raw_times = target_profile.get("post_times")
    times_list = raw_times if isinstance(raw_times, list) else []
    raw_meta = target_profile.get("posts_meta")
    meta_list = raw_meta if isinstance(raw_meta, list) else []
    raw_types = target_profile.get("post_types")
    type_list = raw_types if isinstance(raw_types, list) else []
    raw_imgs = target_profile.get("images")
    img_list = raw_imgs if isinstance(raw_imgs, list) else []
    raw_ids = target_profile.get("post_ids")
    id_list = raw_ids if isinstance(raw_ids, list) else []
    pinned_list = explicit_pinned_flags(target_profile)
    raw_tagged = target_profile.get("posts_tagged_users")
    tagged_list = raw_tagged if isinstance(raw_tagged, list) else []
    raw_views = target_profile.get("posts_view_counts")
    views_list = raw_views if isinstance(raw_views, list) else []
    platform_indices = set(_platform_post_indices(target_profile))

    timestamps = [
        parse_iso_timestamp(times_list[i]) if i < len(times_list) else None
        for i in range(len(raw_posts))
    ]
    pinned_indices = detect_pinned_indices(timestamps, pinned_list)

    units: list[PostUnit] = []
    for i, item in enumerate(raw_posts):
        if i not in platform_indices:
            continue
        raw_text = item if isinstance(item, str) else str((item or {}).get("text") or "")
        clean_text, content_tags, reach_tags, mentions = split_caption_and_hashtags(raw_text)
        meta = meta_list[i] if i < len(meta_list) and isinstance(meta_list[i], dict) else {}
        like_c = meta.get("like_count") if isinstance(meta.get("like_count"), int) else None
        comm_c = meta.get("comment_count") if isinstance(meta.get("comment_count"), int) else None
        mtype = str(type_list[i] or "unknown") if i < len(type_list) else "unknown"
        img_url = str(img_list[i] or "").strip() if i < len(img_list) else ""
        media_urls = [img_url] if img_url.startswith("http") else []
        pid = (
            str(id_list[i]).strip()
            if i < len(id_list) and str(id_list[i] or "").strip()
            else f"post_{i:03d}"
        )
        units.append(
            PostUnit(
                post_id=pid,
                index=i,
                timestamp=timestamps[i],
                is_pinned=i in pinned_indices,
                caption_clean=clean_text,
                raw_text=raw_text,
                content_hashtags=content_tags,
                reach_hashtags=reach_tags,
                mentions=mentions,
                like_count=like_c,
                comment_count=comm_c,
                media_type=mtype,
                media_urls=media_urls,
                tagged_users=[
                    str(u).strip().lstrip("@") for u in (tagged_list[i] or [])
                    if str(u or "").strip()
                ] if i < len(tagged_list) and isinstance(tagged_list[i], list) else [],
                view_count=(
                    views_list[i]
                    if i < len(views_list) and isinstance(views_list[i], int) and views_list[i] >= 0
                    else None
                ),
            )
        )

    if isinstance(visual_evidence, dict) and visual_evidence:
        units = attach_visual_to_post_units(units, visual_evidence)
    return units


def attach_visual_to_post_units(
    units: list[PostUnit],
    visual_evidence: dict[str, Any] | None,
) -> list[PostUnit]:
    """Bind per-image vision assessments back onto matching `PostUnit` cards."""
    if not units or not isinstance(visual_evidence, dict):
        return units
    raw_items = visual_evidence.get("post_visual_items")
    if not isinstance(raw_items, list) or not raw_items:
        return units

    by_url: dict[str, dict[str, Any]] = {}
    by_idx: dict[int, dict[str, Any]] = {}
    for entry in raw_items:
        if not isinstance(entry, dict):
            continue
        src_url = str(entry.get("source_url") or "").strip()
        if src_url:
            by_url[src_url] = entry
        idx = entry.get("image_index")
        # [PR #205] Sıra yedeği YALNIZ URL'siz kayıtlar için: indirme sırası
        # gönderi sırasından kayabilir; URL'li kayıt yanlış karta bağlanmaz.
        if not src_url and isinstance(idx, int) and idx >= 0:
            by_idx[idx] = entry

    updated: list[PostUnit] = []
    for unit in units:
        matched = None
        for u in unit.media_urls:
            if u in by_url:
                matched = by_url[u]
                break
        if matched is None and unit.index in by_idx:
            matched = by_idx[unit.index]
        if matched is None:
            updated.append(unit)
            continue
        raw_role = str(matched.get("visual_role") or "unknown").strip().lower()
        role: PostVisualRole = raw_role if raw_role in _VALID_ROLES else "unknown"  # type: ignore[assignment]
        summary = str(matched.get("summary") or "").strip()[:240]
        updated.append(
            unit.model_copy(
                update={
                    "visual_role": role,
                    "visual_summary": summary,
                }
            )
        )
    return updated


def render_post_units_for_prompt(
    units: list[PostUnit],
    window: SamplingWindow | None = None,
    *,
    limit: int = 16,
) -> str:
    """Format multimodal `PostUnit` cards cleanly for LLM reasoning."""
    if not units:
        return ""
    lines: list[str] = []
    if window is not None:
        cov = (
            f"%{round(window.coverage_ratio * 100, 1)} ({window.posts_captured}/{window.total_posts_declared})"
            if window.coverage_ratio is not None and window.total_posts_declared is not None
            else f"{window.posts_captured} gönderi (toplam sayı bildirilmedi)"
        )
        pin_note = (
            f" · {window.pinned_count} sabitlenmiş (eski tarihli) gönderi işaretlendi"
            if window.has_pinned_outlier
            else ""
        )
        power_note = " · DÜŞÜK ÖRNEKLEM GÜCÜ" if window.low_power else ""
        lines.append(f"[ÖRNEKLEM PENCERESİ: {cov}{pin_note}{power_note}]")

    for unit in units[:limit]:
        ts_str = unit.timestamp.strftime("%Y-%m-%d %H:%M") if unit.timestamp else "tarihsiz"
        pin_tag = " | SABİTLENMİŞ" if unit.is_pinned else ""
        eng_parts = []
        if unit.like_count is not None:
            eng_parts.append(f"beğeni={unit.like_count}")
        if unit.comment_count is not None:
            eng_parts.append(f"yorum={unit.comment_count}")
        if unit.view_count is not None:
            eng_parts.append(f"izlenme={unit.view_count}")
        eng_str = f" | {', '.join(eng_parts)}" if eng_parts else ""
        # Görsel rol model YORUMUDUR (gözlem değil) ve öyle etiketlenir.
        role_str = f" | görsel_rol={unit.visual_role} [yorum]" if unit.visual_role != "unknown" else ""
        body = unit.caption_clean or "(metinsiz paylaşım)"
        meta_tail: list[str] = []
        if unit.content_hashtags:
            meta_tail.append(f"konu_etiketleri={','.join('#' + t for t in unit.content_hashtags[:6])}")
        if unit.reach_hashtags:
            meta_tail.append(f"keşfet_etiketi_sayısı={len(unit.reach_hashtags)} (ayıklandı)")
        if unit.mentions:
            meta_tail.append(f"mention={','.join('@' + m for m in unit.mentions[:5])}")
        if unit.tagged_users:
            meta_tail.append(f"etiketlenen={','.join('@' + m for m in unit.tagged_users[:5])}")
        if unit.visual_summary:
            meta_tail.append(f"görsel={unit.visual_summary}")
        tail_str = f" [{'; '.join(meta_tail)}]" if meta_tail else ""
        lines.append(
            f"- [{unit.post_id} | {ts_str} | tür={unit.media_type}{pin_tag}{eng_str}{role_str}] "
            f"{body[:320]}{tail_str}"
        )
    return "\n".join(lines)
