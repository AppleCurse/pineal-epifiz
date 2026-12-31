"""GENESIS G2.2 — Pineal Deterministic Intelligence API rotası.

``POST /api/analyze/deterministic``:
    * 0 LLM çağrısı + 0 dış ağ çıkışı (``ZeroLLMGatewayGuard`` + ``ZeroEgressGuard``).
    * Kasa kilitliyken dahi çalışır (``VAULT_EGRESS_EXEMPT_ROUTES`` içinde — dış
      ağ çıkışı olmadığı için).
    * Güvenlik kapıları TAVİZSİZ uygulanır: RateLimit -> MinorGate (451) ->
      ConsentGate (423) -> TaskOwnership kaydı.
"""

from __future__ import annotations

import uuid
from typing import Any, Callable

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from agent_core.pipeline.deterministic_core import run_deterministic_intelligence
from agent_core.services import report_factory
from agent_core.services.archive_ingestion import ArchiveParseError, parse_archive_payload
from backend.security.task_access import record_new_task

__all__ = ["DeterministicAnalyzePayload", "register_deterministic_routes"]


class DeterministicAnalyzePayload(BaseModel):
    client_id: str = Field(default="default", max_length=128)
    subject: str = Field(default="", max_length=200)
    target_profile: dict[str, Any] | None = None
    archive_text: str | None = Field(default=None, max_length=5_000_000)
    archive_payload: Any = None
    archive_filename: str = Field(default="", max_length=255)
    archive_format: str = Field(default="", max_length=64)
    visual_evidence: dict[str, Any] | None = None
    previous_snapshot: dict[str, Any] | None = None
    subject_declared_minor: bool = False
    subject_consent_declared: bool = False
    build_report: bool = False
    report_formats: list[str] = Field(default_factory=lambda: ["markdown", "pdf"])


def register_deterministic_routes(
    app: Any,
    *,
    get_room: Callable[[str], dict],
    rate_limit: Callable[[str, str], bool],
    rate_identity: Callable[[Request], str],
    require_minor_clearance: Callable[..., Any],
    require_subject_consent: Callable[[Any, str], Any],
    implicit_operator_room: Callable[[str | None], str],
) -> None:
    @app.post("/api/analyze/deterministic")
    async def analyze_deterministic(payload: DeterministicAnalyzePayload, request: Request):
        if not rate_limit(rate_identity(request), "deterministic"):
            return JSONResponse(
                {"error": {"code": "RATE_LIMITED", "message": "Çok fazla deterministik analiz isteği."}},
                status_code=429,
            )

        if payload.subject_declared_minor:
            return JSONResponse(
                {
                    "error": {
                        "code": "MINOR_PROTECTION_BLOCKED",
                        "message": "18 yaş altı özne için deterministik analiz de dahil hiçbir işlem yapılamaz.",
                    }
                },
                status_code=451,
            )

        if (blocked := require_minor_clearance(
            payload.client_id if payload.client_id != "default" else None
        )) is not None:
            return blocked

        if (consent_err := require_subject_consent(
            payload.subject_consent_declared, "deterministik istihbarat analizi"
        )) is not None:
            return consent_err

        room_id = implicit_operator_room(payload.client_id)
        room = get_room(room_id)  # Oda sahipliği / mühür denetimi

        profile: dict[str, Any]
        if payload.archive_text is not None or payload.archive_payload is not None:
            try:
                raw = payload.archive_text if payload.archive_text is not None else payload.archive_payload
                profile = parse_archive_payload(
                    raw,
                    filename=payload.archive_filename,
                    format_hint=payload.archive_format,
                    username=payload.subject,
                )
            except ArchiveParseError as exc:
                return JSONResponse(
                    {"error": {"code": "INVALID_ARCHIVE", "message": str(exc)}},
                    status_code=400,
                )
        else:
            profile = dict(payload.target_profile or {})

        task_id = f"det_{uuid.uuid4().hex[:12]}"
        record_new_task(room, task_id, None)

        subject_name = str(payload.subject or profile.get("username") or task_id).strip()
        result = await run_deterministic_intelligence(
            profile,
            visual_evidence=payload.visual_evidence,
            previous_snapshot=payload.previous_snapshot,
            subject_id=subject_name,
        )
        result["task_id"] = task_id

        if payload.build_report and result.get("status") == "completed":
            pkg = report_factory.build_report(
                result.get("evidence_chain") or [],
                title=f"Pineal Deterministic Report — {subject_name}",
                subject=subject_name,
                formats=payload.report_formats,
                wave_engines=result.get("wave_engines"),
                life_rupture=result.get("life_rupture"),
            )
            if pkg.available:
                manifest_name = pkg.manifest_path.split("/")[-1] if pkg.manifest_path else ""
                if manifest_name:
                    record_new_task(room, f"report:{manifest_name}", None)
                    record_new_task(room, f"report_file:{manifest_name}", None)
                for art in pkg.artifacts:
                    if art.available and art.name:
                        record_new_task(room, f"report_file:{art.name}", None)
                result["report_package"] = {
                    "manifest_name": manifest_name,
                    "manifest_sha256": pkg.manifest_sha256,
                    "attestation": pkg.notes.get("attestation"),
                    "artifacts": [
                        {
                            "name": a.name,
                            "available": a.available,
                            "sha256": a.sha256,
                            "bytes": a.bytes,
                            "reason": a.reason,
                        }
                        for a in pkg.artifacts
                    ],
                }

        return result
