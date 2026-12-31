"""Extracted route module: forensics_and_memory (GENESIS G4 monolith split)."""

from __future__ import annotations

from typing import Any

import backend.api as _api

from backend.api import (  # noqa: E402
    BaseModel,
    Field,
    JSONResponse,
    Optional,
    Path,
    Request,
    TaskForbiddenError,
    _MAX_TASK_ID_LENGTH,
    importlib,
    logger,
    shutil,
)

from backend.routes.experimental_routes import (  # noqa: E402
    _implicit_operator_room,
)

from backend.routes.minor_gate import (  # noqa: E402
    _require_minor_clearance,
    _require_room_seal,
)

from backend.routes.vault_and_agents import (  # noqa: E402
    _check_vault_interlock,
)

async def api_task_changes(
    task_id: str = Path(min_length=1, max_length=_MAX_TASK_ID_LENGTH),
    client_id: str = "default",
):
    """[FAZ B · B7] Bu görev, aynı hedefin ÖNCEKİ taramasına göre ne değişti?

    Önceki kayıt yoksa `available:false` + `no_baseline` döner; fark
    UYDURULMAZ. Görev bitiminde parmak izi otomatik yazılır (broadcast_result).
    """
    try:
        _api.validate_identifier(task_id, field="task_id")
    except ValueError:
        return JSONResponse(
            {"error": {"code": "INVALID_TASK_ID", "message": "Invalid task identifier"}},
            status_code=400,
        )

    room = _api.get_room(client_id)
    if _api._task_access(task_id, room.get("_owner") or _api._get_principal()) == "forbidden":
        raise TaskForbiddenError(task_id)
    latest = room.get("latest_result") or {}
    if latest.get("task_id") == task_id and isinstance(latest.get("changes"), dict):
        return latest["changes"]

    executor = room.get("executor")
    if executor is None:
        return JSONResponse(
            {"error": {"code": "NO_EXECUTOR", "message": "Oda hazır değil"}},
            status_code=503,
        )
    from agent_core.services.change_tracker import build_snapshot, diff_snapshots, latest_before

    try:
        memory = executor.memory.get_task_memory(task_id)
    except Exception as exc:
        return JSONResponse(
            {
                "error": {
                    "code": "MEMORY_UNAVAILABLE",
                    "message": f"Görev belleği okunamadı: {type(exc).__name__}",
                }
            },
            status_code=409,
        )
    snapshot = build_snapshot(
        (memory or {}).get("evidence") or [],
        (memory or {}).get("target_profile") or {},
        task_id=task_id,
    )
    previous = latest_before(
        getattr(executor.memory, "storage_path", "./memory/"), snapshot.target, task_id
    )
    return diff_snapshots(previous, snapshot).model_dump()


async def api_task_graph(
    task_id: str = Path(min_length=1, max_length=_MAX_TASK_ID_LENGTH),
    client_id: str = "default",
):
    """[FAZ B · B4] Görevin kanıtından GERÇEK ilişki grafı.

    `HolographicResonanceMesh` artık rastgele düğüm üretmiyor: bu uçtan
    beslenir. Kanıt yoksa graf BOŞ döner (`available:false` + sebep) — arayüz
    boş graf için uydurma düğüm ÇİZMEZ.
    """
    try:
        _api.validate_identifier(task_id, field="task_id")
    except ValueError:
        return JSONResponse(
            {"error": {"code": "INVALID_TASK_ID", "message": "Invalid task identifier"}},
            status_code=400,
        )

    room = _api.get_room(client_id)
    if _api._task_access(task_id, room.get("_owner") or _api._get_principal()) == "forbidden":
        raise TaskForbiddenError(task_id)
    executor = room.get("executor")
    if executor is None:
        return JSONResponse(
            {"error": {"code": "NO_EXECUTOR", "message": "Oda hazır değil"}},
            status_code=503,
        )

    try:
        memory = executor.memory.get_task_memory(task_id)
    except Exception as exc:  # bozuk bellek gizlenmez
        logger.warning("graph: bellek okunamadı: %s", type(exc).__name__)
        return JSONResponse(
            {
                "error": {
                    "code": "MEMORY_UNAVAILABLE",
                    "message": f"Görev belleği okunamadı: {type(exc).__name__}",
                }
            },
            status_code=409,
        )

    from agent_core.services.graph_builder import graph_from_task_memory

    graph = graph_from_task_memory(memory, (memory or {}).get("target_profile"))
    payload = graph.model_dump()
    # [SESSİZ RET 2026-11-11] "Kanıt yok" tek başına yanıltıcıydı: görev hiç
    # ÇALIŞMAMIŞ olabilir (platform desteklenmiyor, çapraz OSINT kapalı,
    # kazıma altyapısı tükendi) ya da çalışıp kanıt üretememiş olabilir.
    # Depoya yazılan terminal durum buraya taşınır; arayüz nedeni gösterebilir.
    stored_status = (memory or {}).get("status")
    stored_reason = (memory or {}).get("halted_reason")
    payload["memory_state"] = (memory or {}).get("memory_state") or (
        "READY" if memory else "EMPTY"
    )
    if stored_status:
        payload["task_status"] = stored_status
    if stored_reason:
        payload["halted_reason"] = stored_reason
        # Kanıt yoksa ve görev terminal bir retle bittiyse "no_evidence" yerine
        # gerçek makine-okunur nedeni bildir.
        if not payload.get("available") and not payload.get("reason"):
            payload["reason"] = "terminal_reject"
    return payload


class CalibrationObservationPayload(BaseModel):
    """[FAZ B · B5] Elle ölçüm girişi: skor + (varsa) operatör etiketi."""

    score: float = Field(ge=0.0, le=1.0)
    scope: str = Field(default="quote", max_length=32)
    truth: Optional[bool] = None
    task_id: str = Field(default="", max_length=128)
    claim_id: str = Field(default="", max_length=128)
    note: str = Field(default="", max_length=200)


class CalibrationAdjudicationPayload(BaseModel):
    """[FAZ B · B5] Bir ölçüme operatörün etiket koyması (karar mercii operatör)."""

    observation_id: str = Field(min_length=1, max_length=64)
    truth: bool


async def api_memory_crystal(target: str = Path(min_length=1, max_length=128)):
    """[FAZ B · B2/B3] Hedefin KALICI hafıza kristali: kaç hatıra, hangi görevler.

    Görev bitince hafıza sıfırlanmıyor: kristal hedef başına yaşar. Yoksa
    `available:false` döner — geçmiş UYDURULMAZ.
    """
    from agent_core.services import memory_crystal

    return memory_crystal.summarize(target)


async def api_memory_recall(
    target: str = Path(min_length=1, max_length=128),
    query: str = "",
    k: int = 8,
    exclude_task_id: str = "",
):
    """[FAZ B · B2/B3] Kristalden ilgili hatıraları ÇEKER (deterministik vektör).

    Sorgu verilmezse hedefin kendi adıyla aranır. Sonuçta her hatıranın NEDEN
    seçildiği (benzerlik/tazelik/kanıt) açıkça yazar — gizli skor yok.
    """
    from agent_core.services import memory_crystal

    result = memory_crystal.recall(
        target,
        query or target,
        k=max(1, min(50, k)),
        exclude_task_id=exclude_task_id,
    )
    return result.model_dump()


async def api_telemetry_taste(limit: int = 20):
    """[FAZ C · C1] Jenerik yanıt telemetrisi: kaç yanıt DÜŞTÜ, neden düştü.

    Aspasia'nın dili artık bir prompt umudu değil, ölçülen bir katman:
    jenerik bulunan yanıt kullanıcıya çıkmaz ve buraya yazılır. Eşik aynı
    kalibrasyon disiplinine bağlıdır (`taste` kapsamı) — ölçülmeden değişmez.
    """
    from agent_core.services import taste_filter

    return taste_filter.telemetry_summary(limit=max(1, min(100, limit)))


async def api_calibration(scope: str = ""):
    """[FAZ B · B5] Eşik kalibrasyonunun GERÇEK durumu.

    Sabit 0.70 eşiğinin yerini alan ÖLÇÜLEN eşik burada görünür: kaynağı
    (`varsayılan` / `kalibre` / `elle_sabitleme`), güven aralığı, geri test
    tablosu ve güvenilirlik diyagramı. Veri yetersizse eşik DEĞİŞMEMİŞTİR ve
    bu açıkça yazar — "ölçülmüş gibi" yapılmaz.
    """
    from agent_core.services import threshold_calibration as calib

    scopes = [scope] if scope else [calib.SCOPE_QUOTE, calib.SCOPE_CONFIDENCE]
    return {
        "scopes": {name: calib.summary(scope=name) for name in scopes},
        "ledger": {
            "dir": calib.storage_dir(),
            "rows": len(calib.load()),
            "labeled": sum(1 for row in calib.load() if row.truth is not None),
        },
        "min_samples": calib.min_samples(),
    }


async def api_calibration_record(req: CalibrationObservationPayload):
    """[FAZ B · B5] Ledger'a ölçüm yaz (ham metin DEĞİL: yalnız skor + kimlik)."""
    from agent_core.services import threshold_calibration as calib

    obs = calib.record(
        req.score,
        scope=req.scope,
        matched=req.score >= calib.resolved_threshold(req.scope).value,
        task_id=req.task_id,
        claim_id=req.claim_id,
        truth=req.truth,
        note=req.note,
    )
    if obs is None:
        return JSONResponse(
            {
                "status": "not_recorded",
                "reason": "gözlem_kapali",
                "hint": "PINEAL_CALIB_OBSERVE=true",
            },
            status_code=409,
        )
    dumped = obs.model_dump()
    return {
        "status": "recorded",
        "id": obs.observation_id,
        "observation_id": obs.observation_id,
        "observation": dumped,
    }


async def api_calibration_adjudicate(req: CalibrationAdjudicationPayload):
    """[FAZ B · B5] Operatör bir ölçümü ETİKETLER: eşiği değiştiren veri budur."""
    from agent_core.services import threshold_calibration as calib

    if not calib.adjudicate(req.observation_id, req.truth):
        return JSONResponse(
            {"error": {"code": "OBSERVATION_NOT_FOUND", "message": "Kayıt bulunamadı"}},
            status_code=404,
        )
    return {
        "status": "adjudicated",
        "observation_id": req.observation_id,
        "truth": req.truth,
        "threshold": calib.summary(scope=calib.SCOPE_QUOTE),
    }


async def api_task_memory(
    task_id: str = Path(min_length=1, max_length=_MAX_TASK_ID_LENGTH),
    client_id: str = "default",
):
    """[FAZ B · B2/B3] Görevin hedefinin KALICI hafıza kristali.

    `HolographicResonanceMesh` grafi (B4) ve değişim raporu (B7) ile aynı
    desende: kanıt yoksa hafıza UYDURULMAZ (`available:false` + sebep).
    Hatıralar önceki taramalardan gelir; bu görevin kendi kanıtı hariçtir.
    """
    try:
        _api.validate_identifier(task_id, field="task_id")
    except ValueError:
        return JSONResponse(
            {"error": {"code": "INVALID_TASK_ID", "message": "Invalid task identifier"}},
            status_code=400,
        )

    room = _api.get_room(_implicit_operator_room(client_id))
    from backend.security.task_access import guard_task as _guard_task

    if not _guard_task(room, task_id, None):
        raise TaskForbiddenError(task_id)
    executor = room.get("executor")
    if executor is None:
        return JSONResponse(
            {"error": {"code": "NO_EXECUTOR", "message": "Oda hazır değil"}},
            status_code=503,
        )

    try:
        memory = executor.memory.get_task_memory(task_id)
    except Exception as exc:  # bozuk bellek gizlenmez
        logger.warning("memory crystal: bellek okunamadı: %s", type(exc).__name__)
        return JSONResponse(
            {
                "error": {
                    "code": "MEMORY_UNAVAILABLE",
                    "message": f"Görev belleği okunamadı: {type(exc).__name__}",
                }
            },
            status_code=409,
        )

    from agent_core.services import memory_crystal
    from agent_core.services.change_tracker import target_key

    storage = getattr(executor.memory, "storage_path", None)
    payload = memory or {}
    evidence = payload.get("evidence") or []
    profile = payload.get("target_profile") or {}
    if not isinstance(profile, dict):
        profile = {}

    target = target_key(profile, evidence if isinstance(evidence, list) else [])
    if not target:
        return {
            "available": False,
            "reason": "no_target",
            "machine_note": "KRİSTAL: hedef anahtarı yok — hatıra uydurulmadı.",
        }

    query = " ".join(str(profile.get(field) or "") for field in ("username", "name", "bio")).strip()
    summary = memory_crystal.summarize(target, base=storage)
    result = memory_crystal.recall(
        target, query or target, k=5, base=storage, exclude_task_id=str(task_id or "")
    )
    summary["recalled"] = [hit.model_dump() for hit in result.hits]
    summary["recall_note"] = result.machine_note
    return summary


# ---------------------------------------------------------------------------
# [FAZ D · D4] DİL: tespit deterministik (model/ağ yok), çeviri YEREL.
# Uydurma yok: sinyal yoksa etiket dönmez, motor yoksa çeviri dönmez.
# ---------------------------------------------------------------------------


class JuryVotePayload(BaseModel):
    """[FAZ D · D2] Yerel jüri oylaması: iddia + kanıt metni."""

    claim: str = Field(min_length=1, max_length=20000)
    evidence: str = Field(min_length=1, max_length=40000)
    client_id: str = Field(default="default", max_length=128)


async def api_jury_status():
    """[FAZ D · D2] Jürinin GERÇEK durumu: uç yerel mi, kaç BAĞIMSIZ koltuk,
    hangi kapı, yeter sayı. Model tanımlı değilse 'hazır' denmez."""
    from agent_core.services import local_jury

    return local_jury.status()


async def api_jury_vote(req: JuryVotePayload, request: Request):
    """[FAZ D · D2] Aynı kanıt yerel jüriye sorulur: kural açıkça döner."""
    from agent_core.capabilities.base import CapabilityContext
    from agent_core.capabilities.policy import PolicyState
    from agent_core.capabilities.registry import bootstrap
    from agent_core.capabilities.runner import CapabilityRunner
    from agent_core.services import local_jury

    _require_room_seal(req.client_id)
    if (blocked := _require_minor_clearance(req.client_id, subject=req.claim)) is not None:
        return blocked
    if not _api.rate_limit(f"jury:{_api._rate_identity(request)}", "jury"):
        return JSONResponse({"error": {"code": "RATE_LIMITED", "message": "Çok fazla jüri isteği"}}, status_code=429)

    runner = CapabilityRunner(registry=bootstrap())
    state = PolicyState(
        enabled_flags={local_jury.GATE: _api._flag_env(local_jury.GATE)},
        vault_locked=not _check_vault_interlock(req.client_id),
        rate_ok=True,
    )
    result = await runner.run(
        "verifier.jury.local",
        CapabilityContext(subject=req.claim, params={"evidence": req.evidence}),
        state=state,
    )
    notes = dict(result.notes or {})
    payload = {
        "available": bool(result.available),
        "denied_by": result.denied_by,
        "reason": result.unavailable_reason,
        "verdict": notes.get("verdict", ""),
        "rule": notes.get("rule", ""),
        "consensus": bool(notes.get("consensus", False)),
        "seats_run": notes.get("seats_run", 0),
        "counted": notes.get("counted", 0),
        "quorum_required": notes.get("quorum_required", 1),
        "tally": notes.get("tally", {}),
        "dissent": notes.get("dissent", []),
        "seat_errors": notes.get("seat_errors", {}),
        "seats": notes.get("seats", []),
        "endpoint": notes.get("endpoint", ""),
        "machine_note": notes.get("machine_note", ""),
        "evidence_ids": [item.evidence_id for item in result.items],
    }
    if result.denied_by:
        _api.broadcast_log(req.client_id, "WARNING", f"JÜRİ: oylama engellendi — kapı:{result.denied_by}")
    elif payload["consensus"]:
        _api.broadcast_log(
            req.client_id,
            "INFO",
            f"JÜRİ: {payload['verdict']} ({payload['rule']}, {payload['counted']} koltuk)",
        )
    else:
        _api.broadcast_log(
            req.client_id,
            "INFO",
            f"JÜRİ: konsensüs yok — {payload['rule'] or payload['reason']} (karar iddia edilmedi)",
        )
    return payload


class MediaAnalyzePayload(BaseModel):
    """[FAZ D · D3] Medya adli hattı: kaynak (URL/yol) + modlar."""

    source: str = Field(min_length=1, max_length=2048)
    client_id: str = Field(default="default", max_length=128)
    modes: list[str] = Field(default_factory=lambda: ["fetch", "frames"])
    sample_every: int = Field(default=5, ge=1, le=120)
    top_k: int = Field(default=3, ge=1, le=20)


#: Mod başına yanıtta taşınan kanıt satırı tavanı.
MAX_MEDIA_EVIDENCE = 25

_MEDIA_MODES = {
    "fetch": "sensor.media.fetch",
    "frames": "analyzer.media.frames",
    "transcript": "extractor.media.transcript",
    "similarity": "analyzer.media.similarity",
}


async def api_media_status():
    """[FAZ D · D3] Medya hattının GERÇEK durumu: hangi araç var, hangi mod hazır.

    ffmpeg/yt-dlp/whisper yoksa "hazır" denmez; sebep makine-okunur.
    """
    from agent_core.capabilities import bootstrap
    from agent_core.services import media_forensics

    registry = bootstrap()
    rows = []
    for mode, cap_id in _MEDIA_MODES.items():
        cap = registry.get(cap_id)
        availability = cap.availability()
        rows.append(
            {
                "mode": mode,
                "capability_id": cap_id,
                "available": availability.available,
                "reason": availability.reason,
                "gates": sorted(cap.gates),
            }
        )
    return {
        "gate": media_forensics.GATE,
        "media_dir": str(media_forensics.media_dir()),
        "tools": {
            "yt-dlp": bool(shutil.which("yt-dlp")),
            "ffmpeg": bool(shutil.which("ffmpeg")),
            "opencv": bool(importlib.util.find_spec("cv2")),
            "transcribe_engine": media_forensics.resolve_engine()[0] or "",
        },
        "transcribe_engine_reason": media_forensics.resolve_engine()[1],
        "modes": rows,
        "any_available": any(row["available"] for row in rows),
    }


async def api_media_analyze(req: MediaAnalyzePayload, request: Request):
    """[FAZ D · D3] Medyayı omurgadan işler: indir · kare kare ölç · yazıya dök · eşleştir."""
    from agent_core.capabilities.base import CapabilityContext
    from agent_core.capabilities.policy import PolicyState
    from agent_core.capabilities.registry import bootstrap
    from agent_core.capabilities.runner import CapabilityRunner
    from agent_core.services import media_forensics

    _require_room_seal(req.client_id)
    if (blocked := _require_minor_clearance(req.client_id, subject=req.source)) is not None:
        return blocked
    if not _api.rate_limit(f"media:{_api._rate_identity(request)}", "media"):
        return JSONResponse({"error": {"code": "RATE_LIMITED", "message": "Çok fazla medya isteği"}}, status_code=429)

    wanted = [str(m).strip().lower() for m in (req.modes or [])]
    unknown = [m for m in wanted if m not in _MEDIA_MODES]
    if unknown:
        return JSONResponse(
            {"error": {"code": "UNKNOWN_MODE", "message": f"Bilinmeyen mod: {', '.join(unknown)}"}},
            status_code=400,
        )
    if not wanted:
        wanted = ["fetch", "frames"]

    runner = CapabilityRunner(registry=bootstrap())
    state = PolicyState(
        enabled_flags={media_forensics.GATE: _api._flag_env(media_forensics.GATE)},
        vault_locked=not _check_vault_interlock(req.client_id),
        rate_ok=True,
    )

    results: dict[str, Any] = {}
    for mode in wanted:
        cap_id = _MEDIA_MODES[mode]
        result = await runner.run(
            cap_id,
            CapabilityContext(
                subject=req.source,
                params={
                    "source": req.source,
                    "sample_every": req.sample_every,
                    "top_k": req.top_k,
                },
            ),
            state=state,
        )
        results[mode] = {
            "capability_id": cap_id,
            "available": bool(result.available),
            "denied_by": result.denied_by,
            "reason": result.unavailable_reason,
            "evidence": [
                {
                    "evidence_id": item.evidence_id,
                    "epistemic_type": item.epistemic_type,
                    "measurement_layer": (
                        "semantic_inference" if item.epistemic_type == "inference" else "technical_measurement"
                    ),
                    "source_engine": item.source_engine,
                    "content": item.content[:400],
                    "provenance_refs": list(item.provenance_refs)[:5],
                }
                for item in result.items[:MAX_MEDIA_EVIDENCE]
            ],
            "notes": dict(result.notes or {}),
        }
        if result.denied_by:
            _api.broadcast_log(req.client_id, "WARNING", f"MEDYA: {mode} engellendi — kapı:{result.denied_by}")
        elif not result.available:
            _api.broadcast_log(req.client_id, "WARNING", f"MEDYA: {mode} hazır değil — {result.unavailable_reason}")
        else:
            _api.broadcast_log(req.client_id, "INFO", f"MEDYA: {mode} tamam — {len(result.items)} kanıt")

    return {
        "source": req.source,
        "gate": media_forensics.GATE,
        "modes": results,
        "evidence_total": sum(len(r["evidence"]) for r in results.values()),
    }


# [API-BÖLME 8] /api/report/* uçları backend/routes/reports.py modülüne taşındı.

from backend.routes.company import (  # noqa: E402,F401 (API-BÖLME 7: yeniden ihraç, dış sözleşme)
    CompanyScanPayload,
    _COMPANY_MODES,
    register_company_routes,
)


async def api_mcp_status(client_id: str = "default"):
    """[FAZ D · D1] MCP ihracının GERÇEK durumu: kaç yetenek araç olarak açık,
    hangi sürümler konuşuluyor, kasa mandalı ne durumda.

    Yetenek sayısı ``CapabilityRegistry``den okunur (ikinci envanter yok);
    kasa durumu ``_check_vault_interlock`` ile ``/api/initiate`` ile AYNI
    kapıdan gelir. Bu uç hiçbir yeteneği KOŞTURMAZ; yalnızca rapor eder.
    """
    from agent_core.mcp import protocol as _mcp_protocol
    from agent_core.mcp.tools import build_tools

    try:
        from agent_core.capabilities import bootstrap as _caps_bootstrap

        registry = _caps_bootstrap()
        capabilities = len(registry.ids())
        tools = len(build_tools(registry)) + 1  # + pineal_status (sunucunun kendi aracı)
    except Exception as exc:  # envanter okunamazsa uydurma sayı dönmez
        logger.warning("MCP durumu okunamadı: %s", type(exc).__name__)
        return JSONResponse(
            {"available": False, "reason": f"registry_error:{type(exc).__name__}"},
            status_code=503,
        )

    unlocked = _check_vault_interlock(client_id)
    try:
        from agent_core.mcp.state_bridge import limiter_from_env

        limiter = limiter_from_env()
        rate_limit = {"limit": limiter.limit, "window_seconds": limiter.window}
    except Exception:  # pragma: no cover - savunma
        rate_limit = {}
    from agent_core.mcp.server import server_version

    return {
        "available": True,
        "transport": "stdio",
        "command": "python -m agent_core.mcp",
        "capabilities": capabilities,
        "tools": tools,
        "server_version": server_version(),
        "protocol_current": _mcp_protocol.PROTOCOL_VERSION,
        "protocol_supported": list(_mcp_protocol.SUPPORTED_PROTOCOL_VERSIONS),
        "vault_locked": not unlocked,
        "rate_limit": rate_limit,
        "skills_dir": "skills",
        "gate": "vault",
        "message": (
            "MCP açık — her yetenek araç olarak yayınlanıyor; çağrılar aynı "
            "kapılardan geçer."
            if unlocked
            else "MCP araçları KİLİTLİ — kasa kapalıyken hiçbir yetenek koşmaz."
        ),
    }


def register_forensics_and_memory_routes(app: Any) -> None:
    app.get('/api/tasks/{task_id}/changes')(api_task_changes)
    app.get('/api/tasks/{task_id}/graph')(api_task_graph)
    app.get('/api/memory/{target}')(api_memory_crystal)
    app.get('/api/memory/{target}/recall')(api_memory_recall)
    app.get('/api/telemetry/taste')(api_telemetry_taste)
    app.get('/api/calibration')(api_calibration)
    app.post('/api/calibration/observations')(api_calibration_record)
    app.post('/api/calibration/adjudicate')(api_calibration_adjudicate)
    app.get('/api/tasks/{task_id}/memory')(api_task_memory)
    app.get('/api/jury/status')(api_jury_status)
    app.post('/api/jury/vote')(api_jury_vote)
    app.get('/api/media/status')(api_media_status)
    app.post('/api/media/analyze')(api_media_analyze)
    app.get('/api/mcp/status')(api_mcp_status)
