"""Canonical, epistemically typed evidence contract.

The contract preserves what a source actually emitted. It deliberately keeps
engine scores separate from calibrated confidence; consumers must not infer a
probability from a numeric source metric.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import ConfigDict, Field

from agent_core.domain.pillar_models import EvidenceStatus, StrictModel


EpistemicType = Literal["observation", "absence", "inference", "strategy"]
TimelineEpistemicType = Literal["observation", "absence", "inference"]
TemporalBasis = Literal["observed_at", "window_start", "window_end", "undated"]
ClaimEpistemicType = Literal[
    "observation", "absence", "inference", "hypothesis", "verification", "strategy"
]
ClaimVerificationState = Literal[
    "verified", "refuted", "contested", "unverified", "not_applicable"
]
PostVisualRole = Literal[
    "editorial", "set", "portrait", "personal", "promotional", "unknown"
]


class SamplingWindow(StrictModel):
    """Explicit sample coverage & temporal contiguity contract for profile corpora."""

    total_posts_declared: int | None = Field(default=None, ge=0)
    posts_captured: int = Field(default=0, ge=0)
    coverage_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    earliest_ts: datetime | None = None
    latest_ts: datetime | None = None
    pinned_count: int = Field(default=0, ge=0)
    has_pinned_outlier: bool = False
    is_contiguous: bool = True
    low_power: bool = False


class PostUnit(StrictModel):
    """Unified per-post multimodal & engagement card preserving media<->post binding."""

    post_id: str = Field(min_length=1)
    index: int = Field(ge=0)
    timestamp: datetime | None = None
    is_pinned: bool = False
    caption_clean: str = ""
    raw_text: str = ""
    content_hashtags: list[str] = Field(default_factory=list)
    reach_hashtags: list[str] = Field(default_factory=list)
    mentions: list[str] = Field(default_factory=list)
    like_count: int | None = None
    comment_count: int | None = None
    media_type: str = "unknown"
    media_urls: list[str] = Field(default_factory=list)
    visual_role: PostVisualRole = "unknown"
    visual_summary: str = ""


class Claim(StrictModel):
    """Canonical cross-agent claim record with provenance, conflict & promotion gates."""

    claim_id: str = Field(pattern=r"^clm_[0-9a-f]{20}$")
    subject: str = Field(min_length=1)
    predicate: str = Field(min_length=1)
    value: str = Field(min_length=1)
    epistemic_type: ClaimEpistemicType
    verification_state: ClaimVerificationState = "unverified"
    source_agent: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    source_urls: list[str] = Field(default_factory=list)
    independent_source_count: int = Field(default=0, ge=0)
    conflict_ids: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    do_not_promote: bool = False
    scope: dict[str, Any] | None = None


class EvidenceItem(StrictModel):
    """One source-scoped statement with an explicit epistemic classification."""

    evidence_id: str = Field(pattern=r"^ev_[0-9a-f]{20}$")
    epistemic_type: EpistemicType
    source_engine: str = Field(min_length=1)
    source_status: EvidenceStatus | None = Field(
        default=None,
        description=(
            "Source-native status when the source provides one; None means unavailable, "
            "not an independent confidence or truth verdict."
        ),
    )
    content: str = Field(min_length=1)
    provenance_refs: list[str] = Field(default_factory=list)
    scope: dict[str, Any] | None = None
    observed_at: datetime | None = Field(
        default=None,
        description=(
            "Source-reported timestamp with the source engine's semantics preserved; "
            "it may be representative rather than an exact event onset."
        ),
    )
    window_start: datetime | None = None
    window_end: datetime | None = None
    confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Calibrated confidence only; source scores must remain in source_metrics.",
    )
    source_metrics: dict[str, Any] | None = None


class EvidenceTimelineEntry(StrictModel):
    """A type-gated, neutral view of one canonical item in temporal order."""

    evidence_id: str = Field(pattern=r"^ev_[0-9a-f]{20}$")
    timeline_at: datetime | None = None
    temporal_basis: TemporalBasis
    epistemic_type: TimelineEpistemicType
    epistemic_note: str
    source_engine: str = Field(min_length=1)
    source_status: EvidenceStatus | None = Field(
        default=None,
        description="Source-native status when available; not an independent truth verdict.",
    )
    content: str = Field(min_length=1)
    provenance_refs: list[str] = Field(default_factory=list)
    scope: dict[str, Any] | None = None
    observed_at: datetime | None = None
    window_start: datetime | None = None
    window_end: datetime | None = None
    confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Calibrated confidence preserved from canonical EvidenceItem when present.",
    )
    provenance_grounded: bool = Field(
        default=False,
        description="True only when non-empty provenance_refs anchor this item to a concrete source.",
    )
    source_metrics: dict[str, Any] | None = None


class EvidenceTimeline(StrictModel):
    """Validated timeline envelope; strategies and malformed items are omitted."""

    schema_version: Literal["evidence-timeline-v1"] = "evidence-timeline-v1"
    entries: list[EvidenceTimelineEntry] = Field(default_factory=list)
    excluded_strategy_count: int = Field(default=0, ge=0)
    rejected_item_count: int = Field(default=0, ge=0)
    source_status_note: Literal[
        "Copied when source-reported; missing status is not synthesized and is not an independent truth/verification verdict."
    ] = "Copied when source-reported; missing status is not synthesized and is not an independent truth/verification verdict."

    model_config = ConfigDict(extra="forbid", frozen=True)
