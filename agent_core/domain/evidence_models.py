"""Canonical, epistemically typed evidence contract.

The contract preserves what a source actually emitted. It deliberately keeps
engine scores separate from calibrated confidence; consumers must not infer a
probability from a numeric source metric.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import re
import unicodedata
from typing import Any, Literal

from pydantic import ConfigDict, Field, model_validator

from agent_core.domain.pillar_models import EvidenceStatus, StrictModel

_EVIDENCE_ID_RE = re.compile(r"^ev_[0-9a-f]{20}$")
_FORBIDDEN_SOURCE_METRIC_KEYS = frozenset({
    "confidence",
    "calibrated_confidence",
    "truth",
    "truth_status",
    "verified",
})


EpistemicType = Literal["observation", "absence", "inference", "strategy"]
TimelineEpistemicType = Literal["observation", "absence", "inference"]
TemporalBasis = Literal["observed_at", "window_start", "window_end", "undated"]
#: ``declaration`` = hedefin KENDİ beyanı (bio/başlık/kategori: "Oyuncu");
#: gözlem DEĞİLDİR, doğrulama bekler. ``hypothesis`` = kaynaksız LLM çıktısı
#: gibi test edilmemiş önerme. ``verification`` = hakem/doğrulayıcı hükmü.
ClaimEpistemicType = Literal[
    "observation", "declaration", "absence", "inference", "hypothesis", "verification", "strategy"
]
#: ``observed`` = doğrudan, kaynak-bağlı gözlem (ör. kazınmış profil alanı).
#: ``unverified`` güven TAŞIYAMAZ (0.0); kesin durumlar kaynak ister.
ClaimVerificationState = Literal[
    "verified", "observed", "refuted", "contested", "unverified", "not_applicable"
]
_NO_CONFIDENCE_CLAIM_STATES = frozenset({"unverified"})
_SOURCE_REQUIRED_CLAIM_STATES = frozenset({"verified", "observed", "refuted", "contested"})
PostVisualRole = Literal[
    "editorial", "set", "portrait", "personal", "promotional", "unknown"
]


def _aware(ts: datetime) -> datetime:
    return ts.replace(tzinfo=timezone.utc) if ts.tzinfo is None else ts.astimezone(timezone.utc)


def _require_calibration(
    confidence: float | None, method: str | None, version: str | None
) -> None:
    """[P0 · PR #205] Güven alanı YALNIZ kalibrasyon beyanıyla taşınabilir."""
    if confidence is not None and not ((method or "").strip() or (version or "").strip()):
        raise ValueError(
            "confidence requires calibration_method: uncalibrated scores belong in source_metrics"
        )


def normalize_claim_text(value: str) -> str:
    """NFKC + casefold + boşluk sadeleştirme (iddia kimliği ve eşleme için)."""
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return " ".join(text.split())


def make_claim_id(subject: str, predicate: str, value: str) -> str:
    """Deterministik iddia kimliği: aynı (özne, yüklem, değer) → aynı kimlik.

    Büyük/küçük harf ve boşluk farkı kimliği değiştirmez.
    """
    identity = "\x00".join(
        (normalize_claim_text(subject), normalize_claim_text(predicate), normalize_claim_text(value))
    )
    return "clm_" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]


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

    @model_validator(mode="after")
    def _consistent(self) -> "SamplingWindow":
        """[P0 · PR #205] Oran serbest alan değildir: ``posts_captured / total``.

        Yuvarlama payı 1e-4'tür; beyan 0 ve görülen 0 ise oran 1.0 olabilir.
        """
        expected = self.expected_ratio(self.total_posts_declared, self.posts_captured)
        if expected is None:
            empty_full = (
                self.total_posts_declared == 0
                and self.posts_captured == 0
                and self.coverage_ratio in (None, 1.0)
            )
            if self.coverage_ratio is not None and not empty_full:
                raise ValueError("coverage_ratio requires a positive total_posts_declared")
        elif self.coverage_ratio is None or abs(self.coverage_ratio - expected) > 1e-4:
            raise ValueError(
                f"coverage_ratio must equal posts_captured/total_posts_declared ({expected:.6f})"
            )
        if self.earliest_ts and self.latest_ts and _aware(self.earliest_ts) > _aware(self.latest_ts):
            raise ValueError("earliest_ts must not be after latest_ts")
        return self

    @staticmethod
    def expected_ratio(total: int | None, captured: int) -> float | None:
        if not total:
            return None
        return round(min(1.0, captured / total), 6)

    @classmethod
    def build(
        cls,
        *,
        posts_captured: int,
        total_posts_declared: int | None = None,
        timestamps: list[datetime] | None = None,
        has_pinned_outlier: bool = False,
        is_contiguous: bool = False,
        pinned_count: int = 0,
    ) -> "SamplingWindow":
        """Oranı ``posts_captured/total``'dan türeterek pencere kurar."""
        stamps = sorted(_aware(t) for t in (timestamps or []) if isinstance(t, datetime))
        window = cls(
            total_posts_declared=total_posts_declared,
            posts_captured=posts_captured,
            coverage_ratio=cls.expected_ratio(total_posts_declared, posts_captured),
            earliest_ts=stamps[0] if stamps else None,
            latest_ts=stamps[-1] if stamps else None,
            pinned_count=max(pinned_count, 1 if has_pinned_outlier else 0),
            has_pinned_outlier=has_pinned_outlier,
            is_contiguous=is_contiguous,
        )
        return window.model_copy(update={"low_power": window.is_low_power()})

    def is_low_power(self, *, min_posts: int = 30, min_ratio: float = 0.25) -> bool:
        """Örneklem istatistiksel hüküm için zayıf mı? (P2 motorları kullanır)."""
        if self.posts_captured < min_posts:
            return True
        if self.coverage_ratio is not None and self.coverage_ratio < min_ratio:
            return True
        return False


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
    #: [P1 · PR #205] Gönderide etiketlenen hesaplar (metindeki @mention'dan ayrı).
    tagged_users: list[str] = Field(default_factory=list)
    #: Video izlenme sayısı; None = ölçülmedi (0 ölçümdür).
    view_count: int | None = Field(default=None, ge=0)

    @property
    def engagement(self) -> int | None:
        """Beğeni + yorum; ikisinden biri bilinmiyorsa ``None`` (0 uydurulmaz)."""
        if self.like_count is None or self.comment_count is None:
            return None
        return self.like_count + self.comment_count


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

    @model_validator(mode="after")
    def _epistemic_contract(self) -> "Claim":
        """[P0 · PR #205] Doğrulayıcıda zorlanır, sessizce düzeltilmez.

        * ``unverified`` → ``confidence`` yok ya da 0.0 (kırmızı çizgi).
        * ``verified``/``observed``/``refuted``/``contested`` (kesin durumlar) en az
          bir ``evidence_ids``/``source_urls`` ister — kaynaksız kesin hüküm yoktur.
        * ``observation`` kaynaksız olamaz; kaynaksız LLM çıktısı
          ``inference``/``hypothesis`` olarak tiplenmelidir.
        * ``source_urls`` yalnız http(s) olabilir.
        """
        has_source = bool(self.evidence_ids or self.source_urls)
        if self.verification_state in _NO_CONFIDENCE_CLAIM_STATES and (self.confidence or 0.0) > 0.0:
            raise ValueError(f"{self.verification_state} claim cannot carry confidence > 0.0")
        if self.verification_state in _SOURCE_REQUIRED_CLAIM_STATES and not has_source:
            raise ValueError(f"{self.verification_state} claim requires evidence_ids or source_urls")
        if self.epistemic_type == "observation" and not has_source:
            raise ValueError(
                "observation claim requires evidence_ids or source_urls; "
                "unsourced output must be typed inference/hypothesis"
            )
        if any(not str(url).lower().startswith(("http://", "https://")) for url in self.source_urls):
            raise ValueError("source_urls must be http(s) URLs")
        return self

    @classmethod
    def build(cls, *, subject: str, predicate: str, value: str, **fields: Any) -> "Claim":
        """``claim_id``'yi (özne, yüklem, değer)'den türeterek iddia kurar."""
        return cls(
            claim_id=make_claim_id(subject, predicate, value),
            subject=subject,
            predicate=predicate,
            value=value,
            **fields,
        )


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
    calibration_version: str | None = Field(
        default=None,
        description="Identifier of the calibration method/version when confidence is populated.",
    )
    calibration_method: str | None = Field(
        default=None,
        description="How `confidence` was calibrated (e.g. 'isotonic:v1'); required when confidence is set.",
    )
    calibration_ref: str | None = Field(
        default=None,
        description="Optional pointer to the calibration dataset/report.",
    )
    source_metrics: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _validate_integrity(self) -> "EvidenceItem":
        _require_calibration(self.confidence, self.calibration_method, self.calibration_version)
        if self.window_start is not None and self.window_end is not None:
            ws = (
                self.window_start.replace(tzinfo=timezone.utc)
                if self.window_start.tzinfo is None
                else self.window_start.astimezone(timezone.utc)
            )
            we = (
                self.window_end.replace(tzinfo=timezone.utc)
                if self.window_end.tzinfo is None
                else self.window_end.astimezone(timezone.utc)
            )
            if ws > we:
                raise ValueError("window_start must not exceed window_end")

        if isinstance(self.source_metrics, dict):
            bad_keys = sorted(set(self.source_metrics).intersection(_FORBIDDEN_SOURCE_METRIC_KEYS))
            if bad_keys:
                raise ValueError(
                    f"source_metrics must not carry calibrated/verdict keys: {', '.join(bad_keys)}"
                )

        for ref in self.provenance_refs:
            clean = str(ref or "").strip()
            if clean.startswith("ev_"):
                if not _EVIDENCE_ID_RE.match(clean):
                    raise ValueError(f"Malformed evidence_id provenance_ref: {clean!r}")
                if clean == self.evidence_id:
                    raise ValueError("EvidenceItem cannot cite itself in provenance_refs")
        return self

    @property
    def is_grounded_observation(self) -> bool:
        """True only for concrete source-linked observations (never unreferenced LLM output)."""
        if self.epistemic_type != "observation":
            return False
        refs = [r for r in self.provenance_refs if isinstance(r, str) and r.strip()]
        if not refs:
            return False
        sc = self.scope or {}
        if sc.get("item_provenance") == "not_provided_by_agent_output":
            return False
        if sc.get("unreferenced_agent_assertion") is True:
            return False
        return True


class EvidenceTimelineEntry(StrictModel):
    """A type-gated, neutral view of one canonical item in temporal order.

    ``confidence`` ve kalibrasyon beyanı EvidenceItem'dan BİREBİR kopyalanır
    (eskiden çizelgede düşüyordu) ve aynı kalibrasyon sözleşmesine tabidir.
    """

    @model_validator(mode="after")
    def _confidence_requires_calibration(self) -> "EvidenceTimelineEntry":
        _require_calibration(self.confidence, self.calibration_method, self.calibration_version)
        return self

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
    calibration_version: str | None = None
    calibration_method: str | None = None
    calibration_ref: str | None = None
    provenance_grounded: bool = Field(
        default=False,
        description="True only when non-empty, non-dangling provenance_refs anchor this item to a concrete source.",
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
