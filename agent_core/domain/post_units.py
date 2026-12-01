"""Multimodal post cards (``PostUnit``) and per-media visual labels.

[P1] Analyses used to receive a flat caption list plus ONE pooled
``VisualEvidence`` blob for all images. That loses exactly the structure a
profiler needs: which photo belongs to which caption, whether the post is a
pinned (old, curated) outlier, how it performed, whom it mentions, and whether
its hashtags are algorithmic reach bait (``#keşfet``) or describe content.

A ``PostUnit`` binds — per ``post_id`` — text, timestamp, ``is_pinned``,
engagement, mentions/tagged users, a reach/topic hashtag split and the media
ids. ``MediaVisualLabel`` attaches a per-``media_id`` visual category
(``editorial | set | portrait | personal``) instead of a single pool.

Honesty rules
-------------
* Unknown stays unknown: ``is_pinned=None``, counts ``None`` — never 0/False.
* Visual categories are model *inference* (``epistemic_type="inference"``);
  an invalid/missing label is ``"unknown"``, never guessed.
* Lists from the scraper are index-aligned; a missing index yields an empty
  field, never a neighbour's value.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import Field

from agent_core.domain.evidence_models import SamplingWindow
from agent_core.domain.pillar_models import StrictModel

VisualCategory = Literal["editorial", "set", "portrait", "personal", "unknown"]
VISUAL_CATEGORIES: tuple[str, ...] = ("editorial", "set", "portrait", "personal")

#: Algorithmic reach / growth hashtags: they say "show this to more people",
#: not what the post is about. Compared after Turkish-aware ASCII folding.
REACH_HASHTAGS = frozenset({
    "kesfet", "kesfetteyiz", "kesfetbeniseç", "kesfetbenisec", "kesfetteyim", "kesfetedus",
    "explore", "explorepage", "exploremore", "explorer_page", "fyp", "foryou", "foryoupage",
    "viral", "viralpost", "viralvideo", "trending", "trend", "reels", "reelsinstagram",
    "reelitfeelit", "instagood", "instagram", "instadaily", "photooftheday", "picoftheday",
    "likeforlike", "like4like", "l4l", "followforfollow", "follow4follow", "f4f",
    "takip", "takipet", "takiplesme", "takipcikazan", "begen", "begeni", "tbt",
})

_HASHTAG_RE = re.compile(r"(?<![\w#])#([^\s#@.,;:!?()\[\]{}\"'`]+)", re.UNICODE)
_MENTION_RE = re.compile(r"(?<![\w@])@([A-Za-z0-9_.]{1,30})(?<!\.)")
_TR_FOLD = str.maketrans({"ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
                          "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c"})


def fold_tag(tag: str) -> str:
    """Turkish-aware, accent-insensitive lower-case form (``#Keşfet`` → ``kesfet``)."""
    text = str(tag or "").translate(_TR_FOLD)
    text = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()


def extract_hashtags(text: str) -> list[str]:
    out: list[str] = []
    for match in _HASHTAG_RE.finditer(str(text or "")):
        tag = match.group(1).strip("_")
        if tag and tag not in out:
            out.append(tag)
    return out


def split_hashtags(tags: list[str]) -> tuple[list[str], list[str]]:
    """(reach, topic) split. Reach = algorithmic distribution bait."""
    reach: list[str] = []
    topic: list[str] = []
    for tag in tags:
        (reach if fold_tag(tag) in REACH_HASHTAGS else topic).append(tag)
    return reach, topic


def extract_mentions(text: str) -> list[str]:
    out: list[str] = []
    for match in _MENTION_RE.finditer(str(text or "")):
        handle = match.group(1)
        if handle not in out:
            out.append(handle)
    return out


class PostUnit(StrictModel):
    """One post as a self-contained, multimodal evidence card."""

    post_id: str = Field(min_length=1)
    platform: str = "instagram"
    index: int = Field(ge=0, description="Position in the scraped (index-aligned) lists.")
    text: str = ""
    posted_at: datetime | None = None
    is_pinned: bool | None = None
    post_type: str = "unknown"
    media_ids: list[str] = Field(default_factory=list)
    media_urls: list[str] = Field(default_factory=list)
    like_count: int | None = None
    comment_count: int | None = None
    view_count: int | None = None
    mentions: list[str] = Field(default_factory=list)
    tagged_users: list[str] = Field(default_factory=list)
    reach_hashtags: list[str] = Field(default_factory=list)
    topic_hashtags: list[str] = Field(default_factory=list)
    source_url: str | None = None
    evidence_type: str = "platform_post"

    @property
    def engagement(self) -> int | None:
        if self.like_count is None and self.comment_count is None:
            return None
        return (self.like_count or 0) + (self.comment_count or 0)


class MediaVisualLabel(StrictModel):
    """Per-media visual category — an inference, bound to its post."""

    media_id: str
    post_id: str | None = None
    source_url: str | None = None
    visual_category: VisualCategory = "unknown"
    cues: list[str] = Field(default_factory=list)
    epistemic_type: Literal["inference"] = "inference"
    source_engine: str = "vision_analyzer"


def _at(seq: Any, index: int) -> Any:
    return seq[index] if isinstance(seq, (list, tuple)) and 0 <= index < len(seq) else None


def _as_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _as_dt(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None


def media_id_for(post_id: str, position: int = 0) -> str:
    return f"{post_id}#m{position}"


def build_post_units(target_profile: Any) -> list[PostUnit]:
    """Build index-aligned post cards from a ``target_profile`` payload.

    Consumes ``post_units`` when already present (scraper path); otherwise
    reconstructs them from the parallel lists (``posts``, ``post_times``,
    ``posts_meta``, ``post_types``, ``images``, ``post_ids``, ``posts_pinned``,
    ``posts_tagged_users``, ``posts_view_counts``).
    Only real platform posts become cards; search snippets never do.
    """
    if not isinstance(target_profile, dict):
        return []
    ready = target_profile.get("post_units")
    if isinstance(ready, list) and ready:
        units: list[PostUnit] = []
        for raw in ready:
            if isinstance(raw, PostUnit):
                units.append(raw)
            elif isinstance(raw, dict):
                try:
                    units.append(PostUnit.model_validate(raw))
                except ValueError:
                    continue
        return units

    posts = target_profile.get("posts")
    if not isinstance(posts, (list, tuple)):
        return []
    evidence_types = target_profile.get("post_evidence_types")
    platform = str(target_profile.get("platform") or "instagram")
    units = []
    for index, raw_post in enumerate(posts):
        kind = _at(evidence_types, index)
        if kind not in (None, "platform_post"):
            continue
        text = raw_post if isinstance(raw_post, str) else (
            str(raw_post.get("text") or raw_post.get("caption") or "") if isinstance(raw_post, dict) else ""
        )
        post_id = str(_at(target_profile.get("post_ids"), index) or f"{platform}_post_{index}")
        meta = _at(target_profile.get("posts_meta"), index)
        meta = meta if isinstance(meta, dict) else {}
        image = _at(target_profile.get("images"), index)
        media_urls = [image] if isinstance(image, str) and image.startswith("http") else []
        pinned = _at(target_profile.get("posts_pinned"), index)
        tags = extract_hashtags(text)
        reach, topic = split_hashtags(tags)
        units.append(PostUnit(
            post_id=post_id,
            platform=platform,
            index=index,
            text=text.strip(),
            posted_at=_as_dt(_at(target_profile.get("post_times"), index)),
            is_pinned=pinned if isinstance(pinned, bool) else None,
            post_type=str(_at(target_profile.get("post_types"), index) or "unknown"),
            media_ids=[media_id_for(post_id, 0)] if media_urls else [],
            media_urls=media_urls,
            like_count=_as_int(meta.get("like_count")),
            comment_count=_as_int(meta.get("comment_count")),
            view_count=_as_int(meta.get("view_count", _at(target_profile.get("posts_view_counts"), index))),
            mentions=extract_mentions(text),
            tagged_users=[u for u in (_at(target_profile.get("posts_tagged_users"), index) or []) if isinstance(u, str)],
            reach_hashtags=reach,
            topic_hashtags=topic,
        ))
    return units


def sampling_window_for(units: list[PostUnit], total_posts_declared: int | None) -> SamplingWindow:
    """Honest description of what the post cards actually cover."""
    stamps = [u.posted_at for u in units if u.posted_at is not None]
    dated = [u for u in units if u.posted_at is not None and u.is_pinned is not True]
    has_pinned_outlier = any(u.is_pinned is True for u in units)
    return SamplingWindow.build(
        posts_captured=len(units),
        total_posts_declared=total_posts_declared if isinstance(total_posts_declared, int) else None,
        timestamps=stamps,
        has_pinned_outlier=has_pinned_outlier,
        # The grid is newest-first and contiguous only if every non-pinned card is dated.
        is_contiguous=bool(units) and len(dated) == sum(1 for u in units if u.is_pinned is not True),
    )


def render_post_cards(
    units: list[PostUnit],
    labels: list[MediaVisualLabel] | None = None,
    *,
    limit: int = 10,
    max_text: int = 280,
) -> str:
    """Prompt-facing post cards; each card keeps its own media labels."""
    by_post: dict[str, list[MediaVisualLabel]] = {}
    for label in labels or []:
        if label.post_id:
            by_post.setdefault(label.post_id, []).append(label)
    lines: list[str] = []
    for unit in units[: max(0, int(limit))]:
        head = [f"[gönderi {unit.post_id}]"]
        if unit.is_pinned:
            head.append("SABİTLENMİŞ (kronolojik örneklem dışı)")
        head.append(unit.posted_at.date().isoformat() if unit.posted_at else "tarih yok")
        head.append(unit.post_type)
        if unit.like_count is not None or unit.comment_count is not None:
            head.append(
                f"beğeni={unit.like_count if unit.like_count is not None else '?'} "
                f"yorum={unit.comment_count if unit.comment_count is not None else '?'}"
            )
        lines.append("- " + " · ".join(head))
        text = unit.text[:max_text]
        lines.append(f"  metin: {text!r}" if text else "  metin: (yok)")
        if unit.mentions or unit.tagged_users:
            lines.append(f"  anılanlar: {', '.join(unit.mentions + [u for u in unit.tagged_users if u not in unit.mentions])}")
        if unit.topic_hashtags:
            lines.append(f"  konu etiketleri: {' '.join('#' + t for t in unit.topic_hashtags[:10])}")
        if unit.reach_hashtags:
            lines.append(f"  erişim etiketleri (algoritma, içerik DEĞİL): {' '.join('#' + t for t in unit.reach_hashtags[:10])}")
        for label in by_post.get(unit.post_id, []):
            cue = f" ({', '.join(label.cues[:3])})" if label.cues else ""
            lines.append(f"  görsel {label.media_id}: {label.visual_category} [yorum]{cue}")
    return "\n".join(lines)
