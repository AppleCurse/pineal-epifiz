"""FastAPI yüzeyi — HTTP, WS ve OpenAI-uyumlu uçların TEK montaj noktası.

Kapsam (büyük API montaj modülü; bilinçli olarak satır tavanına tabidir):
  * **Yaşam döngüsü**: ``lifespan`` açılışta bağımlılık sağlığını denetler
    (``check_startup_dependencies``), üretimde fail-closed kapıları uygular.
  * **Güvenlik**: kimlik doğrulama middleware'i, oda (room) sahipliği ve
    görev sahipliği kapıları, gövde boyutu tavanı (``backend/middleware``),
    hız sınırı kovaları (``_RateBucket``, kayar pencere + TTL süpürme), CORS
    allowlist (``PINEAL_ALLOWED_ORIGINS``).
  * **Kasa (vault) mandalı**: anahtar malzemesi yalnız GERÇEK sırla "açık"
    sayılır (``_is_real_key``/``_vault_file_has_key_material``); placeholder
    metin asla kasa açmaz.
  * **Odalar**: oda başına yürütücü, kasa, tarayıcı ve görev kayıtları;
    TTL + tavan + budama ile geri kazanım (``_prune_room_stale_state``).
  * **Gerçek zamanlı**: ``/ws/{client_id}`` telemetrisi (``backend/routes/websocket.py``),
    kuyruk/bırakma sayaçları; çerçeve hatası sessiz yutulmaz.
  * **OpenAI uyumluluğu**: ``/v1/models`` ve ``/v1/chat/completions`` (stream
    dahil) UnifiedRouter üzerinden; hata gövdesi OpenAI biçimindedir.
  * **Özellik uçları**: tarayıcı oturumu, deney motorları (maigret/holehe/crawl/
    shadow/media/jury/report/company/mcp/language/speech), kalibrasyon,
    ASPASIA, destek akışı (``/api/support/*`` — ``backend/routes/support.py``),
    görev geçmişi (``backend/routes/tasks.py``).

Ayrıştırma durumu: yeni uçlar monoliti büyütmesin diye modül tavanı bir testle
sayılır (``tests/unit/test_api_monolith_ratchet.py``); bölünen parçalar
``backend/routes/`` ve ``backend/security/`` altındadır.

Test: ``tests/unit/test_api_monolith_ratchet.py``, ``tests/unit/test_body_size_limit.py``,
``tests/unit/`` (çocuk kilidi uç sözleşmeleri), ``tests/integration/test_ws_ordering.py``.
"""

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException, Path, Request, WebSocket
from backend.routes.speech_audio import api_speech_audio as api_speech_audio, router as _speech_audio_router  # noqa: F401
from backend.routes.speech import (
    build_speech_router,
)
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse  # noqa: F401
from pydantic import BaseModel, ConfigDict, Field, model_validator  # noqa: F401
from typing import Optional, Dict, Any, List  # noqa: F401
from contextlib import asynccontextmanager
from collections import deque
import asyncio
import io  # noqa: F401
import json
import logging
import importlib  # noqa: F401
import shutil  # noqa: F401
import os
import hashlib
import re
import time

logger = logging.getLogger("backend.api")
from datetime import datetime
import sys

if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from agent_core.aspasia.aspasia_chief import AspasiaChief
from agent_core.aspasia.interface import AspasiaCommandGateway
from agent_core.chat.dialogue_manager import (  # noqa: F401
    DialogueInputError,
    DialogueManager,
    DialogueSessionCapacityError,
    MAX_DIALOGUE_MESSAGE_CHARS,
)
from agent_core.scraper.instagram_ghost import (  # noqa: F401
    InstagramGhostScraper,
    InsufficientEvidenceError as ScraperInsufficientEvidenceError,
)
from agent_core.services.browser_session import BrowserSession
from agent_core.services.dependency_health import (
    StartupDependencyError,
    check_startup_dependencies,
)
from agent_core.schemas.telemetry import ErrorHaltEvent, Severity, TaskCancelledEvent
from agent_core.services.routed_chat import (  # noqa: F401
    RoutingRuntimeError,
    llm_backend_mode_from_env,
    routing_runtime_from_env,
)
from agent_core.services.runtime_status import rust_core_status
from agent_core.services.task_lifecycle import TaskLifecycleRegistry
from agent_core.services.token_optimizer import OptimizationPolicy, TokenOptimizer  # noqa: F401
from agent_core.services.unified_router import RoutingStrategy  # noqa: F401
from agent_core.shadow.shadow_executor import ShadowExecutor
# [API-BÖLME 5 · 2026-10-18] Koşu kaydı serileştiricisi ayrı modüle taşındı
# (tavan kuralı: satır eklemek yerine MODÜL ÇIKAR). Dış sözleşme bozulmaz —
# aşağıdaki iki adres `backend.api` üzerinden yeniden ihraç edilir.
from backend.services.task_rejection import record_terminal_reject  # noqa: F401
from backend.services.vault_state import (  # noqa: F401
    _is_placeholder_key as _is_placeholder_key, _is_real_key, _cookie_pool_has_key, _room_vault_unlocked,
)
from backend.services.aspasia_state import build_state_payload  # noqa: F401
from backend.services.run_entries import (  # noqa: F401  # yeniden dışa aktarım
    run_display_fields as _run_display_fields,
    serialize_run_entry as _serialize_run_entry,
)

from agent_core.utils.vault_path import default_vault_file
from agent_core.utils.security import (
    SecurityConfigurationError,
    is_production_environment,
    client_ip,
    principal_of_request,
    redact_structure,
    redact_text,
    security_posture,
    token_matches,
    validate_identifier,
)
from agent_core.task_executor import PinealExecutor, InsufficientEvidenceError  # noqa: F401
from agent_core.version import VERSION
# [P0 · DENETİM 2026-10-16] Kanal durumu sözleşmesi: "koştu / ÇALIŞMADI
# (sebep) / hata" — boş liste değil. Dosya kuralları `backend/services/
# web_dossier.py` modülünde (API-BÖLME 3).
from agent_core.domain.task_execution_state import task_state_fields
from agent_core.domain.channel_status import (  # noqa: F401 (dış sözleşme)
    ChannelRun,
    failed as channel_failed,
    serialize as serialize_channel_status,
)
from backend.services.web_dossier import instagram_channel_rows  # noqa: F401

# [LINT · 2026-11-11] Kanal defteri yardımcıları burada KULLANILMIYOR artık
# (sahipleri: web_dossier / x_dispatch / osint_dossier). Dış sözleşme için
# api üzerinden erişilebilirlik korunur; ruff'a bunun BİLİNÇLİ olduğu söylenir.
from backend.services.web_dossier import (  # noqa: F401
    build_dossier_failure_profile,
    build_dossier_profile,
    build_snippets,
    dossier_channel_rows,
    x_sensor_channel_rows,
)
# [API-BÖLME 4 · 2026-10-16] Public-web araştırma gövdesi ayrı modüle taşındı;
# ad + dış sözleşme korunur (yeniden ihraç).
from backend.services.scrape_dispatch import run_scrape_attempts  # noqa: F401
from backend.services.browser_capability import (
    browser_binary_status,
    remediation_hint,
)
# [API-BÖLME 7 · 2026-11-11] Sensör yolları (X / IG deneme döngüsü / açık
# kaynak dosyası) kendi modüllerinde; adlar burada YENİDEN İHRAÇ edilir.
from backend.services.x_dispatch import run_x_dispatch  # noqa: F401
from backend.services.osint_dossier import (  # noqa: F401 (yeniden ihraç, dış sözleşme)
    run_osint_dossier,
    summarize_osint_search_results as _summarize_osint_search_results,
)
from backend.services.web_research import (  # noqa: F401 (yeniden ihraç, dış sözleşme)
    extract_handle_from_url as _extract_handle_from_url,
    run_public_web_research as _run_public_web_research,
)
from backend.services.alternative_authorization import (  # noqa: F401
    consume_room_authorization,
    offer_alternative_authorization,
    room_operator_id,
)
# [API-BÖLME 3] `/api/telemetry` ucu ayrı modüle taşındı; ad + yol korunur.
from backend.routes.telemetry import (  # noqa: E402,F401 (yeniden ihraç, dış sözleşme)
    TelemetryDeps,
    build_telemetry_endpoint,
    capability_status_table as _capability_status_table,
)


shadow_executor = ShadowExecutor()
dialogue_manager = DialogueManager()
aspasia_chief = AspasiaChief()
_tool_output_optimizer = TokenOptimizer()

# v5.0 - Redis Pub/Sub + Agent Rack canlı köprüsü
try:
    from agent_core.services.agent_status_tracker import get_tracker, init_tracker, AGENT_DEFINITIONS
    HAS_AGENT_RACK = True
except ImportError:
    HAS_AGENT_RACK = False
    get_tracker = None
    init_tracker = None
    AGENT_DEFINITIONS = []

# [AUDIT 2026-10-08] İşaretçi (beacon) filosu canlılık hesabı + dinamik staleness
# eşikleri `backend/agent_rack.py`'ye taşındı (api.py monolit tavanı, 6000 satır).
# Buradan YENİDEN İHRAÇ edilir — mevcut kullanımlar değişmeden çalışır.
from backend.agent_rack import (  # noqa: F401  # yeniden dışa aktarım
    AGENT_HEARTBEAT_INTERVAL_S as _AGENT_HEARTBEAT_INTERVAL_S,
    AGENT_STALE_MULTIPLIER as _AGENT_STALE_MULTIPLIER,
    beacon_liveness as _beacon_liveness,
    env_float as _env_float,
)

@asynccontextmanager
async def lifespan(application: FastAPI):
    try:
        startup_health = check_startup_dependencies()
        startup_health["security"] = security_posture()
        application.state.llm_backend_mode = llm_backend_mode_from_env()
        application.state.openai_router = routing_runtime_from_env()
        router_fallback_active = False
        if (
            application.state.llm_backend_mode == "unified"
            and application.state.openai_router is None
        ):
            logger.error("PINEAL_ROUTER_CONFIG is missing or invalid. Falling back to legacy LLM backend, marking health as DEGRADED.")
            application.state.llm_backend_mode = "legacy"
            router_fallback_active = True
        degraded_reasons: list[str] = []
        if router_fallback_active:
            degraded_reasons.append("UNIFIED_ROUTER_CONFIG_MISSING")

        # Production'da harcama tavanı sıfırsa uyarı yüzey
        _is_prod = os.getenv("PINEAL_ENV", "development").strip().lower() in {"production", "prod"}
        try:
            _spend_cap = float(os.getenv("OPENROUTER_MAX_SPEND_USD", "0").strip())
        except ValueError:
            _spend_cap = 0.0
        _spend_unlimited = (_spend_cap == 0.0)
        if _is_prod and _spend_unlimited:
            logger.warning(
                "SPEND_CAP_UNLIMITED: OPENROUTER_MAX_SPEND_USD=0 in production "
                "allows unbounded LLM spending. Set a non-zero cap."
            )
            degraded_reasons.append("SPEND_CAP_UNLIMITED")

        startup_health["spend_cap_usd"] = None if _spend_unlimited else _spend_cap
        startup_health["spend_cap_unlimited"] = _spend_unlimited

        if degraded_reasons:
            startup_health["status"] = "degraded"
            startup_health["degraded_reasons"] = degraded_reasons

        # [P1 · 2026-11-11] Tarayıcı ikilisi YOKKEN ürün çalışamaz; bunu ilk
        # saniyede söyle. Ölçüm gerçek dosya sistemine bakar (uydurma yok):
        # ikili yoksa /health `degraded` + `browser_binary_missing` + NE
        # yapılacağı. Kazıma yolu zaten tek denemede durup aynı komutu verir.
        _browser = browser_binary_status()
        if not _browser.available:
            degraded_reasons.append(_browser.reason)
            startup_health["status"] = "degraded"
            startup_health["degraded_reasons"] = degraded_reasons
            logger.warning("BROWSER_BINARY_MISSING: %s", remediation_hint())
        startup_health["components"] = {
            "browser": _browser.as_dict(),
            "rust_core": rust_core_status(),
            "llm_router": {
                "backend_mode": application.state.llm_backend_mode,
                "configured": application.state.openai_router is not None,
                "active": application.state.llm_backend_mode == "unified",
                "model_groups": (
                    sorted(application.state.openai_router.model_groups)
                    if application.state.openai_router is not None
                    else []
                ),
            },
        }
        application.state.startup_health = startup_health

        # v5.0 - Redis + Agent Rack init
        if HAS_AGENT_RACK:
            try:
                redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
                # TEK bus: init_tracker zaten init_redis_bus çağırır; ikinci bir
                # bağlantı açılmasın (önceden 2 istemci açılıyor, biri sızıyordu).
                tracker = await init_tracker(redis_url)
                bus = tracker.redis_bus
                application.state.redis_bus = bus
                transport = "redis" if getattr(bus, "_use_redis", False) else "in-memory"
                logger.info(f"Agent Rack aktif (telemetri taşıyıcı: {transport})")
            except Exception as e:
                logger.warning(f"Agent Rack init hatasi (fallback): {e}")
                application.state.redis_bus = None
        else:
            application.state.redis_bus = None

        # Yetenek omurgası (Capability Spine) başlatma
        from agent_core.capabilities import bootstrap as _caps_bootstrap
        _caps_bootstrap()

    except (StartupDependencyError, SecurityConfigurationError) as exc:
        application.state.startup_health = exc.as_dict()
        logger.critical("Startup security/dependency gate failed: %s", exc.error_code)
        raise

    speech_cache_task = asyncio.create_task(_speech_cache_sweeper())
    email_dossier_task = None
    try:
        from backend.email_dossier_service import start_email_dossier
        email_dossier_task = start_email_dossier()
    except Exception as exc:
        logger.warning(f"email_dossier_service baslatilamadi: {exc}")
    yield
    speech_cache_task.cancel()
    if email_dossier_task is not None:
        email_dossier_task.cancel()
    await asyncio.gather(*[t for t in (speech_cache_task, email_dossier_task) if t is not None], return_exceptions=True)
    # Kapanista odalari TEK bir yoldan kapat
    for client_id in list(application.state.rooms):
        room = application.state.rooms.get(client_id)
        if room is not None:
            _close_room(client_id, room)
    if _detached_tasks:
        await asyncio.gather(*list(_detached_tasks), return_exceptions=True)
    application.state.rooms.clear()
    _rooms_last_seen.clear()
    # Redis disconnect
    try:
        if hasattr(application.state, 'redis_bus') and application.state.redis_bus:
            await application.state.redis_bus.disconnect()
    except Exception as exc:
        logger.warning(
            "[lifespan] beklenmeyen hata (Exception) yutulmadı — iz bırakıldı: %s", exc, exc_info=True
        )

# [AUDIT 2026-10-07 · Madde 2] Başlık sürümü BURAYA YAZILMIŞTI ("v3.0.0-rc.1")
# ve VERSION dosyası 3.0.0-rc.2'ye çıktığında bayat kaldı: API, müşterilerine
# kendini yanlış sürüm olarak tanıttı. Sürüm artık kopyalanmıyor; VERSION
# dosyasından OKUNUYOR. Böylece "sürüm kimliği" sorusunun tek bir cevabı var.
# [2026-11-21] OpenAPI şeması ve Swagger UI, üretimde KİMLİKSİZ açılmasın:
# auth middleware yalnızca /api/ ve /v1/ yollarını kapsar; varsayılan docs
# uçları (/docs, /redoc, /openapi.json) kapsam dışıydı ve üretimde 200
# dönüyordu (ölçüldü). Geliştirmede açık kalır; üretimde tamamen kapalıdır.
# İstisnasız teşhis gerekirse kimlikli /api/health/detail ucu vardır.
_DOCS_ENABLED = not is_production_environment()
app = FastAPI(
    title=f"PINEAL-HERETIC v{VERSION} API",
    lifespan=lifespan,
    docs_url="/docs" if _DOCS_ENABLED else None,
    redoc_url="/redoc" if _DOCS_ENABLED else None,
    openapi_url="/openapi.json" if _DOCS_ENABLED else None,
)
app.include_router(_speech_audio_router)
app.state.llm_backend_mode = "legacy"
app.state.openai_router = None
app.state.startup_health = {
    "status": "starting",
    "error_code": None,
    "dependencies": [],
    "components": {"rust_core": rust_core_status()},
}


@app.get("/health")
async def health():
    health_status = app.state.startup_health
    status = health_status.get("status")
    # [2026-11-21] Herkese açık uç YALNIZ yeterlilik sinyali taşır.
    # Eskiden tam startup_health (bağımlılık envanteri, ortam/auth modu,
    # harcama tavanı, tarayıcı yolu, 41 model grubu) kimliksiz dönüyordu —
    # dağıtım haritası. Ayrıntı kimlikli /api/health/detail ucundadır.
    # Sözleşme korunur: status ready/degraded -> 200, diğerleri -> 503
    # (Docker HEALTHCHECK ve Railway healthcheckPath buna bağlı).
    payload = {"status": status}
    if status == "failed":
        return JSONResponse(payload, status_code=503)
    if status in ("ready", "degraded"):
        return JSONResponse(payload, status_code=200)
    return JSONResponse(payload, status_code=503)


@app.get("/api/health/detail")
async def health_detail():
    """Kimlikli (/api/ öneki middleware ile korunur) ayrıntılı teşhis."""
    health_status = app.state.startup_health
    status = health_status.get("status")
    code = 200 if status in ("ready", "degraded") else 503
    return JSONResponse(health_status, status_code=code)


# --- CORS (FAZ 3): ayni-origin serviste CORS gereksizdir; disaridan erisim
# istenirse PINEAL_ALLOWED_ORIGINS ile acilir. Varsayilan yalnizca localhost. ---
_default_origins = [
    "http://localhost:8000", "http://127.0.0.1:8000",
    "http://localhost:5173", "http://127.0.0.1:5173",
]
_allowed = os.getenv("PINEAL_ALLOWED_ORIGINS", "")
ALLOWED_ORIGINS = [o.strip() for o in _allowed.split(",") if o.strip() and o.strip() != "*"] or _default_origins

# [AUDIT 2026-10-07 · P2] Gövde tavanı middleware'i kendi modülüne taşındı
# (backend/middleware/body_size_limit.py). Buradan YENİDEN İHRAÇ edilir;
# mevcut `from backend.api import BodySizeLimitMiddleware` içe
# aktarımları bozulmaz. Bu, api.py tek-modül şişkinliğini azaltma
# planının ilk (düşük riskli) adımıdır.
from backend.middleware.body_size_limit import (
    BodySizeLimitExceeded as BodySizeLimitExceeded,
    BodySizeLimitMiddleware as BodySizeLimitMiddleware,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "X-API-Key",
        "Authorization",
        "X-Pineal-Tool-Optimization",
        "X-Pineal-Routing-Strategy",
    ],
    expose_headers=[
        "X-Pineal-Call-ID",
        "X-Pineal-Call-IDs",
        "X-Pineal-Route-ID",
        "X-Pineal-Route-Mode",
        "X-Pineal-Routing-Strategy",
        "X-Pineal-Optimization-Mode",
        "X-Pineal-Optimization-Bytes-Saved",
        "X-Pineal-Optimization-Lossy",
    ],
)
app.add_middleware(BodySizeLimitMiddleware)

# --- Auth (FAZ 3): PINEAL_TOKEN tanimliysa /api/* ve OpenAI uyumlu /v1/*
# kimlik doğrulaması ister. /v1 ayrıca standart Authorization: Bearer biçimini
# kabul eder; bu anahtar hiçbir zaman upstream provider anahtarı olarak kullanılmaz. ---
def _openai_error(message: str, error_type: str, code: str, param: Optional[str] = None) -> dict:
    return {
        "error": {
            "message": message,
            "type": error_type,
            "param": param,
            "code": code,
        }
    }


def _openai_upstream_error_details(status_code: Any) -> tuple[int, str, str, str]:
    """Map upstream failures without misreporting the caller's own credentials."""
    if not isinstance(status_code, int) or isinstance(status_code, bool):
        return 502, "Upstream provider returned an invalid response", "server_error", "upstream_provider_error"
    if status_code in {401, 403}:
        return 502, "Upstream provider authentication or permission check failed", "server_error", "upstream_authentication_error"
    if status_code == 429:
        return 429, "Upstream provider rate limit exceeded", "rate_limit_error", "upstream_rate_limited"
    if status_code == 408:
        return 504, "Upstream provider timed out", "server_error", "upstream_timeout"
    if status_code in {400, 404, 413, 415, 422}:
        return status_code, "Upstream provider rejected the chat completion request", "invalid_request_error", f"upstream_{status_code}"
    return 502, "Upstream provider failed to complete the request", "server_error", "upstream_provider_error"


# [P0 · DOĞRULAMA 2026-11-23] HERKESE AÇIK SALT-OKUNUR KATMAN.
# Neden: `auth_middleware` tüm /api/* yollarına uygulanıyordu ve hiçbir istisna
# yoktu. Ziyaretçi siteyi açar açmaz telemetri yoklaması 401 yiyordu; kasa
# göstergesi "bilinmiyor" a düşüyor ve tek bir yetenek bile açılamıyordu.
# Bu allowlist yalnızca GET/HEAD ve yalnızca aşağıdaki sabit yollar için geçerli.
#
# GÜVENLİK: prefix eşleşmesi YAPILMAZ. `/api/public/demo-reports/../api/vault/status`
# gibi bir yol, prefix kontrolüyle auth'suz geçebilirdi (path traversal auth
# bypass). Bu yüzden: (a) liste/notice uçları TAM eşleşme, (b) detay ucu için
# ek olarak id'nin `[a-z0-9-]` slug'ı olması zorunlu — `..`, `/`, `%2e` reddedilir.
_PUBLIC_EXACT_PATHS: tuple[str, ...] = (
    "/api/public/demo-reports",
    "/api/public/notice",
)
_PUBLIC_DETAIL_PREFIX = "/api/public/demo-reports/"
# 80 karakter tavanı: id'ler sabit ve kısadır; uzun giriş zaten eşleşmez.
_PUBLIC_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")


def _is_public_get(path: str, method: str) -> bool:
    """Yol, token'sız erişilebilecek bir SALT-OKUNUR public uç mu?"""
    if method not in ("GET", "HEAD"):
        return False
    if path in _PUBLIC_EXACT_PATHS:
        return True
    if path.startswith(_PUBLIC_DETAIL_PREFIX):
        report_id = path[len(_PUBLIC_DETAIL_PREFIX):]
        return bool(_PUBLIC_ID_RE.match(report_id))
    return False


def _secure_path(request: Request) -> str:
    """Güvenlik kararları için TEK GERÇEK kaynak: ham ASGI path.

    [AUDIT 2026-09-11 P0-1 / CVE-2026-48710 "BadHost", GHSA-86qp-5c8j-p5mr]
    request.url, DOĞRULANMAMIŞ Host header'ından yeniden kurulur: Starlette
    <=1.0.0'da Host içine '/', '?' veya '#' yerleştirilerek request.url.path,
    router'ın dispatch ettiği GERÇEK path'ten farklı gösterilebilir ve
    startswith("/api/") tarzı kontroller atlatılır (ampirik PoC:
    starlette 0.37.2 + Host: x/zzz?y= -> tokensiz istek /api/* ucundan 200 aldı).
    scope["path"] sunucunun aldığı ham yoldur; Host zehirlenmesinden etkilenmez.
    Eksikse boş döner -> hiçbir güvenlik öneki eşleşmez (fail-closed).
    """
    return request.scope.get("path", "")


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    path = _secure_path(request)
    is_api = path.startswith("/api/")
    is_openai = path.startswith("/v1/")
    if (is_api or is_openai) and request.method != "OPTIONS":
        try:
            posture = security_posture()
        except SecurityConfigurationError as exc:
            body = (
                _openai_error(
                    "Secure startup configuration required",
                    "server_error",
                    exc.error_code,
                )
                if is_openai
                else {"error": {"code": exc.error_code, "message": "Secure startup configuration required"}}
            )
            return JSONResponse(body, status_code=503)

        presented_token = request.headers.get("x-api-key")
        if is_openai:
            authorization = request.headers.get("authorization", "")
            scheme, separator, bearer = authorization.partition(" ")
            if separator and scheme.lower() == "bearer" and bearer:
                presented_token = bearer

        # [P0 · 2026-11-23] Public salt-okunur uçlar token İSTEMEZ.
        # Not: posture kontrolü (güvenli başlangıç yapılandırması) yukarıda
        # yapıldı ve burada ATLANMAZ — bozuk bir üretim yapılandırması public
        # vitrinde bile 503 vermeye devam eder (fail-closed korunur).
        if _is_public_get(path, request.method):
            public_identity = presented_token or client_ip(
                forwarded_for=request.headers.get("x-forwarded-for"),
                socket_host=request.client.host if request.client else None,
            )
            request.state.rate_identity = hashlib.sha256(
                public_identity.encode("utf-8")
            ).hexdigest()[:16]
            request.state.principal = principal_of_request(presented_token)
            _public_token = _set_principal(request.state.principal)
            try:
                return await call_next(request)
            finally:
                _reset_principal(_public_token)

        if posture["auth_required"] and not token_matches(presented_token):
            body = (
                _openai_error(
                    "Invalid or missing API key",
                    "authentication_error",
                    "invalid_api_key",
                )
                if is_openai
                else {"error": {"code": "UNAUTHORIZED", "message": "X-API-Key gerekli veya hatalı"}}
            )
            return JSONResponse(body, status_code=401)

        # [2026-11-21 · #8] Proxy arkasında istemci IP'sini X-Forwarded-For'dan
        # (yalnız PINEAL_TRUST_PROXY_HEADERS=true) çöz; token sunulduysa kimlik
        # zaten tokenden gelir. Sahte başlık varsayımı varsayılan KAPALI.
        identity = presented_token or client_ip(
            forwarded_for=request.headers.get("x-forwarded-for"),
            socket_host=request.client.host if request.client else None,
        )
        identity_hash = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
        # [AUDIT P1-18a] Hız sınırı kimliği SUNUCUDAN türetilir ve handler'lara
        # buradan aktarılır. Eskiden handler'lar istemcinin gönderdiği
        # client_id'yi anahtar olarak kullanıyordu; client_id her istekte
        # değiştirilince sınır hiç devreye girmiyordu (ölçülen: 200/200 geçti).
        request.state.rate_identity = identity_hash
        # OPERATÖR KİMLİĞİ: token -> principal. Oda sahipliği mührü (get_room)
        # bu değeri ContextVar'dan okur. Kimlik doğrulama kapalıysa None ->
        # mühür uygulanmaz (development).
        request.state.principal = principal_of_request(presented_token)
        _principal_token = _set_principal(request.state.principal)
        try:
            return await _authorized_call_next(
                request, call_next, path, is_api, is_openai, identity_hash
            )
        finally:
            _reset_principal(_principal_token)
    return await call_next(request)


# Same-origin scripts and connections; inline styles remain necessary for the
# existing Svelte visualizers. Keep in sync with frontend/public/_headers.
BROWSER_CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob: https:; connect-src 'self'; "
    "font-src 'self' data:; media-src 'self' blob:; object-src 'none'; "
    "base-uri 'self'; frame-ancestors 'none'"
)


@app.middleware("http")
async def browser_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = BROWSER_CONTENT_SECURITY_POLICY
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


async def _authorized_call_next(
    request: Request, call_next, path: str, is_api: bool, is_openai: bool,
    identity_hash: str,
):
    """Hız sınırı kovası + handler çağrısı.

    Ayrı fonksiyon: ContextVar ömrü. principal, handler çalışırken BAĞLI
    kalmalı, istek bitince GERİ ALINMALIDIR (çağırandaki try/finally).
    """
    if path.startswith("/api/experimental/"):
        if not rate_limit(f"experimental:{identity_hash}", "experimental"):
            return JSONResponse(
                {"error": {"code": "RATE_LIMITED", "message": "Experimental endpoint rate limit exceeded"}},
                status_code=429,
            )
    elif is_openai and not rate_limit(f"openai:{identity_hash}", "openai"):
        return JSONResponse(
            _openai_error(
                "OpenAI-compatible endpoint rate limit exceeded",
                "rate_limit_error",
                "rate_limit_exceeded",
            ),
            status_code=429,
        )
    # [AUDIT P1-18b] Genel kova yalnızca MUTASYON yöntemlerine uygulanır.
    # Tek kova tüm yöntemleri paylaşsaydı ucuz GET'ler (telemetri, görev
    # listesi) mutasyonlar için gereken bütçeyi tüketiyordu — ölçülen:
    # 305 GET sonrası aynı kimlik POST'larında erken 429.
    if (
        is_api
        and request.method not in ("GET", "HEAD", "OPTIONS")
        and not rate_limit(f"api:{identity_hash}", "api")
    ):
        return JSONResponse(
            {"error": {"code": "RATE_LIMITED", "message": "API rate limit exceeded"}},
            status_code=429,
        )
    return await call_next(request)


# --- Tutarli hata modeli (FAZ 3) ---
from starlette.exceptions import HTTPException as StarletteHTTPException

@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    body = (
        _openai_error(str(exc.detail), "invalid_request_error", str(exc.status_code))
        if _secure_path(request).startswith("/v1/")
        else {"error": {"code": str(exc.status_code), "message": str(exc.detail)}}
    )
    return JSONResponse(body, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    if not _secure_path(request).startswith("/v1/"):
        return await request_validation_exception_handler(request, exc)
    first_error = exc.errors()[0] if exc.errors() else {}
    location = first_error.get("loc", ())
    param = ".".join(str(part) for part in location if part != "body") or None
    return JSONResponse(
        _openai_error(
            "Invalid chat completion request",
            "invalid_request_error",
            "validation_error",
            param,
        ),
        status_code=422,
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    body = (
        _openai_error("Internal server error", "server_error", "internal_error")
        if _secure_path(request).startswith("/v1/")
        else {"error": {"code": "INTERNAL", "message": type(exc).__name__}}
    )
    return JSONResponse(body, status_code=500)


# --- Basit kayan-pencere rate limit (FAZ 3; ek bagimlilik yok) ---
RATE_LIMITS = {
    # [AUDIT P1-18b] Genel /api/ arka plan kovası. Eskiden /api/vault,
    # /api/override, /api/executor/intervene, /api/tasks*, /api/telemetry,
    # /api/aspasia/state ve /api/scraper/authorize-alternative uçlarında HİÇ
    # hız sınırı yoktu. 300/60sn ölçülerek seçildi: frontend'de polling yok
    # (setInterval sıfır), CI smoke en kötü 30 telemetri isteği atıyor.
    "api": (300, 60),
    "initiate": (5, 60),
    "aspasia": (20, 60),
    "experimental": (10, 60),
    "openai": (60, 60),
    # [FAZ C · C2] Seslendirme: yerel motor da olsa sınırsız istek kabul
    # edilmez (disk + CPU). Ölçülen ihtiyaç: tur başına birkaç cümle.
    "speech": (30, 60),
    # [FAZ D · D3] Medya hattı: indirme + kare kare çözümleme ağır; sınırsız
    # bırakılmaz (disk + CPU + ağ).
    "media": (6, 60),
    # [FAZ D · D5] Rapor fabrikası: PDF/diyagram/video üretimi diski ve CPU'yu
    # kullanır; sınırsız bırakılmaz.
    "report": (10, 60),
    # [FAZ D · D6] Kurum hedefi: theHarvester koşusu ağır (arama motoru
    # zinciri); SEO/kişi modu birkaç HTTP isteği. Sınırsız bırakılmaz.
    "company": (8, 60),
    # [FAZ D · D2] Yerel jüri: her oylama KADAR yerel model çağrısı yapar
    # (koltuk sayısı × istek). Sınırsız bırakmak yerel GPU'yu kilitler.
    "jury": (6, 60),
    # [FAZ D · D4] Dil tespiti/çeviri: tespit saf hesaptır ama çeviri yerel
    # motor çalıştırır; ikisi de sınırsız istek kabul etmez.
    "language": (60, 60),
    "language_peer": (300, 60),
    "brain": (20, 60),
    "lilith": (15, 60),
    "hook_generate": (15, 60),
    # WebSocket EL SIKIŞMA kovası: YENİ BAĞLANTI hızını sınırlar (açık soket
    # sayısını değil). Meşru arayüz tek soket açar, kopmada yeniden bağlanır;
    # kapı accept()'ten önce çalışır. Ayrıntı: backend/routes/websocket.py.
    "ws": (30, 60),
}  # (request count, window seconds)
class _RateBucket:
    """Kayan pencere olayları + BU kovaya ait pencere süresi.

    [AUDIT P0-5 v3] Pencere kovayla birlikte saklanmak zorunda. Eskiden
    yalnızca deque tutuluyordu ve süpürme "en geniş pencere"yi (tüm
    kovaların maksimumu, 60 sn) kullanmak zorunda kalıyordu: 1 sn'lik bir
    kovadaki anahtar 60 sn boyunca bellekte kalıyordu. Ölçülen: 30.000 tekil
    anahtar, pencere dolmuş, süpürme çalışıyor -> 30.000 kova hâlâ yerinde.
    """

    __slots__ = ("events", "window")

    def __init__(self, window: float):
        self.events: deque = deque()
        self.window = window


_rate_buckets: Dict[str, _RateBucket] = {}


def _bounded_env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        return default
    return max(minimum, min(value, maximum))


# [AUDIT P0-5] defaultdict her erişimde kalıcı bir anahtar yaratıyordu ve hiçbir
# zaman silinmiyordu (ölçülen: 5000 farklı kimlik -> 5000 kalıcı deque).
# identity ya token ya da istemci IP'si olduğundan bu, internete açık bir uçta
# durdurulamaz bir bellek sızıntısıdır. İki savunma eklendi: boşalan kova anında
# geri verilir ve anahtar sayısı sert bir tavanla sınırlanır.
_MAX_RATE_BUCKETS = _bounded_env_int("PINEAL_MAX_RATE_BUCKETS", 100_000, 1_000, 10_000_000)
# [AUDIT P0-5 v2] Süpürme artık ZAMANA da bağlı. Eskiden yalnızca tavan
# aşıldığında çalışıyordu; ölçülen iki kusur:
#   (a) 60.000 tekil anahtar -> 60.000 kalıcı kova / 50.3 MB, hepsinin penceresi
#       dolmuş ama tavana kadar HİÇBİRİ geri kazanılmıyor (P0-2'nin ikizi).
#   (b) tavan aşıldığında süpürme HER yeni istekte çalışıyor ve tüm sözlüğü
#       sorted() ile sıralıyordu -> üretim tavanında ölçülen ~48-57 ms/istek
#       (kendi kendine DoS).
_RATE_SWEEP_INTERVAL_SECONDS = max(1.0, float(
    os.getenv("PINEAL_RATE_SWEEP_INTERVAL_SECONDS", "60")
))
_rate_sweep_deadline = time.monotonic() + _RATE_SWEEP_INTERVAL_SECONDS


def _maybe_sweep_rate_buckets(now: float) -> None:
    """Süresi geldiyse süpür. Her çağrıda tek float karşılaştırması (~50 ns)."""
    global _rate_sweep_deadline
    if now >= _rate_sweep_deadline:
        # Son tarih önce yenilenir: süpürme patlasa bile her istekte yeniden
        # denenmez, maliyet tek bir isteğe yığılmaz.
        _rate_sweep_deadline = now + _RATE_SWEEP_INTERVAL_SECONDS
        _sweep_rate_buckets(now)


def _sweep_rate_buckets(now: float) -> None:
    """Süresi dolmuş kovaları geri kazanır, gerekirse tavanın altına indirir.

    Üç aşama:
      1. Kendi penceresi dolmuş veya boş kovalar silinir — bunları düşürmek
         hiçbir limiti gevşetmez. Pencere KOVADA saklandığı için ayıklama
         kova başına doğrudur (bkz. _RateBucket).
      2. Hâlâ tavandaysa EN ESKİ (LRU) kovalar düşürülür.
      3. HİSTEREZİS: tavan-1'e değil tavanın ~%80'ine inilir. Aksi halde
         süpürme her yeni istekte yeniden tetikleniyordu (ölçülen ~57 ms/istek).
    """
    for key in [
        k for k, b in _rate_buckets.items()
        if not b.events or now - b.events[-1] > b.window
    ]:
        _rate_buckets.pop(key, None)
    target = max(1, _MAX_RATE_BUCKETS - max(1, _MAX_RATE_BUCKETS // 5))
    overflow = len(_rate_buckets) - target
    if overflow > 0:
        oldest = sorted(
            _rate_buckets,
            key=lambda k: _rate_buckets[k].events[-1] if _rate_buckets[k].events else 0.0,
        )
        for key in oldest[:overflow]:
            _rate_buckets.pop(key, None)


# [AUDIT P1-18a] Kimlik yoksa TÜM kimliksiz çağıranlar tek ortak kovayı
# paylaşır. Fail-safe: "kimlik yok -> sınırsız" değil, "kimlik yok -> paylaşımlı
# ve sınırlı". Doğrudan handler çağrısı (test) da sınırsız yol bulamaz.
_UNIDENTIFIED_RATE_IDENTITY = "unidentified"


def _rate_identity(request: Request) -> str:
    """Hız sınırı için sunucudan türetilmiş kimliği döndürür.

    Handler'lar eskiden `req.client_id` kullanıyordu — bu, istemcinin gövdede
    gönderdiği bir alan. Ölçülen: aynı client_id ile 8 istek -> 3/8 429
    (sınır çalışıyor); her istekte farklı client_id -> 200 istek, 0/200 429.
    """
    identity = getattr(getattr(request, "state", None), "rate_identity", None)
    return identity or _UNIDENTIFIED_RATE_IDENTITY


def rate_limit(key: str, bucket: str) -> bool:
    """True = izin ver; False = limit asildi (429)."""
    limit, window = RATE_LIMITS.get(bucket, (10, 60))
    now = time.monotonic()
    _maybe_sweep_rate_buckets(now)
    bucket = _rate_buckets.get(key)
    if bucket is None:
        if len(_rate_buckets) >= _MAX_RATE_BUCKETS:
            _sweep_rate_buckets(now)
        bucket = _rate_buckets[key] = _RateBucket(window)
    elif bucket.window != window:
        bucket.window = window          # RATE_LIMITS çalışma zamanında değişti
    events = bucket.events
    while events and now - events[0] > window:
        events.popleft()
    if len(events) >= limit:
        return False
    # [AUDIT P0-5] Boşalan kova burada silinMEZ: izin verilen her çağrı hemen
    # aşağıdaki append ile anahtarı geri koyardı, yani silme ölü koddu
    # (mutasyon testiyle doğrulandı: satırı kaldırmak hiçbir testi kızartmadı).
    # Geri kazanımın gerçek yolları zaman temelli _maybe_sweep_rate_buckets ve
    # tavan acil-durum süpürmesidir.
    events.append(now)
    return True

app.state.rooms = {}  # client_id -> {"executor": PinealExecutor, "vault": {}, "websockets": set()}

# --- ODA SAHİPLİĞİ -----------------------------------------------------------
# Oda (client_id) bir operatör kimliğine mühürlenir; client_id tek başına
# güvenlik sınırı DEĞİLDİR. Kural kümesi: `backend/security/principal.py`.
# İsimler buradan YENİDEN İHRAÇ edilir ki
# `from backend.api import RoomForbiddenError` bozulmasın.
from backend.routes.websocket import run_telemetry_socket
from backend.security.principal import (  # noqa: F401  (geriye dönük ihracat)
    forbidden_body as forbidden_body,
    RoomForbiddenError as RoomForbiddenError,
    bind_principal as _set_principal,
    check_room_seal as _check_room_seal,
    current_principal as _get_principal,
    enforce_room_ownership as _enforce_room_ownership,
    reset_principal as _reset_principal,
)
# --- GÖREV SAHİPLİĞİ ---------------------------------------------------------
# Oda mührü tek başına YETMİYORDU: kanıt deposu (`CanonicalMemory`) yalnız
# `task_id` ile anahtarlanmış DÜZ bir dosya alanıdır ve `PINEAL_MEMORY_PATH`
# tüm odalarca paylaşılır. Ölçülen sonuç (GO_LIVE.md §4): operatör B, KENDİ
# client_id'siyle A'nın görevini listeleyip `DELETE` ile kanıtını diskten
# kalıcı silebiliyordu. Kalıcı `task_id -> principal` kaydı bu deliği kapatır;
# semantik oda mührüyle birebir aynıdır (kayıt yoksa ilk erişen sahiplenir).
from backend.routes.preflight import (
    register_alternative_authorization_routes,
    register_preflight_routes,
)
from backend.routes.reports import ReportBuildPayload, register_report_routes  # noqa: E402,F401
from backend.routes.public_demo import register_public_routes  # noqa: E402
from backend.routes.tasks import delete_task, get_task_detail, list_visible_tasks; from backend.routes.support import register_support_routes  # noqa: E702,E401
from backend.routes.language import (  # noqa: E402,F401 (API-BÖLME 2: yeniden ihraç, dış sözleşme)
    LanguageDetectPayload,
    LanguageTranslatePayload,
    register_language_routes,
)
from backend.routes.speech_state import speech_cache_sweeper as _speech_cache_sweeper, speech_finished as _speech_finished  # noqa: E402,F401
from backend.security.task_ownership import (  # noqa: F401  (geriye dönük ihracat)
    MinorCaseStore as _MinorCaseStore,
    TaskForbiddenError as TaskForbiddenError,
    adopt as _adopt_task,
    record_owner as _record_task_owner,
    task_access as _task_access,
)

# [ÇOCUK KİLİDİ — API girişi] Operatörün çocuk BEYANI burada yaşar: oda
# YAŞAM DÖNGÜSÜNDEN BAĞIMSIZDIR ve SQLite ile kalıcıdır (restart/eviction düşürmez).
# Buradan yalnız operatör siler (`POST /api/minor/clear`), zaman aşımı değil.
app.state.minor_cases = _MinorCaseStore()  # client_id -> MinorCaseContext (kalıcı)

# W5: tarayici yetenegi probu (300sn cache). Telemetri artik import basarisi
# degil, GERCEK capability raporlar (x_scraper / instagram_scraper / browser_installed).
# [FIX] TTL 60sn idi: her 60sn'de bir PLAYWRIGHT SÜRÜCÜSÜ KALKIP
# executable_path'i soruyordu (process spawn + import maliyeti). 300sn'ye
# çakıldı; ayrıca PINEAL_CHROMIUM_PATH set edilmişse playwright'a
# DOKUNMADAN kısa devre edilir (deploy'da yol bizde, prob gereksiz).
_TELEMETRY_CAPABILITY_TTL_S = 300.0
_telemetry_capability = {"ts": 0.0, "value": None}
_telemetry_capability_lock = asyncio.Lock()


async def _scraper_capability() -> dict:
    now = time.monotonic()
    cached = _telemetry_capability["value"]
    if cached is not None and now - _telemetry_capability["ts"] < _TELEMETRY_CAPABILITY_TTL_S:
        return cached
    async with _telemetry_capability_lock:
        cached = _telemetry_capability["value"]
        if cached is not None and time.monotonic() - _telemetry_capability["ts"] < _TELEMETRY_CAPABILITY_TTL_S:
            return cached
        state = browser_binary_status()
        has_browser = bool(state.available)
        result = {
            "instagram": bool(has_browser and InstagramGhostScraper is not None),
            "browser": has_browser,
        }
        _telemetry_capability["ts"] = time.monotonic()
        _telemetry_capability["value"] = result
        return result

# [2026-11-21 · P1-33 düzeltmesi] Kasa yolu TEK kaynaktan gelir
# (agent_core.utils.security.default_vault_file): PINEAL_VAULT_FILE >
# /app/vault-data (birim bağlıysa) > CWD. Compose/railway /app/vault-data
# birimini bağlar; uygulama artık onu görür. Ayrıntı: vault_gate.py.
VAULT_FILE = default_vault_file()


def _load_vault(vault_file: str = VAULT_FILE) -> dict:
    """[AUDIT P0-3 · GENESIS G0.6] Kasayı symlink reddi + AES-256-GCM desteğiyle dict olarak okur.

    Düz metin kasa dosyası mevcutsa ve PINEAL_VAULT_PASSPHRASE ayarlıysa
    ilk yüklemede otomatik olarak AES-256-GCM zarfına geçirir (anahtarlar korunur).
    """
    from agent_core.utils.vault_path import read_vault_dict, seal_vault_file

    data, status = read_vault_dict(vault_file)
    if status == "ok_plaintext" and data and os.getenv("PINEAL_VAULT_PASSPHRASE", "").strip():
        try:
            seal_vault_file(data, vault_file)
        except Exception as exc:
            logger.warning("VAULT_MIGRATION_DEFERRED: %s (%s)", vault_file, type(exc).__name__)
    return dict(data) if isinstance(data, dict) else {}


# KASA SEMASI — yerel .pineal_vault.json'daki GERCEK yapi:
#   {"providers": {"<operator-adi>": {"api_key": "..."}, ...}}
# Operator adlandirmasi serbest metindir ("gemini", "nvidia", "deepseek",
# ...); normalize edilip gateway provider ID'sine cevrilir. Degerler ASLA
# loglanmaz/isaretlenmez/dondurulmez — yalniz ID listeleri (ad/adet).
_VAULT_PROVIDER_ALIASES: dict = {
    "groq": "groq",
    "deepseek": "deepseek",
    "cerebras": "cerebras",
    "nousresearch": "nous-research",
    "nous": "nous-research",
    "nousportal": "nous-research",
    "mistral": "mistral",
    "together": "together",
    "fireworks": "fireworks",
    "alibabadashscope": "alibaba-dashscope",
    "dashscope": "alibaba-dashscope",
    "alibaba": "alibaba-dashscope",
    "sambanova": "sambanova",
    "nvidianim": "nvidia-nim",
    "nvidiannim": "nvidia-nim",  # "NVIDIA NIM" yazimi
    "nvidia": "nvidia-nim",
    "nim": "nvidia-nim",
    "huggingface": "huggingface",
    "hf": "huggingface",
    "deepinfra": "deepinfra",
    "perplexity": "perplexity",
    "google": "google-gemini",
    "gemini": "google-gemini",
    "googlegemini": "google-gemini",
    "geminibackup": "google-gemini-backup",
    "googlegeminibackup": "google-gemini-backup",
    "vertex": "google-gemini-vertex",
    "geminivertex": "google-gemini-vertex",
    "googlegeminivertex": "google-gemini-vertex",
    "openai": "openai",
    "anthropic": "anthropic",
    "arena": "arena",
    "arenaai": "arena",
    "xai": "xai",
    "grok": "xai",
    "cohere": "cohere",
    "azureopenai": "azure-openai",
    "azure": "azure-openai",
    "iflow": "iflow",
    # OpenRouter ozel: legacy istemci anahtaridir (set_provider_key degil
    # set_key yoluna duser); yalniz top-level `api_key` yoksa yedek olur.
    "openrouter": "openrouter",
    "or": "openrouter",
    "ninerouter": "openrouter",
    "9router": "openrouter",
}


def _normalize_vault_provider_name(name: object) -> str:
    """Kasa operator adini karsilastirilabilir forma indirir (kucuk harf;
    bosluk/tire/alt-cizgi/nokta yoksayilir)."""
    if not isinstance(name, str):
        return ""
    return "".join(ch for ch in name.strip().lower() if ch not in " -_.")


def _extract_vault_provider_keys(vault: dict) -> tuple:
    """Kasa dict'inden saglayici anahtarlarini cikarir (salt-okur ayristirma).

    Kaynaklar (sirasiyla):
      1. `providers.{ad}.api_key` — operator envanteri (GERCEK yerel sema).
         Duz-metin deger (`{"deepseek": "sk-..."}`) uyumluluk icin kabul edilir.
      2. `provider_keys.{pid}` — eski duz sozlesme; ayni dosyada varsa EZER
         (acik override).

    Donus: (uygulanan {pid: key}, openrouter_yedek_key|None,
            {"unknown": [adlar], "malformed": [adlar]}).
    Cagiran, donen ham dict'leri kasadan DUSURMELIDIR (sir hijyeni: degerler
    oda durumunda barinmaz); bu fonksiyon kasa dict'ini DEGISTIRMEZ.
    """
    applied: dict = {}
    openrouter_key = None
    skipped: dict = {"unknown": [], "malformed": []}
    if not isinstance(vault, dict):
        return applied, openrouter_key, skipped
    providers = vault.get("providers")
    if isinstance(providers, dict):
        for raw_name, entry in providers.items():
            norm_name = _normalize_vault_provider_name(raw_name)
            if norm_name in ("sandbox",):
                continue
            if norm_name in ("searchandosint", "searchosint", "searchandall", "search"):
                if isinstance(entry, dict):
                    for sk in ("tavily", "serpapi", "exa"):
                        val = entry.get(sk)
                        if isinstance(val, str) and val.strip():
                            k_name = f"{sk}_key"
                            if not vault.get(k_name):
                                vault[k_name] = val.strip()
                continue
            pid = _VAULT_PROVIDER_ALIASES.get(norm_name)
            if pid is None:
                skipped["unknown"].append(str(raw_name))
                continue
            if isinstance(entry, dict):
                if pid == "google-gemini":
                    prim = entry.get("primary_api_key") or entry.get("api_key")
                    back = entry.get("backup_api_key")
                    vert = entry.get("vertex_token")
                    found_any = False
                    if isinstance(prim, str) and prim.strip():
                        applied["google-gemini"] = prim.strip()
                        found_any = True
                    if isinstance(back, str) and back.strip():
                        applied["google-gemini-backup"] = back.strip()
                        found_any = True
                    if isinstance(vert, str) and vert.strip():
                        applied["google-gemini-vertex"] = vert.strip()
                        found_any = True
                    if not found_any:
                        skipped["malformed"].append(str(raw_name))
                    continue
                key = entry.get("api_key")
            elif isinstance(entry, str):
                key = entry
            else:
                key = None
            if not isinstance(key, str) or not key.strip():
                skipped["malformed"].append(str(raw_name))
                continue
            if pid == "openrouter":
                openrouter_key = key.strip()
            else:
                applied[pid] = key.strip()
    flat = vault.get("provider_keys")
    if isinstance(flat, dict):
        for raw_pid, key in flat.items():
            pid = raw_pid.strip().lower() if isinstance(raw_pid, str) else ""
            if not pid or not isinstance(key, str) or not key.strip():
                skipped["malformed"].append(str(raw_pid))
                continue
            if pid == "openrouter":
                openrouter_key = key.strip()
            else:
                applied[pid] = key.strip()
    return applied, openrouter_key, skipped


# [FORENSIC VAULT-INTERLOCK] Kilit, dosyanın VARLIĞIYLA değil, içindeki GERÇEK
# sır malzemesiyle açılır. Eskiden `_check_vault_interlock` dosya dict'inin
# truthiness'ına bakıyordu: `{"use_local": true}` gibi anahtarsız bir dosya,
# hatta `sk-or-v1-YOUR...` placeholder'ı bile kilidi açıyordu. Artık her bayrak
# kurulum yolu (`get_room`, `/api/vault`) ve dosya denetimi aynı
# `_is_real_key` kapısından geçer; placeholder fail-closed reddedilir.
# Değerler ASLA loglanmaz/döndürülmez — bu yardımcılar yalnızca boolean üretir.
_SEARCH_CONTAINER_NAMES: frozenset = frozenset({
    "searchandosint", "searchosint", "searchandall", "search",
})


def _vault_file_has_key_material(vault: dict) -> bool:
    """Dosya kasasında GERÇEK anahtar malzemesi var mı? (salt-okur)

    `providers.*`, `provider_keys.*`, top-level `api_key`, arama anahtarları,
    `x_cookie` / `ig_sessionid` taranır. (Interlock `_vault_bears_key_material`
    kullanır; bu yardımcı `/api/vault/status` raporu içindir.)
    """
    if not isinstance(vault, dict) or not vault:
        return False
    if _is_real_key(vault.get("api_key")):
        return True
    for field in ("ig_sessionid", "tavily_key", "serpapi_key", "exa_key"):
        if _is_real_key(vault.get(field)):
            return True
    if _cookie_pool_has_key(vault.get("x_cookie")):
        return True
    providers = vault.get("providers")
    if isinstance(providers, dict):
        for raw_name, entry in providers.items():
            norm_name = _normalize_vault_provider_name(raw_name)
            if norm_name in _SEARCH_CONTAINER_NAMES:
                if isinstance(entry, dict):
                    for sk in ("tavily", "serpapi", "exa"):
                        if _is_real_key(entry.get(sk)):
                            return True
                continue
            if isinstance(entry, dict):
                for key_field in ("primary_api_key", "backup_api_key", "vertex_token", "api_key"):
                    if _is_real_key(entry.get(key_field)):
                        return True
            elif _is_real_key(entry):
                return True
    flat = vault.get("provider_keys")
    if isinstance(flat, dict):
        for _pid, key in flat.items():
            if _is_real_key(key):
                return True
    return False


# [AUDIT P0-4] Oda kayıt defteri sınırları. client_id istemcinin seçtiği,
# doğrulanmayan bir string olduğu için sınırsız oda = sınırsız PinealExecutor +
# sender task + kuyruk = OOM (ölçülen: 300 farklı client_id -> 300 kalıcı oda).
_MAX_ROOMS = _bounded_env_int("PINEAL_MAX_ROOMS", 512, 1, 1_000_000)
# Üretecin biçimi "client_<7 karakter>"; 64 geniş bir pay bırakır.
_MAX_CLIENT_ID_LENGTH = _bounded_env_int("PINEAL_MAX_CLIENT_ID_LENGTH", 64, 8, 4_096)
# [AUDIT R3] validate_identifier'ın regex'i uzunluk SINIRLAMIYOR
# (^[A-Za-z0-9_-]+$). client_id'ye 64-char tavan eklenmişti; aynı koruma
# task_id giriş noktalarına taşınmadı (ChatPayload.task_id gövdede SINIRSIZ,
# /api/tasks/{task_id}/cancel|halt path param'ı doğrulanmıyordu). Sunucu
# ürettiği task_id 27 karakter (op_YYYYMMDDHHMMSS_<8hex>); 128 geniş paydır.
from backend.security.task_access import MAX_TASK_ID_LENGTH as _MAX_TASK_ID_LENGTH
_MAX_TERMINATE_REASON_LENGTH = 500
_ROOM_TTL_SECONDS = float(os.getenv("PINEAL_ROOM_TTL_SECONDS", "1800"))
#: Çocuk beyanı deposunun üst sınırı (sınırsız büyüme yok; aşımda dürüst 503).
_MINOR_CASE_MAX_ENTRIES = _bounded_env_int("PINEAL_MINOR_CASE_MAX_ENTRIES", 512, 1, 100_000)
_rooms_last_seen: Dict[str, float] = {}


class RoomCapacityExceeded(RuntimeError):
    """Eşzamanlı oda tavanı aşıldı; istemciye 503 olarak yansıtılır."""


@app.exception_handler(RoomCapacityExceeded)
async def room_capacity_handler(request: Request, exc: RoomCapacityExceeded):
    """[AUDIT P0-4] Oda tavanı bir hata değil, kasıtlı bir korumadır.

    500 değil 503 döner: istemci (ve yük dengeleyici) bunu "geçici, tekrar
    denenebilir" olarak yorumlar; 500 ile karıştırılıp alarm üretilmez.
    """
    logger.warning("ROOM_CAPACITY_EXCEEDED path=%s", _secure_path(request))
    body = (
        _openai_error("Server room capacity exceeded", "server_error", "room_capacity_exceeded")
        if _secure_path(request).startswith("/v1/")
        else {"error": {"code": "ROOM_CAPACITY_EXCEEDED", "message": str(exc)}}
    )
    return JSONResponse(body, status_code=503)


@app.exception_handler(RoomForbiddenError)
async def room_forbidden_handler(request: Request, exc: RoomForbiddenError):
    """Oda sahipliği reddi -> 403 (gövde oda adı İÇERMEZ).

    403 bilinçli (404 değil): operatör kendi client_id'sini yanlış yazdığında
    sessizce YENİ bir oda yaratıldığını sanmasın. Gövde/kod üretimi
    `backend/security/principal.py::forbidden_body` içindedir (tek sözleşme).
    """
    logger.warning("ROOM_FORBIDDEN path=%s", _secure_path(request))
    return JSONResponse(
        forbidden_body(
            openai_style=_secure_path(request).startswith("/v1/"),
            error_factory=_openai_error,
        ),
        status_code=403,
    )


@app.exception_handler(TaskForbiddenError)
async def task_forbidden_handler(request: Request, exc: TaskForbiddenError):
    """Görev sahipliği reddi -> 403 (aynı gövde sözleşmesi; task_id İÇERMEZ).

    Oda mührüyle AYNI kod ve AYNI gövde kullanılır: saldırgan "oda benim ama
    görev başkasının" ayrımını yanıt üzerinden ÖĞRENEMEZ. 403/404 farkı da
    görevin VARLIĞINI doğrulamaz.
    """
    logger.warning("TASK_FORBIDDEN path=%s", _secure_path(request))
    return JSONResponse(
        forbidden_body(
            openai_style=_secure_path(request).startswith("/v1/"),
            error_factory=_openai_error,
        ),
        status_code=403,
    )


# [FIX #7] _close_room senkron bir helper (evictor/sweeper'dan await
# edilmez). Browser kapatma async olduğundan detached task + done-callback
# ile garanti edilir; done-callback seti büyütmekten de korur.
_detached_tasks: set = set()


def _detach_browser_close(sess) -> None:
    async def _runner() -> None:
        try:
            await sess.close()
        except Exception:
            logger.warning("ODA KAPANIYOR: browser session kapatma hatası", exc_info=True)

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return  # loop yoksa (sync context): evictor zaten loop içinden çağrılır
    t = loop.create_task(_runner())
    _detached_tasks.add(t)
    t.add_done_callback(_detached_tasks.discard)


def _close_room(client_id: str, room: dict) -> None:
    """Bir odayı kapatır: sender task, görev task'leri ve browser kapanır."""
    sender = room.get("sender_task")
    if sender is not None and not sender.done():
        sender.cancel()
    for mission in (room.get("mission_tasks") or {}).values():
        if not mission.done():
            mission.cancel()
    # [FIX #7] [026] Zombie Chromium: oda evict edilince görev cancel
    # edilirdi ama BrowserSession KALIYORDU (Chromium process'i sızıyordu).
    # Şimdi room'dan alınıp detached task ile kapatılır.
    sess = room.pop("browser", None)
    if sess is not None:
        _detach_browser_close(sess)
    # Not: aktif WebSocket'i olan bir oda _evict_rooms tarafından zaten
    # atlanır; burada soket kapatmaya çalışmak (close() bir coroutine'dir)
    # await edilemeyeceği için yapılmaz.
    app.state.rooms.pop(client_id, None)
    _rooms_last_seen.pop(client_id, None)


def _evict_rooms(now: float) -> int:
    """Boşta kalmış odaları geri kazanır. Aktif görevi/bağlantısı olan dokunulmaz."""
    if now - getattr(_evict_rooms, "_last_sweep", 0.0) < 5.0:
        return 0
    _evict_rooms._last_sweep = now
    evicted = 0
    for client_id in list(app.state.rooms):
        room = app.state.rooms.get(client_id)
        if room is None:
            continue
        if room.get("mission_tasks") or room.get("websockets"):
            continue
        if now - _rooms_last_seen.get(client_id, now) < _ROOM_TTL_SECONDS:
            continue
        _close_room(client_id, room)
        evicted += 1
    if evicted:
        logger.info("ROOM_EVICTION: %s boşta kalmış oda kapatıldı", evicted)
    return evicted


def get_room(client_id: str) -> dict:
    # [AUDIT P0-4] client_id bir güvenlik sınırıdır: biçim VE uzunluk
    # doğrulanır. validate_identifier'ın regex'i uzunluk sınırlamadığı için
    # (^[A-Za-z0-9_-]+$) 5 KB'lık bir client_id kabul ediliyordu; her biri
    # kalıcı bir sözlük anahtarı + tam bir oda demek.
    if not client_id or len(client_id) > _MAX_CLIENT_ID_LENGTH:
        raise HTTPException(status_code=400, detail="INVALID_CLIENT_ID")
    try:
        validate_identifier(client_id, field="client_id")
    except ValueError:
        raise HTTPException(status_code=400, detail="INVALID_CLIENT_ID") from None
    now = time.monotonic()
    _evict_rooms(now)
    _rooms_last_seen[client_id] = now
    # ODA SAHİPLİĞİ MÜHRÜ. Kural kümesi
    # `backend/security/principal.py::enforce_room_ownership`:
    #   principal None -> auth kapalı (development): mühür uygulanmaz.
    #   oda sahipsiz   -> çağıran mühürler (eski sürümden geçiş).
    #   oda başkasına  -> RoomForbiddenError (403; gövde oda adı İÇERMEZ).
    principal = _get_principal()
    if _enforce_room_ownership(
        client_id, app.state.rooms.get(client_id), principal
    ) == "forbidden":
        raise RoomForbiddenError(client_id)
    if client_id not in app.state.rooms:
        if len(app.state.rooms) >= _MAX_ROOMS:
            raise RoomCapacityExceeded(
                f"ROOM_CAPACITY_EXCEEDED: {_MAX_ROOMS} eşzamanlı oda sınırına ulaşıldı"
            )
        executor = PinealExecutor(
            log_callback=lambda lvl, msg: sync_log(client_id, lvl, msg),
            emit_event_callback=lambda evt: sync_event(client_id, evt),
            snapshot_callback=lambda s: sync_snapshot(client_id, s)
        )
        # [KASA MANDALI] Arama motoru kasa gerçeğini CANLI okur (anlık görüntü
        # bayatlamaz): kasa kilitlendiği anda Tavily/SerpAPI/Exa/DuckDuckGo
        # dâhil HİÇBİR dış arama isteği oluşturulmaz. Kararın tek sahibi
        # `_check_vault_interlock`'tur; motor kasa durumunu kendisi uydurmaz.
        executor.search_engine.set_vault_state(
            lambda: _check_vault_interlock(client_id)
        )
        # Otomatik Kasa (.pineal_vault.json / .env) yüklemesi
        vault = _load_vault()

        # KASA SEMASI: `providers.{ad}.api_key` (operator envanteri) + eski
        # duz `provider_keys` (ayni dosyada varsa ezer). Ham dict'ler odada
        # BARINMAZ: okunur okunmaz dusurulur (sir hijyeni), yalniz uygulanan/
        # atlanan ID listeleri isaretlenir (deger asla).
        file_provider_keys, file_or_key, file_skipped = _extract_vault_provider_keys(vault)
        vault.pop("providers", None)
        vault.pop("provider_keys", None)

        # Check if local 9router proxy is configured
        is_9router = (
            "20128" in os.getenv("OPENROUTER_BASE_URL", "")
            or "20128" in os.getenv("NINEROUTER_BASE_URL", "")
        )
        ninerouter_key = os.getenv("NINEROUTER_API_KEY") or os.getenv("PINEAL_LLM_API_KEY") or os.getenv("OPENROUTER_API_KEY")

        if is_9router and ninerouter_key and ninerouter_key.startswith("sk-pineal"):
            api_key = ninerouter_key
        else:
            api_key = vault.pop("api_key", None) or file_or_key or os.getenv("OPENROUTER_API_KEY")

        is_global_op = principal in (None, "root")
        if _is_real_key(api_key):
            executor.llm_gateway.set_key(api_key)
            if is_global_op:
                if shadow_executor is not None and getattr(shadow_executor, "llm_gateway", None) is not None:
                    shadow_executor.llm_gateway.set_key(api_key)
                if dialogue_manager is not None and getattr(dialogue_manager, "llm", None) is not None:
                    dialogue_manager.llm.set_key(api_key)
            vault["or_key"] = True

        if is_global_op:
            if _is_real_key(file_provider_keys.get("google-gemini")):
                os.environ.setdefault("GEMINI_API_KEY", file_provider_keys["google-gemini"])
            if _is_real_key(file_provider_keys.get("google-gemini-backup")):
                os.environ.setdefault("GEMINI_BACKUP_API_KEY", file_provider_keys["google-gemini-backup"])

        if file_provider_keys:
            applied = []
            for provider_id, provider_key in file_provider_keys.items():
                if not _is_real_key(provider_key):
                    file_skipped["malformed"].append(str(provider_id))
                    continue
                try:
                    executor.llm_gateway.set_provider_key(provider_id, provider_key)
                    applied.append(str(provider_id))
                except (ValueError, AttributeError):
                    file_skipped["unknown"].append(str(provider_id))
            if applied:
                vault["provider_keys_set"] = sorted(set(applied))
        if file_skipped["unknown"] or file_skipped["malformed"]:
            vault["provider_keys_skipped"] = {
                "unknown": sorted(set(file_skipped["unknown"])),
                "malformed": sorted(set(file_skipped["malformed"])),
            }
            logger.warning(
                "VAULT_PROVIDERS_SKIPPED: unknown=%s malformed=%s",
                vault["provider_keys_skipped"]["unknown"],
                vault["provider_keys_skipped"]["malformed"],
            )

        tavily = vault.get("tavily_key") or os.getenv("TAVILY_API_KEY")
        serpapi = vault.get("serpapi_key") or os.getenv("SERPAPI_API_KEY") or os.getenv("SERPAPI_KEY")
        exa = vault.get("exa_key") or os.getenv("EXA_API_KEY")
        if not _is_real_key(tavily):
            tavily = None
        if not _is_real_key(serpapi):
            serpapi = None
        if not _is_real_key(exa):
            exa = None
        if is_global_op:
            if tavily:
                os.environ.setdefault("TAVILY_API_KEY", tavily)
            if serpapi:
                os.environ.setdefault("SERPAPI_API_KEY", serpapi)
            if exa:
                os.environ.setdefault("EXA_API_KEY", exa)
        if tavily or serpapi or exa:
            executor.search_engine.set_keys(tavily=tavily, serpapi=serpapi, exa=exa)
            vault["search_keys"] = True
        # Vault explicit value wins; otherwise honour USE_LOCAL_LLM env
        # (do not treat missing key as False when env says true).
        if "use_local" in vault:
            use_local = bool(vault.get("use_local"))
        else:
            use_local = os.getenv("USE_LOCAL_LLM", "false").lower() == "true"
        executor.llm_gateway.use_local = use_local

        app.state.rooms[client_id] = {
            # [KASA MANDALI] Oda kendi kimliğini taşır: tarayıcı oturumu ve
            # arama motoru mandalı bu kimlikle interlock'a bağlanır.
            "client_id": client_id,
            "_owner": principal,  # [P0] odayı oluşturan OPERATÖR KİMLİĞİ
            "executor": executor,
            "vault": vault,
            "websockets": set(),
            "logs": [],
            # ASPASIA PROMOTION: ayni kisi + denetim arayuzu + tek yazma kanali.
            # Komut dispatch'i /api/initiate'in kullandigi GERCEK görev akisina
            # baglidir; ikinci bir orchestrator yoktur.
            "aspasia": (AspasiaChief(
                llm_gateway=executor.llm_gateway,
                command_gateway=AspasiaCommandGateway(
                    dispatch=_aspasia_command_dispatch,
                    gateway=executor.llm_gateway,
                ),
                executor=executor,
            ) if AspasiaChief else None),
            "queue": asyncio.Queue(maxsize=2000),
            "sender_task": None,
            "mission_tasks": {},
            "lifecycle": TaskLifecycleRegistry(),
            "telemetry_delivery": {
                "state": "NORMAL",
                "dropped_messages_total": 0,
                "dropped_event_count": 0,
                "dropped_by_kind": {},
                # [BOSS-11] Çerçeve hataları aynı sözleşmede (şema sabit kalsın).
                "frame_errors_total": 0,
                "frame_errors_by_kind": {},
            },
        }
        # FIFO gonderici: tum log/event/snapshot/result mesajlari sirayla iletilir.
        try:
            loop = asyncio.get_running_loop()
            app.state.rooms[client_id]["sender_task"] = loop.create_task(
                _room_sender(app.state.rooms[client_id])
            )
        except RuntimeError as exc:
            # Beklenen yol: senkron bağlamda (event loop yok) oda kurulumu.
            # Yutulmuyor — debug iziyle bırakılır.
            logger.debug("[get_room] event loop yok (senkron bağlam), sender task kurulmadı: %s", exc)
    _prune_room_stale_state(app.state.rooms[client_id])  # [AUDIT R1]
    return app.state.rooms[client_id]

def get_executor(client_id: str) -> PinealExecutor:
    return get_room(client_id)["executor"]

def get_vault(client_id: str) -> dict:
    return get_room(client_id)["vault"]


def _room_browser(room: dict) -> BrowserSession:
    """Oda başına tek canlı tarayıcı (lazy).

    [KASA MANDALI] Oturuma CANLI kasa mandalı bağlanır: operatör kasayı
    kilitlediği anda AÇIK tarayıcı da bir daha dışarı çıkamaz (yalnızca
    `close()` çalışır — o dış hareket değil, kanalı kapatma eylemidir).
    """
    sess = room.get("browser")
    client_id = room.get("client_id", "default")
    guard = lambda: _check_vault_interlock(client_id)  # noqa: E731 — kapanış, kısa ömürlü
    if sess is None:
        sess = BrowserSession(vault_guard=guard)
        room["browser"] = sess
    else:
        sess.set_vault_guard(guard)
    return sess




# ---------------------------------------------------------------
# TELEMETRI BUS — oda basina FIFO kuyruk (ADIM 3)
# Oncesi: sync_* -> loop.create_task(...) deseninde eventler 'result'
# mesajiyla yarisiyor, ilk canli testte hic event ulasmiyordu.
# Simdi: her mesaj kuyruga girer, tek gonderici SIRAYLA iletir.
# ---------------------------------------------------------------

async def _room_sender(room: dict):
    queue: asyncio.Queue = room["queue"]
    while True:
        kind, payload = await queue.get()
        try:
            if kind == "log":
                await _send_log(room, payload)
            elif kind == "event":
                await _send_event(room, payload)
            elif kind == "snapshot":
                await _send_snapshot(room, payload)
            elif kind == "result":
                await _send_result(room, payload)
            elif kind == "result_error":
                await _send_result_error(room, payload)
            elif kind == "speech":
                await _send_speech(room, payload)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # gonderici task asla olmemeli
            # [BOSS-11] Eskiden yalnız print ediliyordu: kaybolan çerçeve
            # telemetride görünmüyordu. Artık oda durumu DEGRADED işaretlenir.
            _record_frame_error(room, kind, e)
            logger.warning("[room_sender] hata: %s: %s", type(e).__name__, e)

def _lifecycle(room: dict) -> TaskLifecycleRegistry:
    return room.setdefault("lifecycle", TaskLifecycleRegistry())


# [AUDIT R1] Oda-özel, task_id/event anahtarlı yapılar HİÇBİR temizliğe
# sahipken WS'li odalar evict'ten muaf (ölümsüz) -> monoton sızıntı
# (P0-2/P0-5 deseninin üçüncü tekrarı, bu sefer tetikleyicisiz). Ölçülen alt
# sınır: 2000 görev/oda -> 4.6 MB (1 event/görev); gerçek görev ~30-60 event
# taşıyarak 50-100 KB/görev'e çıkar. Çözüm: terminal durum + retention TTL
# (PINEAL_LIFECYCLE_RETENTION_SECONDS, 1800 sn) + sert tavanlar. Etki: oda
# belleği "retention x görev hızı" ile sınırlı, toplam görev sayısı ile değil.
_ROOM_PRUNE_INTERVAL_SECONDS = 30.0
_ROOM_ACTIVE_TASKS_CAP = _bounded_env_int("PINEAL_ROOM_ACTIVE_TASKS_CAP", 256, 1, 100_000)
_ROOM_INTERVENTIONS_CAP = _bounded_env_int("PINEAL_ROOM_INTERVENTIONS_CAP", 512, 1, 100_000)
_TERMINAL_PIPELINE_STATES = frozenset({
    "completed", "partially_completed", "failed",
    # [BOSS-8] Görev bütçesi doldu → terminal. Bu kümede olmazsa terminal
    # işaretleme yolu durumu "failed"a ezer (ölçüldü: timed_out → failed).
    "timed_out",
    "cancelled", "canceled",
    "halted_evidence", "halted_frequency", "halted_critical", "halted_user",
})


def _snapshot_status(snap) -> str:
    """Snapshot.status'un küçük harfli KADAR değerini döndürür.

    [AUDIT N1] PipelineStatus bir str-mixin enum'dur; Python 3.11'de
    `str(enum_uyesi)` -> 'PipelineStatus.COMPLETED' (değeri DEĞİL).
    Eski kod `str(snap.status).lower()` yazdığı için GERÇEK TaskSnapshot
    durumları ASLA terminal kümesine eşleşmiyordu (retention trim'i
    gerçek snapshot'larda hiç çalışmıyordu; üniteler string-tabanlı sahte
    sınıf kullandığı için yeşil görünüyordu). `.value` enum ve string'i
    birden doğru ele alır.
    """
    status = getattr(snap, "status", "")
    value = getattr(status, "value", status)
    return str(value).lower()


def _close_active_task(room: dict, task_id: Optional[str], status: str) -> bool:
    """[BOSS-2] Oda kaydını TERMİNAL duruma çevirir (hayalet görev yasağı).

    Röntgen bulgusu: ``active_tasks`` kaydı yalnız ``_send_snapshot`` ile
    yazılır. Görev zaman aşımına uğrar, iptal edilir veya beklenmeyen bir
    istisnayla düşerse görevin SON snapshot'ı "processing" olarak kalır ve
    hiçbir kod yolu onu güncellemez. ``_prune_room_stale_state`` terminal
    olmayan kaydı bilinçli olarak SİLMEZ (bkz. [AUDIT N1]); sonuç: kayıt
    sonsuza kadar "aktif" sayılır, ``_active_tasks_full`` odayı doygun görür
    ve oda KALICI 503 verir (ölçüldü: tavan 2, 3 askıda görev → kalıcı kilit).

    Bu fonksiyon kaydı öldürmez, ÖLDÜĞÜNÜ İŞARETLER: durum terminal kümesine
    yazılır (snapshot nesnesi paylaşıldığı için UI son durumu görebilir),
    retention sweep de kaydı normal yoldan düşürebilir.

    Dönüş: durum gerçekten değiştirildiyse True.
    """
    if not task_id:
        return False
    active = room.get("active_tasks")
    if not isinstance(active, dict):
        return False
    snapshot = active.get(task_id)
    if snapshot is None:
        return False
    if _snapshot_status(snapshot) in _TERMINAL_PIPELINE_STATES:
        return False
    normalized = str(status or "").lower()
    if normalized not in _TERMINAL_PIPELINE_STATES:
        # Bilinmeyen durum asla terminal sayılmaz; dürüst varsayılan "failed".
        normalized = "failed"
    try:
        from agent_core.domain.pipeline_status import PipelineStatus

        setattr(snapshot, "status", PipelineStatus(normalized))
    except Exception:
        try:
            setattr(snapshot, "status", normalized)
        except Exception:
            return False
    # Not: kayıt zamanı SIFIRLANMAZ — kapalı kayıt retention penceresini
    # hak etmek için bekletilmez; [AUDIT R1] sözleşmesi "oda belleği =
    # retention x görev hızı" ile sınırlı kalır ve hayalet hiç birikmez.
    room.setdefault("_active_tasks_ts", {}).setdefault(task_id, time.monotonic())
    return True


def _finalize_finished_missions(room: dict) -> None:
    """Bitiş sinyali ALINMIŞ görevlerin oda kayıtlarını terminal duruma sabitler.

    Kaynak yalnız ``room["_finished_missions"]`` kümesidir: mission task'inin
    done_callback'i (normal dönüş, istisna, iptal, timeout, kapanış) oraya
    task_id yazar. Böylece odaya snapshot basan ama ``mission_tasks``'a hiç
    girmeyen (kaydı olmayan) bir iş akışı YANLIŞLIKLA "failed" işaretlenmez —
    yalnız gerçekten bitmiş görevler kapatılır.

    Kayıt hâlâ terminal değilse kapatılır; zaten terminal ise (ör.
    "partially_completed") gerçek durum ASLA ezilmez.
    """
    finished = room.get("_finished_missions")
    if not isinstance(finished, set) or not finished:
        return
    active = room.get("active_tasks")
    for task_id in list(finished):
        _close_active_task(room, task_id, "failed")
        snapshot = (active or {}).get(task_id)
        if snapshot is None or _snapshot_status(snapshot) in _TERMINAL_PIPELINE_STATES:
            finished.discard(task_id)


# [BOSS-5] Deterministik 7-sütun ve psikodinamik derinlik çıktıları hesaplanıyordu
# ama hiçbir WS payload'ına girmiyordu (ne snapshot ne result): UI'de o veriyi
# gösterecek bileşen (PillarFeed) hiçbir zaman veri alamıyordu. `pillar_bundle`
# yedi raporun TAM kopyası olduğu için yayında TEKRAR EDİLMEZ; kanonik tam kayıt
# mühürde (evidence_chain) tutulur.
_PILLAR_SNAPSHOT_FIELDS = (
    "frequency_map", "seismos_events", "void_map", "strata_map",
    "gravity_map", "pulse_map", "key_matrix",
)


def _pillar_payload_fields(source: Any) -> dict:
    fields = {
        name: _json_field(getattr(source, name, None))
        for name in _PILLAR_SNAPSHOT_FIELDS
    }
    fields["psychodynamic_depth"] = _json_field(
        getattr(source, "psychodynamic_depth", None)
    )
    return fields


def _json_field(val: Any) -> Any:
    """Pydantic modeli → JSON modu; aksi hâlde değeri olduğu gibi döndürür."""
    if val is None:
        return None
    if hasattr(val, "model_dump"):
        return val.model_dump(mode="json")
    return val


def _prune_room_stale_state(room: dict) -> None:
    """Odanın task_id ile büyüyen yapılarını retention/tavanla geri kazanır.

    Çağrı sıklığı yüksek (her broadcast); maliyet oda başına ~30 sn'de bir
    O(N) taramaya amortize edilir (tek float karşılaştırması).
    """
    now = time.monotonic()
    last = room.get("_stale_prune_ts", 0.0)
    if now - last < _ROOM_PRUNE_INTERVAL_SECONDS:
        return
    room["_stale_prune_ts"] = now

    # 1) Lifecycle registry: terminal (+ canlı olmayan askıda) eski run'lar.
    try:
        live = set((room.get("mission_tasks") or {}).keys())
        _lifecycle(room).sweep(now, live_task_ids=live)
    except Exception as exc:
        logger.warning(
            "[_prune_room_stale_state] beklenmeyen hata (Exception) yutulmadı — iz bırakıldı: %s", exc, exc_info=True
        )

    # 2) active_tasks: terminal snapshot'lar retention dolunca düşer; sert
    # tavan aşımında EN ESKİ terminal (hepsi terminal değilse en eski kayıt)
    # düşer. Girdi zamanı paralel ts sözlüğünde izlenir (snapshot'ta
    # güvenilir zaman damgası yok).
    _finalize_finished_missions(room)
    active = room.get("active_tasks")
    if isinstance(active, dict) and active:
        ts = room.setdefault("_active_tasks_ts", {})
        retention = 1800.0
        try:
            retention = _lifecycle(room).retention_seconds
        except Exception as exc:
            logger.warning(
                "[_prune_room_stale_state] beklenmeyen hata (Exception) yutulmadı — iz bırakıldı: %s", exc, exc_info=True
            )
        for task_id in [
            t for t, snap in active.items()
            if _snapshot_status(snap) in _TERMINAL_PIPELINE_STATES
            and now - ts.get(t, 0.0) > retention
        ]:
            active.pop(task_id, None)
            ts.pop(task_id, None)
        # [AUDIT N1] Tavan trim'i ARTIK DURUM FARKINDA: yalnız TERMINAL
        # kayıtlar düşer (en eski önce). Aktif (processing) snapshot'lar
        # ASLA sessizce silinmez — eskiden en eski kayıt terminal OLSA BİLE
        # aktifse silinir, görev /api/tasks + UI'da görünmez (hayalet) olur,
        # mission timeout'a kadar arka planda çalışmaya devam ederdi
        # (ölçülen: 300 aktiften 44 hayalet). Aktif tek başına tavanı
        # aşıyorsa odayı "doymuş" sayarız ve yeni görev 503 alır
        # (_active_tasks_full).
        overflow = len(active) - _ROOM_ACTIVE_TASKS_CAP
        if overflow > 0:
            terminals = sorted(
                (
                    t for t, snap in active.items()
                    if _snapshot_status(snap) in _TERMINAL_PIPELINE_STATES
                ),
                key=lambda t: ts.get(t, 0.0),
            )
            for task_id in terminals[:overflow]:
                active.pop(task_id, None)
                ts.pop(task_id, None)
        for stale_ts in [t for t in ts if t not in active]:
            ts.pop(stale_ts, None)

    # 3) interventions: audit listesi sert tavanla (en eski düşer).
    interventions = room.get("interventions")
    if isinstance(interventions, list):
        overflow = len(interventions) - _ROOM_INTERVENTIONS_CAP
        if overflow > 0:
            del interventions[:overflow]


def _active_tasks_full(room: dict) -> bool:
    """[AUDIT N1] Odada AKTİF (terminal olmayan) snapshot sayısı tavanı aşıyor mu?

    Tavan trim'i aktifleri sessizce silmediği (hayalet yasağı) için, aktif
    işyükü tavanı dolduğunda yeni görev kabulü 503 ile reddedilir. O(N)
    tarama yalnız initiate yollarında (rate-limit 5/dk) çalışır.
    """
    active = room.get("active_tasks")
    if not isinstance(active, dict):
        return False
    # [BOSS-2] Biten görevler terminal işaretlenmeden doygunluk kararı verilmez:
    # aksi hâlde hayalet kayıt odayı kalıcı 503'e kilitler.
    _finalize_finished_missions(room)
    full = 0
    for snap in active.values():
        if _snapshot_status(snap) not in _TERMINAL_PIPELINE_STATES:
            full += 1
            if full > _ROOM_ACTIVE_TASKS_CAP:
                return True
    return False


def _delivery_status(room: dict) -> dict:
    delivery = room.setdefault("telemetry_delivery", {
        "state": "NORMAL",
        "dropped_messages_total": 0,
        "dropped_event_count": 0,
        "dropped_by_kind": {},
    })
    return {
        "state": delivery["state"],
        "dropped_messages_total": delivery["dropped_messages_total"],
        "dropped_event_count": delivery["dropped_event_count"],
        "dropped_by_kind": dict(delivery["dropped_by_kind"]),
        # [BOSS-11] Çerçeve hataları artık raporlanır (eskiden sessizdi).
        "frame_errors_total": delivery.get("frame_errors_total", 0),
        "frame_errors_by_kind": dict(delivery.get("frame_errors_by_kind", {})),
    }


def _record_queue_drop(room: dict, kind: str) -> None:
    _delivery_status(room)
    delivery = room["telemetry_delivery"]
    delivery["state"] = "DEGRADED_QUEUE_OVERFLOW"
    delivery["dropped_messages_total"] += 1
    delivery["dropped_by_kind"][kind] = delivery["dropped_by_kind"].get(kind, 0) + 1
    if kind == "event":
        delivery["dropped_event_count"] += 1


def _enqueue(client_id: str, item: tuple):
    if client_id in app.state.rooms:
        room = app.state.rooms[client_id]
        q: asyncio.Queue = room["queue"]
        try:
            q.put_nowait(item)
        except asyncio.QueueFull:
            try:
                dropped_kind, _ = q.get_nowait()  # Explicit drop-oldest policy.
                _record_queue_drop(room, dropped_kind)
            except asyncio.QueueEmpty as exc:
                logger.warning(
                    "[_enqueue] beklenmeyen hata (QueueEmpty) yutulmadı — iz bırakıldı: %s", exc, exc_info=True
                )
            try:
                q.put_nowait(item)
            except asyncio.QueueFull:
                # Defensive accounting if another producer fills the slot.
                _record_queue_drop(room, item[0])

# [FIX #6] WebSocket gönderimi oda (ROOM) ile sınırlıdır. Eski kod
# app.state.rooms'daki TÜM odaların soketlerini topluyordu: bir odanın
# log/telemetri payload'u (profil verisi içerebilir) HER istemciye
# sızdırılıyordu. Ayrıca send_text üzerinde bekleme süresi yoktu: yavaş/
# ölü soketler yayını asılı bırakırdı ve asla temizlenmezdi.
_WS_SEND_TIMEOUT_S = 5.0


def _ws_json(data: dict) -> str:
    """[BOSS-11] WS çerçeveleri için TEK serileştirme sözleşmesi.

    Mühür (canonical memory) `json.dumps(..., default=str)` kullanır; WS ise
    çıplak `json.dumps` çağırıyordu. `model_dump()` bugün JSON-uyumlu ama tek
    bir Enum/datetime alanı eklendiğinde çerçeve sessizce kaybolurdu
    (bkz. schemas/telemetry.py:98). İki yol aynı sözleşmeyi paylaşır.
    """
    return json.dumps(data, ensure_ascii=False, default=str)


def _record_frame_error(room: dict, kind: str, exc: BaseException) -> None:
    """Çerçeve üretim/gönderim hatası görünür olsun: sessiz yutma yok."""
    _delivery_status(room)
    delivery = room["telemetry_delivery"]
    delivery["state"] = "DEGRADED_FRAME_ERROR"
    delivery["frame_errors_total"] = delivery.get("frame_errors_total", 0) + 1
    delivery.setdefault("frame_errors_by_kind", {})
    delivery["frame_errors_by_kind"][kind] = delivery["frame_errors_by_kind"].get(kind, 0) + 1
    room.setdefault("frame_error_samples", [])
    room["frame_error_samples"].append(f"{kind}: {type(exc).__name__}: {exc}"[:200])
    del room["frame_error_samples"][:-5]


async def _send_ws(room: dict, payload: str) -> None:
    ws_set = room.get("websockets", set())
    for ws in list(ws_set):
        try:
            await asyncio.wait_for(ws.send_text(payload), timeout=_WS_SEND_TIMEOUT_S)
        except Exception as exc:
            # Ölü/açık soket: odaya ait setten at; yayına diğerleriyle devam.
            # Yutulmuyor — debug iziyle bırakılır (sessiz körleşme yok).
            logger.debug("[_send_ws] soket gönderimi başarısız, setten atıldı: %s", exc)
            ws_set.discard(ws)

async def _send_log(room: dict, payload: tuple):
    level, msg = payload
    ts = datetime.now().strftime("%H:%M:%S")
    if "logs" not in room: room["logs"] = []
    room["logs"].append(f"[{ts}] [{level}] {msg}")
    if len(room["logs"]) > 50: room["logs"].pop(0)
    await _send_ws(room, _ws_json({"type": "log", "ts": ts, "level": level, "msg": msg}))

async def _send_speech(room: dict, payload: dict):
    """[FAZ C · C2/C3] Konuşma durumu UI'a akar: speaking / idle / denied."""
    await _send_ws(room, _ws_json({"type": "speech", **payload}))


def broadcast_speech(client_id: str, payload: dict):
    _enqueue(client_id, ("speech", payload))


def broadcast_log(client_id: str, level: str, msg: str):
    _enqueue(client_id, ("log", (level, redact_text(msg))))

def sync_log(client_id: str, level: str, msg: str):
    broadcast_log(client_id, level, msg)

async def _send_event(room: dict, telemetry: Any):
    delivery = _delivery_status(room)
    telemetry = telemetry.model_copy(update={
        "delivery_state": delivery["state"],
        "dropped_event_count": delivery["dropped_event_count"],
    })
    # [AUDIT R1] Eski `room["events"]` birikimi SİLİNDİ: eklenen telemetri
    # hiçbir yerde okunmuyordu (grep: yalnız append) — saf bellek sızıntısıydı.
    # Canlı akış `websockets` üzerinden gidiyor; oda geçmişine gerek yok.
    await _send_ws(room, telemetry.model_dump_json())


def broadcast_event(client_id: str, event: Any):
    room = app.state.rooms.get(client_id)
    if room is None:
        return
    _prune_room_stale_state(room)  # [AUDIT R1]
    if hasattr(event, "model_dump"):
        clean_event_data = redact_structure(event.model_dump(mode="json"))
        event = type(event).model_validate(clean_event_data)
    decision = _lifecycle(room).record_event(event)
    if decision.accepted:
        _enqueue(client_id, ("event", decision.envelope))

def sync_event(client_id: str, event: Any):
    broadcast_event(client_id, event)

async def _send_snapshot(room: dict, snapshot: Any):
    def _dump_field(val):
        if val is None:
            return None
        if hasattr(val, "model_dump"):
            return val.model_dump(mode="json")
        return val

    snapshot_telemetry = dict(getattr(snapshot, "telemetry", None) or {})
    snapshot_telemetry["delivery"] = _delivery_status(room)
    snapshot_telemetry["lifecycle"] = _lifecycle(room).metrics()

    payload = _ws_json({
        "type": "snapshot_update",
        **task_state_fields(snapshot),
        "task_id": snapshot.task_id,
        "current_agent": snapshot.current_agent,
        "status": snapshot.status,
        "planned_agents": snapshot.planned_agents,
        "completed_agents": snapshot.completed_agents,
        "halted_reason": getattr(snapshot, "halted_reason", None),
        "resonance_score": getattr(snapshot, "resonance_score", None),
        # [P6 · CANLI PANEL] Kanal defteri ANLIK yayınlanır. Veri snapshot
        # nesnesinde ZATEN var (task_executor: status.channel_status — kazıma
        # kanalları + OSINT/deep_scan çözümlemeleri) ama WS payload'ına
        # serileştirilmiyordu -> panel "hangi modül nerede çalışıyor"
        # sorusunu görev bitene kadar CEVAPLAYAMIYORDU. Paralel kaynak YOK:
        # aynı SoT (snapshot.channel_status) doğrudan yayınlanır.
        "channel_status": list(getattr(snapshot, "channel_status", None) or []),
        "evidence_chain": redact_structure(getattr(snapshot, "evidence_chain", []) or []),
        "holistic_profile": _dump_field(getattr(snapshot, "holistic_profile", None)),
        "follower_audit": _dump_field(getattr(snapshot, "follower_audit", None)),
        "timing_forensics": _dump_field(getattr(snapshot, "timing_forensics", None)),
        "depth_report": _dump_field(getattr(snapshot, "depth_report", None)),
        "visual_evidence": _dump_field(getattr(snapshot, "visual_evidence", None)),
        "shadow_profile": _dump_field(getattr(snapshot, "shadow_profile", None)),
        "osint_footprint": _dump_field(getattr(snapshot, "osint_footprint", None)),
        **_pillar_payload_fields(snapshot),
        "telemetry": snapshot_telemetry,
        "runs": {
            name: _serialize_run_entry(r, with_timestamps=True)
            for name, r in snapshot.agent_runs.items()
        }
    })
    if "active_tasks" not in room:
        room["active_tasks"] = {}
    room["active_tasks"][snapshot.task_id] = snapshot
    room.setdefault("_active_tasks_ts", {})[snapshot.task_id] = time.monotonic()
    await _send_ws(room, payload)

def broadcast_snapshot(client_id: str, snapshot: Any):
    room = app.state.rooms.get(client_id)
    if room is None:
        return
    _prune_room_stale_state(room)  # [AUDIT R1]
    decision = _lifecycle(room).accept_snapshot(snapshot)
    if decision.accepted:
        _enqueue(client_id, ("snapshot", snapshot))

def sync_snapshot(client_id: str, snapshot: Any):
    (app.state.ckpt_persist(client_id, snapshot) if hasattr(app.state, "ckpt_persist") else None)
    broadcast_snapshot(client_id, snapshot)

@app.websocket("/ws/{client_id}")
async def websocket_endpoint(websocket: WebSocket, client_id: str):
    """Canlı telemetri soketi — ince rota sarmalayıcısı.

    Oturum mantığı `backend/routes/websocket.py` modülündedir
    (API_MONOLITH_SPLIT_PLAN §3 satır 66'nın öngördüğü modül); ölçülen üç
    kusur — /ws/* hız sınırı yoktu, oda sahipliği yoktu, auth_ok sahiplikten
    önce gidiyordu — orada kapatılır. Bağımlılıklar ENJEKTE edilir: modül
    `backend.api`'yi içe aktarmaz (dairesel bağımlılık yok).
    """
    await run_telemetry_socket(
        websocket,
        client_id,
        get_room=get_room,
        rate_limit=rate_limit,
        room_capacity_error=RoomCapacityExceeded,
        http_exception=HTTPException,
    )





# [API-BÖLME 7 · 2026-10-23] Mobil danışman köprüsü `/api/mobile/coach`
# ayrı modüle taşındı (`backend/routes/mobile_coach.py`): Android doğrudan
# Gemini'yi çağırmak yerine bu uçtan geçer. Satır yerine MODÜL çıkarıldı.
from backend.routes.mobile_coach import register_mobile_coach_routes
from backend.routes.hook_studio import register_hook_studio_routes
from backend.routes.lilith import register_lilith_routes
from backend.routes.brain_hub import register_brain_hub_routes

def _room_gateway(client_id: Optional[str] = None):
    if _get_principal() not in (None, "root") and client_id:
        return get_executor(client_id).llm_gateway
    return getattr(aspasia_chief, "llm", None)


VAULT_LOCKED_MESSAGE = (
    "VAULT KİLİTLİ: Operatör anahtarı çevrilmeden dış dünyaya hiçbir istek "
    "(OSINT, tarama, web kazıma, public-web araması, tarayıcı) çıkamaz. "
    "Önce /api/vault ile anahtar girin veya Tauri kasasını açın."
)

#: Kasa kilitliyken SERT reddedilen (HTTP 423 Locked) dış-çıkış uçları.
VAULT_EGRESS_ROUTES: frozenset = frozenset({
    "/api/initiate",
    "/api/browser/open",
    "/api/browser/shot",
    "/api/browser/state",
    "/api/browser/click",
    "/api/browser/type",
    "/api/browser/press",
    "/api/browser/back",
    "/api/browser/save",
    "/api/experimental/maigret/scan",
    "/api/experimental/holehe/scan",
    "/api/experimental/crawl/fetch",
    "/api/experimental/socid/extract",
    "/api/experimental/interpreter/execute",
    "/api/scraper/authorize-alternative",
    "/api/experimental/shadow/analyze",
    "/api/experimental/shadow/generate",
    "/api/experimental/chat/respond",
})

#: Bilinçli muafiyetler — denetimde GÖRÜNÜR olsun diye isim isim yazıldı.
VAULT_EGRESS_EXEMPT_ROUTES: frozenset = frozenset({
    "/api/browser/close",
    "/api/experimental/stealth",
})


def _vault_locked_response(client_id: str) -> JSONResponse:
    """Kasa kilitli cevabının TEK biçimi (423 Locked + makine-okunur kod)."""
    return JSONResponse(
        {
            "error": {"code": "VAULT_LOCKED", "message": VAULT_LOCKED_MESSAGE},
            "vault_locked": True,
            "client_id": client_id,
        },
        status_code=423,
    )


def _require_subject_consent(declared: object, what: str) -> Optional[JSONResponse]:
    """Açık rıza yoksa 423. Yalnız True geçer; None/False ret."""
    if declared is True:
        return None
    return JSONResponse(
        {
            "error": {
                "code": "CONSENT_REQUIRED",
                "message": (
                    f"Açık rıza beyanı gerekli: {what}. "
                    "Hedef kişinin rızasının alındığını arayüzden beyan edin."
                ),
            }
        },
        status_code=423,
    )


def _require_vault_open(client_id: str) -> Optional[JSONResponse]:
    """DIŞ-ÇIKIŞ KAPISI. Kasa açıksa ``None``, kilitliyse 423 cevabı döner.

    Her dış-ağ/tarayıcı ucu gövdesinin İLK işi olarak bunu çağırmak
    zorundadır::

        if (locked := _require_vault_open(req.client_id)) is not None:
            return locked

    Kararın tek sahibi `_check_vault_interlock`'tur (dosya VARLIĞI değil,
    GERÇEK anahtar malzemesi kilidi açar). Arıza olursa dar taraf: KİLİTLİ.
    """
    try:
        unlocked = _check_vault_interlock(client_id)
    except Exception:
        # Sessiz yutma YOK (fail-closed + izlenebilir): mandal okunamadıysa
        # bu bir arızadır, loglanır ve istek reddedilir.
        logger.error(
            "KASA MANDALI OKUNAMADI — dar taraf: KİLİTLİ (client_id=%s)",
            client_id, exc_info=True,
        )
        return _vault_locked_response(client_id)
    if unlocked:
        # [E-GÖZ2-3 · YAPRAK HAT] Sınır kapısı açıldı → aynı istek görevi
        # işaretlenir: egress/holehe/scraper yaprak katmanı bu yetkiyi okur
        # (üretimde kapı atlanırsa ikinci savunma devrededir).
        from agent_core.scraper.vault_gate import mark_vault_egress_authorized

        mark_vault_egress_authorized()
        return None
    logger.warning(
        "KASA MANDALI: dış-çıkış isteği reddedildi (client_id=%s, kasa kilitli)",
        client_id,
    )
    return _vault_locked_response(client_id)


# ─── ÇOCUK KİLİDİ — API GİRİŞİ (Tüzük Md.2 · değiştirilemez ürün kuralı) ───
# ÖLÇÜM (2026-10-07): `grep -c 'MinorGate\|minor_gate' backend/api.py` → 0.
# Kilit yalnız capability koşucusunda yaşıyordu ve oraya da ancak
# `PolicyState.minor_case` DOLDURULURSA ulaşıyordu; API sınırı hiç
# doldurmuyordu. Yani operatör bir hedefi çocuk olarak beyan etse bile istek
# kapıda DURDURULMUYOR, iş derine iniyordu. Kilidin varlığı, ikinci bir yol
# açık kaldığı sürece güvence değildir — kapı bu yüzden BURADA.
#
# SIRA: çocuk kilidi kasa kapısından ÖNCE gelir (koşucudaki sıra: çocuk →
# politika; `runner.py` "politika kapılarından ÖNCE"). Tersi durumda denetim
# izinde "VAULT_LOCKED" görünür ve çocuk ihlali maskelenir.
#
# YAŞ UYDURULMAZ: istekte yaş sinyali yoktur, bu katman yaş tahmin etmez.
# Operatör beyan eder; beyan "izin" DEĞİL "dur" demektir — dört şart tamam
# değilse istek gövdesi HİÇ ÇALIŞMADAN 451 döner ve karar deftere yazılır.
MINOR_BLOCKED_MESSAGE = (
    "ÇOCUK KİLİDİ: 18 yaş altı bir hedef için araştırma açılamaz. "
    "Tek istisna kayıp/yaralanma vakasıdır ve dört şartın TAMAMI gerekir: "
    "ailenin bilgisi + net sebep + doğrulama + konsorsiyum onayı (en az 2). "
    "Beyan 'dur' demektir; eksik beyan kilidi açmaz."
)








# --- Görev geçmişi ve veri silme (FAZ 3 / etik çerçeve: kişisel veri hedefli
#     sistemde retention hakkı): bellekteki kanıt dosyaları listelenir ve
#     KALICI olarak silinir.
#
#     [MONOLİT RATCHET] `GET /api/tasks` gövdesi `backend/routes/tasks.py`
#     modülüne taşındı (tavan 6000 satır; kural: yeni uç nokta eklemek yerine
#     MODÜL ÇIKAR). Rota burada KAYDEDİLİR ki `/` statik mount'undan ÖNCE
#     sıralansın; bağımlılıklar ENJEKTE edilir (modül `backend.api`'yi içe
#     aktarmaz, dairesel bağımlılık yok). ---
app.get("/api/tasks")(
    list_visible_tasks(get_room=get_room, principal_getter=_get_principal)
)



def _terminate_mission(client_id: str, task_id: str, action: str, reason: str):
    # [AUDIT R3] task_id doğrulaması: DELETE'teki INVALID_TASK_ID sözleşmesi
    # cancel/halt'e de taşınır (regex + uzunluk). Uzun `reason` da sınırlanır
    # (WS'e + oda durumuna akıyordu).
    try:
        if len(task_id) > _MAX_TASK_ID_LENGTH:
            raise ValueError
        validate_identifier(task_id, field="task_id")
    except ValueError:
        return JSONResponse(
            {"error": {"code": "INVALID_TASK_ID", "message": "Invalid task identifier"}},
            status_code=400,
        )
    if len(reason or "") > _MAX_TERMINATE_REASON_LENGTH:
        return JSONResponse(
            {"error": {"code": "INVALID_REASON", "message": "reason exceeds 500 chars"}},
            status_code=400,
        )
    room = get_room(client_id)
    run = _lifecycle(room).get_run(task_id)
    if run is None:
        return JSONResponse(
            {"error": {"code": "TASK_NOT_FOUND", "message": "Task not found"}},
            status_code=404,
        )
    # GÖREV SAHİPLİĞİ (savunma derinliği): yaşam döngüsü kaydı ODA başına
    # olduğundan başka operatörün görevi zaten 404 döner; bu mühür, görev
    # kaydı ileride süreç geneline taşınırsa deliğin kendiliğinden açılmasını
    # engeller. 404'ten SONRA gelir: var olmayan görev için sahiplik sorgusu
    # yapılmaz (yoksa "görev var mı" sorusuna ikinci bir yanıt kanalı olurdu).
    if _task_access(task_id, room.get("_owner") or _get_principal()) == "forbidden":
        raise TaskForbiddenError(task_id)
    decision = _lifecycle(room).terminate(task_id, action)
    if not decision.accepted:
        return JSONResponse(
            {"error": {"code": "TASK_ALREADY_TERMINAL", "message": "Task already reached a terminal state"}},
            status_code=409,
        )

    mission = room.get("mission_tasks", {}).get(task_id)
    if mission is not None and not mission.done():
        mission.cancel()
    if decision.outcome != "IDEMPOTENT":
        if action == "cancel":
            broadcast_event(client_id, TaskCancelledEvent(
                task_id=task_id,
                agent_name="PinealExecutor",
                reason=reason or "Cancelled by user",
            ))
            broadcast_result_error(client_id, "cancelled", "GÖREV İPTAL EDİLDİ", task_id)
        else:
            broadcast_event(client_id, ErrorHaltEvent(
                task_id=task_id,
                agent_name="PinealExecutor",
                error_code="USER_HALT",
                error_message=reason or "Halted by user",
                severity=Severity.Warning,
            ))
            broadcast_result_error(
                client_id,
                "halted_user",
                "GÖREV KULLANICI TARAFINDAN DURDURULDU",
                task_id,
            )
    return {
        "status": "cancelled" if action == "cancel" else "halted_user",
        "task_id": task_id,
        "outcome": decision.outcome,
    }


def _flag_env(name: str) -> bool:
    """Env kapısı okuma — TEK KAYNAK: ``agent_core.capabilities.state.flag_enabled``.

    [K1 · 2026-11-21] Eskiden bağımsız ham okuma yapıyordu (``1/true/yes/on``);
    çekirdek ise ``flag_enabled`` (``1/true/yes/on/enabled``) ve 2-profil kurallarını
    biliyordu — aynı bayrak iki farklı gerçek üretebiliyordu. Artık tek kaynak.
    """
    from agent_core.capabilities.state import flag_enabled

    try:
        return bool(flag_enabled(name))
    except Exception as exc:  # fail-closed + görünür (sessiz çökme yok)
        logger.warning("_flag_env: %s okunamadı (%s) — dar taraf: kapalı", name, type(exc).__name__)
        return False


@app.post("/api/tasks/{task_id}/cancel")
async def api_cancel_task(task_id: str = Path(min_length=1, max_length=_MAX_TASK_ID_LENGTH), client_id: str = "", reason: str = ""):
    return _terminate_mission(client_id, task_id, "cancel", reason)


@app.post("/api/tasks/{task_id}/halt")
async def api_halt_task(task_id: str = Path(min_length=1, max_length=_MAX_TASK_ID_LENGTH), client_id: str = "", reason: str = ""):
    return _terminate_mission(client_id, task_id, "halt", reason)


app.get("/api/tasks/{task_id}")(
    get_task_detail(get_room=get_room)
)

app.delete("/api/tasks/{task_id}")(
    delete_task(get_room=get_room, broadcast_log=broadcast_log)
)

# [2026-11-21] Statik arayüz YALNIZ frontend/dist'ten sunulur. Eskiden dist
# yoksa montaj kaynağı "frontend/" idi — yani gerçek derleme yoksa ham kaynak
# ağacı (src/, package.json, .env.example, configler) HTTP'ye açılıyordu;
# ayrıca o sayfa çalışmazdı zaten (tarayıcı ham .ts'i koşturamaz). Dist yoksa
# arayüz monte EDİLMEZ ve nedeni loglanır (arayüz içindir: cd frontend &&
# npm run build); API uçları etkilenmez.

# ── Extracted route modules (GENESIS G4) ────────────────────────────────────
from backend.routes.mission_runner import register_mission_runner_routes, InvestigationContext, InitiatePayload, _effective_scraper_type, _ig_target_profile_update, _x_sensor_ready, _new_task_id, run_mission, _finalize_timed_out_mission, broadcast_result_error, _send_result_error, broadcast_result, _record_change_snapshot, _crystallize_task, _send_result, api_initiate, scrape_x, scrape_instagram  # noqa: E402,F401
from backend.routes.openai_compat import register_openai_compat_routes, OpenAIChatCompletionPayload, _openai_gateway  # noqa: E402,F401
from backend.routes.vault_and_agents import register_vault_and_agents_routes, VaultPayload, _is_loopback_local_url, _read_learnings_safe, _quarantine_learnings, _write_learnings_atomic, _agent_statuses_snapshot, api_agents_status, api_vault, VaultStatusPayload, _VAULT_KEY_FIELDS, _VAULT_PLACEHOLDER_MARKERS, _vault_bears_key_material, _check_vault_interlock, OverridePayload  # noqa: E402,F401
from backend.routes.minor_gate import register_minor_gate_routes, MinorCasePayload, ClientRefPayload, _require_room_seal, _minor_case_for, _minor_ledger_record, _minor_blocked_response, _evaluate_declared_case, _require_minor_clearance, _dialogue_scope_prefix  # noqa: E402,F401
from backend.routes.experimental_routes import register_experimental_routes, SocidExtractPayload, MaigretScanPayload, ENGINE_UNAVAILABLE_REASONS, _module_unavailable_response, _engine_unavailable_response, HoleheScanPayload, CrawlFetchPayload, _implicit_operator_room, ChatPayload, AspasiaChatPayload, _aspasia_command_dispatch, AspasiaCommandPayload, IntervenePayload, InterventionRecord, executor_intervene, InterpreterPayload, shadow_generate  # noqa: E402,F401
from backend.routes.browser_routes import register_browser_routes, BrowserClientPayload, BrowserOpenPayload, BrowserClickPayload, BrowserTypePayload, BrowserPressPayload, _browser_error_response  # noqa: E402,F401
from backend.routes.forensics_and_memory import register_forensics_and_memory_routes, CalibrationObservationPayload, CalibrationAdjudicationPayload, JuryVotePayload, MediaAnalyzePayload, MAX_MEDIA_EVIDENCE, _MEDIA_MODES  # noqa: E402,F401
from backend.routes.deterministic import register_deterministic_routes  # noqa: E402
from backend.routes.company import register_company_routes  # noqa: E402

register_openai_compat_routes(app)
register_mission_runner_routes(app)
register_vault_and_agents_routes(app)
register_minor_gate_routes(app)
register_experimental_routes(app)
register_browser_routes(app)
register_forensics_and_memory_routes(app)
register_support_routes(app, get_room=get_room, principal_getter=_get_principal, require_vault_open=_require_vault_open, require_minor_clearance=_require_minor_clearance, broadcast_log=broadcast_log, broadcast_result=broadcast_result, broadcast_result_error=broadcast_result_error, lifecycle_registry=_lifecycle, rate_limit=rate_limit, rate_identity=_rate_identity)

register_language_routes(
    app,
    rate_limit=rate_limit,
    check_vault_interlock=_check_vault_interlock,
    broadcast_log=broadcast_log,
    flag_env=_flag_env,
    rate_identity=_rate_identity,
)

register_company_routes(
    app,
    rate_limit=rate_limit,
    check_vault_interlock=_check_vault_interlock,
    broadcast_log=broadcast_log,
    flag_env=_flag_env,
    require_vault_open=_require_vault_open,
    require_minor_clearance=lambda cid, subject="": _require_minor_clearance(cid, subject=subject),
    rate_identity=_rate_identity,
)

register_mobile_coach_routes(app, rate_limit=rate_limit, rate_identity=_rate_identity, gateway_provider=_room_gateway, require_minor_clearance=lambda client_id, subject="": _require_minor_clearance(client_id, subject=subject), require_vault_open=lambda client_id: _require_vault_open(client_id))
register_hook_studio_routes(app, rate_limit=rate_limit, rate_identity=_rate_identity, gateway_provider=_room_gateway, get_executor=get_executor, require_vault_open=lambda client_id: _require_vault_open(client_id), require_minor_clearance=lambda client_id, subject: _require_minor_clearance(client_id, subject=subject))
register_lilith_routes(app, rate_limit=rate_limit, rate_identity=_rate_identity, gateway_provider=_room_gateway, get_executor=get_executor, require_vault_open=lambda client_id: _require_vault_open(client_id), require_minor_clearance=lambda client_id, subject: _require_minor_clearance(client_id, subject=subject))
register_brain_hub_routes(app, rate_limit=rate_limit, rate_identity=_rate_identity, get_room=get_room, get_executor=get_executor, gateway_provider=_room_gateway, aspasia_provider=lambda: aspasia_chief, check_vault_interlock=_check_vault_interlock, require_vault_open=lambda client_id: _require_vault_open(client_id), require_minor_clearance=lambda client_id, subject: _require_minor_clearance(client_id, subject=subject))

app.include_router(
    build_speech_router(
        rate_limit=rate_limit,
        check_vault_interlock=lambda client_id="default": _check_vault_interlock(client_id),
        broadcast_speech=broadcast_speech,
        broadcast_log=broadcast_log,
        speech_finished=_speech_finished,
        rate_identity=_rate_identity,
        require_room_seal=lambda client_id: _require_room_seal(client_id),
    )
)

api_telemetry = build_telemetry_endpoint(
    TelemetryDeps(
        get_room=get_room,
        check_vault_interlock=_check_vault_interlock,
        scraper_capability=_scraper_capability,
        delivery_status=_delivery_status,
        lifecycle_metrics=lambda room: _lifecycle(room).metrics(),
        x_sensor_ready=_x_sensor_ready,
        is_real_key=_is_real_key,
        agent_statuses_provider=_agent_statuses_snapshot,
        runtime_status_provider=rust_core_status,
    )
)
app.get("/api/telemetry")(api_telemetry)

register_report_routes(
    app,
    get_room=get_room,
    rate_limit=rate_limit,
    check_vault_interlock=_check_vault_interlock,
    broadcast_log=broadcast_log,
    flag_env=_flag_env,
    require_vault_open=_require_vault_open,
    require_minor_clearance=lambda cid, subject="": _require_minor_clearance(cid, subject=subject),
    rate_identity=_rate_identity,
)

register_deterministic_routes(
    app,
    get_room=get_room,
    rate_limit=rate_limit,
    rate_identity=_rate_identity,
    require_minor_clearance=lambda cid, subject="": _require_minor_clearance(cid, subject=subject),
    require_subject_consent=_require_subject_consent,
    implicit_operator_room=_implicit_operator_room,
)

register_preflight_routes(
    app,
    get_room=get_room,
    check_vault_interlock=_check_vault_interlock,
    flag_env=_flag_env,
)

register_alternative_authorization_routes(
    app,
    get_room=lambda cid: get_room(cid),
    require_minor_clearance=lambda cid: _require_minor_clearance(cid),
    require_vault_open=lambda cid: _require_vault_open(cid),
    get_executor=lambda cid: get_executor(cid),
    check_vault_interlock=lambda cid: _check_vault_interlock(cid),
    principal_getter=_get_principal,
    broadcast_log=lambda *a, **k: broadcast_log(*a, **k),
    run_public_web_research=_run_public_web_research,
)

# [P0 · DOĞRULAMA 2026-11-23] Token'sız vitrin: 2 örnek rapor + yasal uyarı.
# `auth_middleware` içindeki `_is_public_get` allowlist'iyle aynı yolları
# paylaşır; oraya eklenmeden 401 almaya devam eder (fail-closed).
register_public_routes(app)

static_dir = "frontend/dist" if os.path.isdir("frontend/dist") else None
if static_dir is None:
    logger.warning(
        "frontend/dist bulunamadı — arayüz statik olarak mount edilmedi. "
        "Arayüz için: cd frontend && npm run build (ya da geliştirmede vite proxy kullanın)."
    )

if static_dir and os.path.isdir(static_dir):
    # Sona ekliyoruz ki api rotaları statik dosyalardan önce ezilmesin
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
