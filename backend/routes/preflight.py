"""Hedef ön-kontrol (preflight) uç noktası: ``POST /api/target/preflight``.

Görev başlatılmadan önce URL/platform uygunluğunu, kasa kilidini ve veri
toplama kanallarının hazır olup olmadığını ``platform_registry`` ve
``_check_vault_interlock`` tek kaynaklarından ölçer.
"""

from __future__ import annotations

from typing import Any, Callable

from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from agent_core.services.platform_registry import (
    classify_profile_url,
    effective_scraper_type,
)
from backend.services.alternative_authorization import (
    grant_room_authorization,
    has_room_authorization,
    pending_authorization_is_fresh,
    room_operator_id,
)

__all__ = [
    "AlternativeAuthorizationPayload",
    "PreflightPayload",
    "register_alternative_authorization_routes",
    "register_preflight_routes",
]


class AlternativeAuthorizationPayload(BaseModel):
    client_id: str = Field(default="default", max_length=128)
    alternative: str
    approved: bool


class PreflightPayload(BaseModel):
    client_id: str = Field(default="default", max_length=128)
    url: str = Field(default="", max_length=2048)
    scraper_type: str = Field(default="cross", max_length=32)
    # [GENESIS G2] Ham metin modu: URL boşsa manual_text doluysa elverişli
    manual_text: str = Field(default="", max_length=64_000)


def _single_source_flag_env(name: str) -> bool:
    """Tek kaynak env kapısı okuma (``agent_core.capabilities.state.flag_enabled``)."""
    from agent_core.capabilities.state import flag_enabled

    try:
        return bool(flag_enabled(name))
    except Exception:  # fail-closed + görünür
        return False


def register_preflight_routes(
    app: Any,
    *,
    get_room: Callable[[str], dict],
    check_vault_interlock: Callable[[str], bool],
    flag_env: Callable[[str], bool] | None = None,
) -> None:
    """``POST /api/target/preflight`` rotasını kaydeder.

    ``flag_env`` verilmezse tek kaynak (``flag_enabled``) kullanılır — üçüncü
    bir bağımsız okuma üretilmez (K1 · 2026-11-21).
    """
    flag_reader = flag_env if callable(flag_env) else _single_source_flag_env

    @app.post("/api/target/preflight")
    async def api_target_preflight(req: PreflightPayload):
        raw_url = (req.url or "").strip()
        room = get_room(req.client_id)
        vault = room.get("vault") or {}
        operator_id = str(room.get("_owner") or "")
        cross_enabled = (
            bool(flag_reader("ENABLE_CROSS_PLATFORM"))
            or bool(vault.get("allow_cross_platform_fallback"))
            or has_room_authorization(
                room,
                alternative="cross_platform",
                url=raw_url,
                operator_id=operator_id,
            )
        )
        vault_unlocked = bool(check_vault_interlock(req.client_id))

        reasons: list[str] = []
        if not raw_url:
            reasons.append("MISSING_TARGET: Hedef URL veya kullanıcı adı boş.")
            scraper = "unsupported_web"
            classified = {"platform": "unknown", "sensor_id": None}
        else:
            scraper = effective_scraper_type(raw_url, req.scraper_type)
            classified = classify_profile_url(raw_url)
            if scraper == "unsupported_web":
                if not cross_enabled:
                    reasons.append(
                        "UNSUPPORTED_PLATFORM: Bu kurulumda yalnızca Instagram ve X doğrudan desteklenir (ENABLE_CROSS_PLATFORM=false)."
                    )
                else:
                    reasons.append(
                        "UNSUPPORTED_URL: Hedef URL desteklenen bir sosyal profil formatında değil."
                    )

        if not vault_unlocked:
            reasons.append("VAULT_LOCKED: Kasa kilitli; dış ağ/OSINT/kazıyıcı çıkışı kapalı.")

        has_llm = bool(
            vault.get("or_key")
            or vault.get("provider_keys_set")
            or vault.get("use_local")
        )
        channels = [
            {
                "channel": f"scraper.{scraper}",
                "ready": scraper != "unsupported_web" and vault_unlocked,
                "reason": (
                    ""
                    if (scraper != "unsupported_web" and vault_unlocked)
                    else ("vault_locked" if not vault_unlocked else "unsupported_platform")
                ),
            },
            {
                "channel": "osint.search",
                "ready": bool(vault.get("tavily") or vault.get("serpapi") or vault.get("exa")) and vault_unlocked,
                "reason": (
                    ""
                    if (bool(vault.get("tavily") or vault.get("serpapi") or vault.get("exa")) and vault_unlocked)
                    else ("vault_locked" if not vault_unlocked else "search_key_missing")
                ),
            },
            {
                "channel": "llm.gateway",
                "ready": has_llm,
                "reason": "" if has_llm else "no_vault_llm_key_or_local",
            },
        ]

        # [GENESIS G2] Ham metin modunda URL gerekmez: manual_text doluysa elverişli
        _manual_present = bool((req.manual_text or "").strip())
        eligible = (bool(raw_url) or _manual_present) and (scraper != "unsupported_web" or _manual_present) and (vault_unlocked or _manual_present)
        return {
            "eligible": eligible,
            "url": raw_url,
            "platform": "manual_text" if _manual_present else classified.get("platform", "unknown"),
            "scraper_type": scraper,
            "sensor_id": classified.get("sensor_id"),
            "cross_platform_enabled": cross_enabled,
            "vault_unlocked": vault_unlocked,
            "reasons": reasons,
            "channels": channels,
        }


def register_alternative_authorization_routes(
    app: Any,
    *,
    get_room: Callable[[str], dict],
    require_minor_clearance: Callable[[str], Any],
    require_vault_open: Callable[[str], Any],
    get_executor: Callable[[str], Any],
    check_vault_interlock: Callable[[str], bool],
    principal_getter: Callable[[], str | None],
    broadcast_log: Callable[[str, str, str], None],
    run_public_web_research: Callable[..., Any],
) -> None:
    """``POST /api/scraper/authorize-alternative`` rotasını kaydeder."""
    _require_minor_clearance = require_minor_clearance
    _require_vault_open = require_vault_open

    @app.post("/api/scraper/authorize-alternative")
    async def authorize_scraper_alternative(req: AlternativeAuthorizationPayload):
        if (blocked := _require_minor_clearance(req.client_id)) is not None:
            return blocked
        if (locked := _require_vault_open(req.client_id)) is not None:
            return locked
        room = get_room(req.client_id)
        pending = room.get("pending_alternative_authorization")
        if not pending:
            return {"status": "no_pending_authorization"}
        if (
            not req.approved
            or req.alternative == "decline"
            or req.alternative not in pending["alternatives"]
        ):
            room.pop("pending_alternative_authorization", None)
            return {"status": "declined"}
        if not pending_authorization_is_fresh(pending):
            room.pop("pending_alternative_authorization", None)
            return {"status": "authorization_expired"}

        operator_id = room_operator_id(room, principal_getter)
        pending_operator = str(pending.get("operator_id") or operator_id)
        if not operator_id or pending_operator != operator_id:
            return JSONResponse(
                {"status": "operator_mismatch", "error": {"code": "AUTHORIZATION_OPERATOR_MISMATCH"}},
                status_code=403,
            )

        if req.alternative == "cross_platform":
            granted = grant_room_authorization(
                room,
                alternative=req.alternative,
                url=str(pending.get("url") or ""),
                operator_id=operator_id,
                source_task_id=pending.get("task_id"),
            )
            if not granted:
                return {"status": "authorization_not_granted"}
            return {
                "status": "authorized",
                "alternative": req.alternative,
                "scope": "one_shot_exact_url_same_operator",
                "expires_in_seconds": 300,
            }

        if req.alternative == "public_web_search":
            executor = get_executor(req.client_id)
            research = await run_public_web_research(
                pending["url"],
                executor.search_engine,
                client_id=req.client_id,
                vault_locked_fn=lambda cid: not check_vault_interlock(cid),
            )
            room["web_research"] = research
            room.pop("pending_alternative_authorization", None)
            broadcast_log(
                req.client_id,
                "INFO",
                f"ALTERNATİF ARAŞTIRMA: {research['note']}",
            )
            return {
                "status": "research_completed",
                "alternative": req.alternative,
                "research": research,
            }

        room.pop("pending_alternative_authorization", None)
        return {"status": "authorized", "alternative": req.alternative}
