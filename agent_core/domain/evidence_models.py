"""Canonical, epistemically typed evidence contract.

The contract preserves what a source actually emitted. It deliberately keeps
engine scores separate from calibrated confidence; consumers must not infer a
probability from a numeric source metric.
"""

from __future__ import annotations

import hashlib
import unicodedata
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import ConfigDict, Field, model_validator

from agent_core.domain.pillar_models import EvidenceStatus, StrictModel


EpistemicType = Literal["observation", "absence", "inference", "strategy"]
TimelineEpistemicType = Literal["observation", "absence", "inference"]
TemporalBasis = Literal["observed_at", "window_start", "window_end", "undated"]

#: Kanonik iddia epistemik tipi. ``declaration`` = hedefin KENDİ beyanı
#: (bio/başlık/kategori: "Oyuncu"); gözlem DEĞİLDİR, doğrulama bekler.
#: ``hypothesis`` = kaynaksız LLM çıktısı gibi test edilmemiş önerme.
ClaimEpistemicType = Literal[
    "observation", "declaration", "absence", "inference", "hypothesis", "strategy"
]
#: Doğrulama durumu. ``UNVERIFIED`` ve ``UNKNOWN`` güven TAŞIYAMAZ (0.0).
VerificationState = Literal[
    "VERIFIED", "OBSERVED", "CONTRADICTED", "REFUTED", "UNVERIFIED", "UNKNOWN"
]
_NO_CONFIDENCE_STATES = frozenset({"UNVERIFIED", "UNKNOWN"})
_SOURCE_REQUIRED_STATES = frozenset({"VERIFIED", "OBSERVED", "CONTRADICTED", "REFUTED"})


class _CalibrationMixin(StrictModel):
    """Güven alanı YALNIZ kalibrasyon beyanıyla birlikte taşınabilir."""

    confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Calibrated confidence only; source scores must remain in source_metrics.",
    )
    calibration_method: str | None = Field(
        default=None,
        description="How `confidence` was calibrated (e.g. 'isotonic:v1'); required when confidence is set.",
    )
    calibration_ref: str | None = Field(
        default=None,
        description="Optional pointer to the calibration dataset/report.",
    )

    @model_validator(mode="after")
    def _confidence_requires_calibration(self):
        if self.confidence is not None and not (self.calibration_method or "").strip():
            raise ValueError(
                "confidence requires calibration_method: uncalibrated scores belong in source_metrics"
            )
        return self


class EvidenceItem(_CalibrationMixin):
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
    source_metrics: dict[str, Any] | None = None


class EvidenceTimelineEntry(_CalibrationMixin):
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
    source_metrics: dict[str, Any] | None = None
    # confidence / calibration_method / calibration_ref: _CalibrationMixin'den
    # gelir ve EvidenceItem'dan BİREBİR kopyalanır (eskiden çizelgede düşüyordu).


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


# --------------------------------------------------------------------------- #
# [P0] Kanonik iddia (Claim) ve örneklem penceresi (SamplingWindow)
# --------------------------------------------------------------------------- #

def normalize_claim_text(value: str) -> str:
    """NFKC + casefold + boşluk sadeleştirme (iddia kimliği ve eşleme için)."""
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return " ".join(text.split())


_claim_norm = normalize_claim_text


def make_claim_id(subject: str, predicate: str, value: str) -> str:
    """Deterministik iddia kimliği: aynı (özne, yüklem, değer) → aynı kimlik.

    Ajanlar arası tekilleştirmenin temelidir; büyük/küçük harf ve boşluk
    farkı kimliği değiştirmez.
    """
    identity = "\x00".join((_claim_norm(subject), _claim_norm(predicate), _claim_norm(value)))
    return "clm_" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]


class Claim(StrictModel):
    """Tek, kaynak-bağlı ve epistemik olarak tiplenmiş iddia.

    Sözleşme (doğrulayıcıda zorlanır, sessizce düzeltilmez):
      * ``verification_state`` ∈ {UNVERIFIED, UNKNOWN} → ``confidence == 0.0``.
      * ``VERIFIED/OBSERVED/CONTRADICTED/REFUTED`` en az bir ``evidence_ids``
        veya ``source_urls`` girdisi ister — kaynaksız kesin hüküm yoktur.
      * ``epistemic_type == "observation"`` kaynaksız olamaz; kaynaksız LLM
        çıktısı ``inference``/``hypothesis`` olarak tiplenmelidir.
      * ``CONTRADICTED`` en az bir ``conflict_ids`` ya da kaynak taşır.
    """

    claim_id: str = Field(pattern=r"^clm_[0-9a-f]{20}$")
    subject: str = Field(min_length=1)
    predicate: str = Field(min_length=1)
    value: str = Field(min_length=1)
    epistemic_type: ClaimEpistemicType
    verification_state: VerificationState = "UNVERIFIED"
    evidence_ids: list[str] = Field(default_factory=list)
    source_urls: list[str] = Field(default_factory=list)
    conflict_ids: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _epistemic_contract(self):
        has_source = bool(self.evidence_ids or self.source_urls)
        if self.verification_state in _NO_CONFIDENCE_STATES and self.confidence > 0.0:
            raise ValueError(
                f"{self.verification_state} claim cannot carry confidence > 0.0"
            )
        if self.verification_state in _SOURCE_REQUIRED_STATES and not has_source:
            raise ValueError(
                f"{self.verification_state} claim requires evidence_ids or source_urls"
            )
        if self.epistemic_type == "observation" and not has_source:
            raise ValueError(
                "observation claim requires evidence_ids or source_urls; "
                "unsourced output must be typed inference/hypothesis"
            )
        if any(not url.lower().startswith(("http://", "https://")) for url in self.source_urls):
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


def _aware(ts: datetime) -> datetime:
    return ts.replace(tzinfo=timezone.utc) if ts.tzinfo is None else ts.astimezone(timezone.utc)


class SamplingWindow(StrictModel):
    """Bir analizin GERÇEKTE gördüğü örneklemin dürüst tarifi.

    ``coverage_ratio`` serbest bir alan değildir: ``posts_captured /
    total_posts_declared`` ile tutarlı olmak ZORUNDADIR (beyan yoksa ``None``).
    Ör. 439 gönderili profilden 12 gönderi görüldüyse oran 0.027'dir ve
    tüketiciler (strata/void) bu pencerede ``OBSERVED`` basmamalıdır.
    """

    total_posts_declared: int | None = Field(default=None, ge=0)
    posts_captured: int = Field(ge=0)
    coverage_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    earliest_ts: datetime | None = None
    latest_ts: datetime | None = None
    has_pinned_outlier: bool = False
    is_contiguous: bool = False

    @model_validator(mode="after")
    def _consistent(self):
        expected = self.expected_ratio(self.total_posts_declared, self.posts_captured)
        if expected is None:
            if self.coverage_ratio is not None:
                raise ValueError("coverage_ratio requires a positive total_posts_declared")
        elif self.coverage_ratio is None or abs(self.coverage_ratio - expected) > 1e-6:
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
    ) -> "SamplingWindow":
        stamps = sorted(_aware(t) for t in (timestamps or []) if isinstance(t, datetime))
        return cls(
            total_posts_declared=total_posts_declared,
            posts_captured=posts_captured,
            coverage_ratio=cls.expected_ratio(total_posts_declared, posts_captured),
            earliest_ts=stamps[0] if stamps else None,
            latest_ts=stamps[-1] if stamps else None,
            has_pinned_outlier=has_pinned_outlier,
            is_contiguous=is_contiguous,
        )

    def is_low_power(self, *, min_posts: int = 30, min_ratio: float = 0.25) -> bool:
        """Örneklem istatistiksel hüküm için zayıf mı? (P2 motorları kullanır)."""
        if self.posts_captured < min_posts:
            return True
        if self.coverage_ratio is not None and self.coverage_ratio < min_ratio:
            return True
        return False
