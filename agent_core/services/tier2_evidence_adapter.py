"""Narrow canonicalization for semantically explicit agent-output fields.

This is not a generic agent-output-to-evidence converter. Only fields listed
below are classified. Unsupported claims, mixed heuristic signals, free-form
summaries, and unknown agents remain in their original agent records.

Tier-2 items may lack source-native status or item-level source references.
Those values remain absent; the adapter never fabricates them. An
agent-labeled observation WITHOUT item-level references is typed
``inference`` (never promoted to ``observation`` / ``[GÖZLEM]``).
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from agent_core.domain.evidence_models import EvidenceItem, EpistemicType

_SCHEMA_VERSION = "tier2-evidence-adapter-v1"


def _stable_id(
    *,
    agent_name: str,
    field_path: str,
    epistemic_type: EpistemicType,
    content: str,
    scope: dict[str, Any],
) -> str:
    identity = {
        "schema_version": _SCHEMA_VERSION,
        "agent_name": agent_name,
        "field_path": field_path,
        "epistemic_type": epistemic_type,
        "content": content,
        "scope": scope,
    }
    canonical = json.dumps(
        identity,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return "ev_" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:20]


def _payload(result: Any) -> dict[str, Any] | None:
    if hasattr(result, "model_dump"):
        dumped = result.model_dump(mode="json")
        return dumped if isinstance(dumped, dict) else None
    return result if isinstance(result, dict) else None


_RECLASSIFIED_NOTE = (
    "Agent-labeled observation without item-level provenance; treated as an "
    "unverified inference, not an observed event."
)


def _observation_value(value: Any) -> tuple[str, list[str]] | None:
    """``observations[i]`` → (metin, kaynak referansları).

    Düz string LLM çıktısıdır ve referans taşımaz. Yapılandırılmış girdi
    (``{"text"|"content": str, "provenance_refs": [str, ...]}``) ise yalnız
    boş olmayan referans listesiyle kaynak-bağlı sayılır.
    """
    if isinstance(value, str):
        return (value, []) if value.strip() else None
    if isinstance(value, dict):
        text = value.get("text") if isinstance(value.get("text"), str) else value.get("content")
        if not isinstance(text, str) or not text.strip():
            return None
        raw_refs = value.get("provenance_refs")
        refs = [
            ref.strip() for ref in raw_refs
            if isinstance(ref, str) and ref.strip()
        ] if isinstance(raw_refs, list) else []
        return text, refs
    return None


def _make_item(
    *,
    agent_name: str,
    field_path: str,
    epistemic_type: EpistemicType,
    content: str,
    scope: dict[str, Any],
    provenance_refs: list[str] | None = None,
) -> EvidenceItem:
    clean_content = content.strip()
    return EvidenceItem(
        evidence_id=_stable_id(
            agent_name=agent_name,
            field_path=field_path,
            epistemic_type=epistemic_type,
            content=clean_content,
            scope=scope,
        ),
        epistemic_type=epistemic_type,
        source_engine=agent_name,
        source_status=None,
        content=clean_content,
        provenance_refs=list(provenance_refs or []),
        scope=scope,
        observed_at=None,
        window_start=None,
        window_end=None,
        # Agent confidence is not treated as calibrated evidence confidence.
        confidence=None,
        source_metrics=None,
    )


def canonicalize_tier2_output(agent_name: str, result: Any) -> list[EvidenceItem]:
    """Return only explicit, allowlisted Tier-2 fields as typed items.

    The allowlist deliberately stops at the field-level semantic distinction:
    ``human_behavior.observations`` are agent-labeled observations,
    ``possible_interpretations`` and ``alternative_interpretations`` are
    inferences, and ``resonance_calc.recommended_approach`` is strategy.
    No free-form field is promoted based on its wording or content.

    [P0 · EPİSTEMİK KAPI] Ajanın "observation" etiketi tek başına GÖZLEM
    yapmaz: item-level ``provenance_refs`` boşsa kayıt ``inference`` olarak
    tiplenir (``scope.reclassified_from = "observation"``). Yalnız boş olmayan
    referans listesi taşıyan yapılandırılmış girdi ``observation`` kalır.
    """
    data = _payload(result)
    if data is None or data.get("data_confidence") is not True:
        return []

    items: list[EvidenceItem] = []
    if agent_name == "human_behavior":
        for field_name, epistemic_type in (
            ("observations", "observation"),
            ("possible_interpretations", "inference"),
            ("alternative_interpretations", "inference"),
        ):
            values = data.get(field_name)
            if not isinstance(values, list):
                continue
            for index, value in enumerate(values):
                refs: list[str] = []
                if field_name == "observations":
                    parsed = _observation_value(value)
                    if parsed is None:
                        continue
                    text, refs = parsed
                else:
                    if not isinstance(value, str) or not value.strip():
                        continue
                    text = value
                item_type: EpistemicType = epistemic_type
                scope = {
                    "canonicalization": _SCHEMA_VERSION,
                    "field_path": f"{field_name}[{index}]",
                    "item_provenance": (
                        "agent_supplied_refs_unverified" if refs else "not_provided_by_agent_output"
                    ),
                    "status_semantics": "source status unavailable; not synthesized",
                }
                if not refs:
                    # [main · FAZ 1.5] Kaynaksız ajan iddiası her tüketicide
                    # (zaman çizelgesi, agregatör, rapor, kristal, hüküm) aynı
                    # bayrakla tanınır; tip yeniden sınıflandırması bunun üstüne gelir.
                    scope["unreferenced_agent_assertion"] = True
                if epistemic_type == "observation" and not refs:
                    item_type = "inference"
                    scope["reclassified_from"] = "observation"
                    scope["reclassification_reason"] = "missing_item_provenance"
                    scope["epistemic_note"] = _RECLASSIFIED_NOTE
                elif epistemic_type == "observation":
                    scope["epistemic_note"] = (
                        "Agent-labeled observation with agent-supplied references; "
                        "not independently verified."
                    )
                else:
                    scope["epistemic_note"] = (
                        "Agent interpretation; unverified and not an observed event or established cause."
                    )
                items.append(
                    _make_item(
                        agent_name=agent_name,
                        field_path=f"{field_name}[{index}]",
                        epistemic_type=item_type,
                        content=text,
                        scope=scope,
                        provenance_refs=refs,
                    )
                )
        # unsupported_claims and micro_signals are intentionally not mapped:
        # the former is explicitly unsupported, while the latter mixes
        # heuristic labels and measurements without item-level provenance.
        return items

    if agent_name == "resonance_calc":
        recommendation = data.get("recommended_approach")
        if not isinstance(recommendation, str) or not recommendation.strip():
            return []
        state = data.get("state")
        scope = {
            "canonicalization": _SCHEMA_VERSION,
            "field_path": "recommended_approach",
            "item_provenance": "input_field_names_only; no direct source citation",
            "decision_state": state if state in {"confirmed", "contradicted", "inference_gap"} else None,
            "not_factual_evidence": True,
            "epistemic_note": "Agent recommendation/strategy; not a factual claim.",
        }
        return [
            _make_item(
                agent_name=agent_name,
                field_path="recommended_approach",
                epistemic_type="strategy",
                content=recommendation,
                scope=scope,
            )
        ]

    return []
