"""Extracted route module: experimental_routes (GENESIS G4 monolith split)."""

from __future__ import annotations

import backend.api as _api  # noqa: E402

from typing import Any

from backend.routes.mission_runner import _new_task_id  # noqa: E402
from backend.api import (  # noqa: E402
    BaseModel,
    DialogueInputError,
    DialogueSessionCapacityError,
    Dict,
    Field,
    JSONResponse,
    MAX_DIALOGUE_MESSAGE_CHARS,
    Optional,
    Request,
    _MAX_CLIENT_ID_LENGTH,
    _MAX_TASK_ID_LENGTH,
    asyncio,
    datetime,
    logger,
)

from backend.routes.minor_gate import (  # noqa: E402
    _dialogue_scope_prefix,
    _require_minor_clearance,
)

from backend.routes.mission_runner import (  # noqa: E402
    InitiatePayload,
)

class SocidExtractPayload(BaseModel):
    url: str
    # [KASA MANDALI] Kasa ODA bazlıdır; uç artık hangi odanın mandalına
    # bakacağını bilir. Gönderilmezse varsayılan oda (dar taraf: kilitli).
    client_id: str = Field(default="default", max_length=_MAX_CLIENT_ID_LENGTH)


class MaigretScanPayload(BaseModel):
    username: str
    subject_consent: bool = Field(default=False, strict=True)
    limit: Optional[int] = None
    timeout: Optional[int] = None
    # [KASA MANDALI] Kasa ODA bazlıdır; uç artık hangi odanın mandalına
    # bakacağını bilir. Gönderilmezse varsayılan oda (dar taraf: kilitli).
    client_id: str = Field(default="default", max_length=_MAX_CLIENT_ID_LENGTH)


# ─── [E5 · Md.1] MOTOR YOKSA "ÇALIŞIYOR" GÖRÜNTÜSÜ DE YOK ────────────────────
# ÖLÇÜM (2026-10-07, kasa açık + motorlar kapalı): maigret/holehe/crawl uçları
# **200** dönüyordu (`available:false`, `reason:"disabled"`). Gövde dürüsttü ama
# HTTP seviyesi "istek işlendi" diyordu; arayüz/istemci akışı boş bir süreci
# başarılmış bir iş gibi okuyabiliyordu. Bu, motorun kendisi YOKKEN doğan bir
# görüntüdür ve Md.1 (uydurma yasağı) kapsamındadır.
#
# SINIR BİLİNÇLİ: 400 yalnız MOTOR/KAPI yokluğunda verilir. Motor ÇALIŞIP da
# dürüstçe "sonuç yok/hata" döndüğünde sözleşme AYNEN korunur (200 +
# `available:false` + makine-okunur sebep): `timeout`, `scan_error`,
# `network_error`, `no_record`, `provider_errors` bir başarısızlık değil,
# dürüst bir sonuçtur. Bu ayrım olmadan "her şeyi 400 yapan kapı" yazmış olurduk.
ENGINE_UNAVAILABLE_REASONS: frozenset = frozenset({
    "disabled",          # ENABLE_* kapısı kapalı (operatör açmadı)
    "library_missing",   # motor kütüphanesi kurulu değil
    "dependency_broken", # bağımlılık yüklendi ama kırık/eksik
    "db_unavailable",    # motorun veritabanı (ör. maigret DB) yüklenemedi
})


def _module_unavailable_response(
    client_id: Optional[str], module: str, *, detail: str = ""
) -> JSONResponse:
    """Modül/ajan bu süreçte YÜKLÜ DEĞİL → 503 ``MODULE_UNAVAILABLE``.

    E5'in kardeşi: motor kapısı kapalıyken 400 `MOTOR_UNAVAILABLE` döner;
    burada ise sunucu tarafı YETENEK yok (modül/ajan hiç yüklenmemiş). Ortak
    kural aynı — "çalışmayan şey 200 dönmez". İstek istemci hatası olmadığı
    için 400 değil **503** seçildi; ayrıntılı gerekçe:
    `tests/unit/test_experimental_engine_contract.py`.

    Gövde makine-okunur: `error.code` + `error.module` + `available:false`.
    """
    body: Dict[str, Any] = {
        "error": {
            "code": "MODULE_UNAVAILABLE",
            "message": f"{module} bu süreçte yüklü değil; istek İŞLENMEDİ.",
            "module": module,
            "detail": detail,
        },
        "module": module,
        "available": False,
    }
    if client_id:
        body["client_id"] = client_id
    return JSONResponse(body, status_code=503)


def _engine_unavailable_response(result) -> Optional[JSONResponse]:
    """Motor/kapı YOKSA 400 ``MOTOR_UNAVAILABLE``; aksi hâlde ``None``.

    Gövde, dürüst sözleşmeyi KAYBETMEZ: sonucun tüm alanları (`available:false`,
    `reason`, ...) korunur ve üzerine makine-okunur bir `error` bloğu eklenir.
    Çağrı biçimi (kasa/kilit kapılarıyla aynı):

        result = await motor(...)
        if (unavailable := _engine_unavailable_response(result)) is not None:
            return unavailable
    """
    if getattr(result, "available", True) is not False:
        return None
    reason = getattr(result, "reason", None)
    if reason not in ENGINE_UNAVAILABLE_REASONS:
        return None
    body = result.model_dump()
    body["error"] = {
        "code": "MOTOR_UNAVAILABLE",
        "message": (
            f"Deneysel motor kullanılamıyor (sebep: {reason}): istek "
            "ÇALIŞTIRILMADI. Sonuç yok — boş sonuç da yok. İlgili ENABLE_* "
            "bayrağını ve motor bağımlılıklarını kontrol edin."
        ),
        "reason": reason,
    }
    return JSONResponse(body, status_code=400)


async def maigret_scan(payload: MaigretScanPayload):
    """Kullanıcı adını maigret DB'sinde tarar (FAZ 2).

    Kapı: ENABLE_MAIGRET=true (varsayılan kapalı). Dürüst sonuç: kayıt
    çıkmazsa `available:false` + makine-okunur sebep; site/hesap uydurulmaz.
    """
    # [ÇOCUK KİLİDİ] Kasa kapısından ÖNCE (istisnasız; politika kapılarından öncedir).
    if (blocked := _require_minor_clearance(payload.client_id, subject=payload.username)) is not None:
        return blocked
    # [KASA MANDALI] Bu uç 3300+ dış siteye istek atar: kasa kilitliyse motor
    # HİÇ ÇAĞRILMAZ, kapıda 423 Locked döner (Tüzük Md.4).
    if (locked := _api._require_vault_open(payload.client_id)) is not None:
        return locked
    if (denied := _api._require_subject_consent(payload.subject_consent, "kullanıcı adı kişisel veridir")) is not None:
        return denied
    from backend.security.scanner_consent import record_scanner_consent
    if (failed := record_scanner_consent(payload.client_id, payload.username, "maigret_scan", _api.get_room, _api._get_principal, _new_task_id)) is not None:
        return failed
    from agent_core.services.maigret_scanner import scan_username
    result = await scan_username(
        payload.username, limit=payload.limit, site_timeout=payload.timeout
    )
    if (unavailable := _engine_unavailable_response(result)) is not None:
        return unavailable
    return result.model_dump()


class HoleheScanPayload(BaseModel):
    email: str
    subject_consent: bool = Field(default=False, strict=True)
    limit: Optional[int] = None
    timeout: Optional[int] = None
    # [KASA MANDALI] Kasa ODA bazlıdır; uç artık hangi odanın mandalına
    # bakacağını bilir. Gönderilmezse varsayılan oda (dar taraf: kilitli).
    client_id: str = Field(default="default", max_length=_MAX_CLIENT_ID_LENGTH)


async def holehe_scan(payload: HoleheScanPayload):
    """E-postanın sitelerdeki kaydını holehe ile tarar (FAZ 3, deneysel).

    Kapı: ENABLE_HOLEHE=true (varsayılan kapalı). Dürüst sonuç: kayıt
    çıkmazsa `available:false` + makine-okunur sebep; site uydurulmaz.
    holehe'nin istisnaları rateLimit olarak maskelemesi hata sayılır —
    kapalı ağda asla "kayıtlı değil" iddia edilmez.
    """
    # [ÇOCUK KİLİDİ] Kasa kapısından ÖNCE (istisnasız; politika kapılarından öncedir).
    if (blocked := _require_minor_clearance(payload.client_id, subject=payload.email)) is not None:
        return blocked
    # [KASA MANDALI] Dış site taraması: kasa kilitliyse kapıda 423 Locked.
    if (locked := _api._require_vault_open(payload.client_id)) is not None:
        return locked
    if (denied := _api._require_subject_consent(payload.subject_consent, "e-posta adresi kişisel veridir")) is not None:
        return denied
    from backend.security.scanner_consent import record_scanner_consent
    if (failed := record_scanner_consent(payload.client_id, payload.email, "holehe_scan", _api.get_room, _api._get_principal, _new_task_id)) is not None:
        return failed
    from agent_core.services.holehe_scanner import scan_email
    result = await scan_email(
        payload.email, limit=payload.limit, site_timeout=payload.timeout,
    )
    if (unavailable := _engine_unavailable_response(result)) is not None:
        return unavailable
    return result.model_dump()


class CrawlFetchPayload(BaseModel):
    url: str
    # [KASA MANDALI] Kasa ODA bazlıdır; uç artık hangi odanın mandalına
    # bakacağını bilir. Gönderilmezse varsayılan oda (dar taraf: kilitli).
    client_id: str = Field(default="default", max_length=_MAX_CLIENT_ID_LENGTH)


async def crawl_fetch(payload: CrawlFetchPayload):
    """Public-web sayfasını güvenli taşıma sonrası Crawl4AI markdown'a çevirir.

    Kapı: ENABLE_CRAWL4AI=true (varsayılan kapalı). HTTP isteği DNS-pinned
    `safe_get` ile yapılır; JS/browser renderer, ağ adresi sabitlenebilir olana
    dek fail-closed kapalıdır. İçerik çekilemezse `available:false` + sebep.
    """
    # [ÇOCUK KİLİDİ] Kasa kapısından ÖNCE (istisnasız; politika kapılarından öncedir).
    if (blocked := _require_minor_clearance(payload.client_id, subject=payload.url)) is not None:
        return blocked
    # [KASA MANDALI] Public-web sayfası ÇEKİLİR (dış ağ): kasa kilitliyse 423.
    if (locked := _api._require_vault_open(payload.client_id)) is not None:
        return locked
    from agent_core.services.crawl_enricher import fetch_readable
    result = await fetch_readable(payload.url)
    if (unavailable := _engine_unavailable_response(result)) is not None:
        return unavailable
    return result.model_dump()


async def stealth_resolve(provider: Optional[str] = None):
    """STEALTH_PROVIDER seçimini ve dürüst kullanılabilirliği gösterir (FAZ 5).

    Salt-okunur: tarayıcı başlatmaz, binary indirmeyi TETİKLEMEZ. invisible/
    cloak yalnız operatörün env ile gösterdiği binary varsa available döner;
    yoksa makine-okunur sebep (binary_missing / library_missing).
    """
    from agent_core.services.stealth_provider import resolve_stealth
    return resolve_stealth(override=provider).model_dump()


async def socid_extract(payload: SocidExtractPayload):
    """Profil URL'sinden yapılandırılmış kimlik kaydı çıkarır (socid-extractor).

    Dürüst sonuç sözleşmesi: kayıt çıkmazsa `available:false` + makine-okunur
    sebep döner; alan uydurulmaz. SSRF guard'lı (private/loopback engelli).
    """
    # [ÇOCUK KİLİDİ] Kasa kapısından ÖNCE (istisnasız; politika kapılarından öncedir).
    if (blocked := _require_minor_clearance(payload.client_id, subject=payload.url)) is not None:
        return blocked
    # [KASA MANDALI] Profil URL'si DIŞARIDAN çekilir: kasa kilitliyse 423.
    if (locked := _api._require_vault_open(payload.client_id)) is not None:
        return locked
    from agent_core.services.socid_enricher import extract_profile
    record = await extract_profile(payload.url)
    if (unavailable := _engine_unavailable_response(record)) is not None:
        return unavailable
    return record.model_dump()


def _implicit_operator_room(declared_room: Optional[str]) -> str:
    room = declared_room if isinstance(declared_room, str) and declared_room else "default"
    principal = _api._get_principal()
    if room == "default" and principal not in (None, "root"):
        return f"default--{principal}"
    return room


async def shadow_analyze(profile: dict):
    """Dark Triad analizi"""
    if (blocked := _require_minor_clearance(None)) is not None:
        return blocked
    declared_room = profile.get("client_id") if isinstance(profile, dict) else None
    if (locked := _api._require_vault_open(_implicit_operator_room(declared_room))) is not None:
        return locked
    if _api.shadow_executor is None:
        return _module_unavailable_response(None, "shadow_protocol")
    from agent_core.psychology.dark_triad import DarkTriadAnalyzer
    analyzer = DarkTriadAnalyzer()
    result = analyzer.analyze(profile)
    return result.model_dump()

async def shadow_generate(task: dict):
    """Shadow mesaj üretimi"""
    declared_room = task.get("client_id") if isinstance(task, dict) else None
    if (blocked := _require_minor_clearance(
        declared_room if isinstance(declared_room, str) and declared_room else None
    )) is not None:
        return blocked
    if (locked := _api._require_vault_open(_implicit_operator_room(declared_room))) is not None:
        return locked
    if _api.shadow_executor is None:
        return _module_unavailable_response(declared_room, "shadow_protocol")
    result = await _api.shadow_executor.execute(task)
    return result.model_dump()

class ChatPayload(BaseModel):
    client_id: str = Field(default="default", max_length=_MAX_CLIENT_ID_LENGTH)
    task_id: str = Field(min_length=1, max_length=_MAX_TASK_ID_LENGTH)
    target_profile: dict
    user_profile: dict
    target_message: str = Field(max_length=MAX_DIALOGUE_MESSAGE_CHARS)

async def chat_respond(payload: ChatPayload, request: Request):
    """Hedefin mesajına otonom karşı hamle üretir"""
    if (blocked := _require_minor_clearance(
        payload.client_id if payload.client_id != "default" else None
    )) is not None:
        return blocked
    if (locked := _api._require_vault_open(_implicit_operator_room(payload.client_id))) is not None:
        return locked
    if _api.dialogue_manager is None:
        return _module_unavailable_response(payload.task_id, "dialogue_manager")

    try:
        scoped_task_id = _dialogue_scope_prefix(request) + payload.task_id
        if scoped_task_id not in _api.dialogue_manager.sessions:
            _api.dialogue_manager.start_session(
                scoped_task_id, payload.target_profile, payload.user_profile
            )

        res = await _api.dialogue_manager.generate_response(
            scoped_task_id, payload.target_message
        )
        return res.model_dump()
    except DialogueInputError as e:
        return JSONResponse(
            {
                "error": {"code": "INVALID_DIALOGUE_INPUT", "message": str(e)},
                "available": False,
                "task_id": payload.task_id,
            },
            status_code=422,
        )
    except DialogueSessionCapacityError as e:
        return JSONResponse(
            {
                "error": {"code": "DIALOGUE_CAPACITY", "message": str(e)},
                "available": False,
                "task_id": payload.task_id,
            },
            status_code=503,
        )
    except Exception as e:
        # [E5] Üretim BAŞARISIZ olursa yanıt da başarısız olmalı: eskiden
        # `200 + {"error": {...}}` dönüyordu — yani başarısız bir çağrı HTTP
        # seviyesinde "tamamlandı" görünüyordu. Kod (DIALOGUE_FAILED) korunur;
        # yalnız durum düzeltilir. 502: hata YUKARI AKIŞTAN (LLM/oturum) gelir.
        logger.error("Dialogue generation failed: %s", type(e).__name__)
        return JSONResponse(
            {
                "error": {
                    "code": "DIALOGUE_FAILED",
                    "message": (
                        f"Karşı hamle üretilemedi ({type(e).__name__}); istek "
                        "TAMAMLANMADI."
                    ),
                    "detail": type(e).__name__,
                },
                "available": False,
                "reason": type(e).__name__,
                "task_id": payload.task_id,
            },
            status_code=502,
        )

class AspasiaChatPayload(BaseModel):
    client_id: str
    user_message: str
    model_override: Optional[str] = None
    image_data: Optional[str] = None


def _aspasia_command_dispatch(spec: dict) -> "str | None":
    """ASPASIA PROMOTION — komutların TEK yetkili yazma kanalı.

    /api/initiate ile BİREBİR aynı akış: görev kimliği _new_task_id, yaşam
    döngüsü TaskLifecycleRegistry, yürütme run_mission, takip mission_tasks.
    Kota/harcama/routing politikaları içinde bulunduğumuz gerçek gateway
    yığınındadır; bu fonksiyon hiçbir politika katmanını atlatmaz ve yeni bir
    planlama beyni kurmaz (ajan planı = executor'ın CognitiveRouter'ı).
    """
    client_id = spec["client_id"]
    if _require_minor_clearance(client_id, subject=str(spec.get("target_url") or "")) is not None:
        return None
    if spec.get("subject_consent") is not True:
        return None

    if _api._require_minor_clearance(client_id, subject=spec["target_url"]) is not None:
        return None
    if _api._require_vault_open(client_id) is not None:
        return None
    room = _api.get_room(client_id)
    # [AUDIT N1] /api/initiate ile aynı doyma kuralı (tek yazma kanalı).
    if _api._active_tasks_full(room):
        return None  # komut kabul edilmez; gateway "reason" ile yanıtlar
    req = InitiatePayload(
        client_id=client_id,
        url=spec["target_url"],
        # [009] doktrini: kullanicidan gelmeyen rituel/sarki/ozlem verisi
        # ASLA uydurulmaz — Aspasia komutu yalnizca kullaniciya ait alanlari tasir.
        rituals="",
        playlist="",
        envies="",
        subject_consent=True,
        consent_purpose=str(spec.get("purpose") or "aspasia_command"),
        # AMAÇ TAŞIMA (Phase 1): kullanici mesajindaki odak, görev verisiyle
        # birlikte CognitiveRouter'a kadar gider; burada planlama YAPILMAZ.
        aspasia_goals=list(spec.get("goals") or []),
    )
    task_id = _new_task_id()
    # GÖREV SAHİPLİĞİ KAYDI (bkz. /api/initiate): ASPASIA komutu da kanıt
    # üretir, dolayısıyla aynı kalıcı sahiplik kaydı gerekir.
    try:
        from agent_core.services.consent_ledger import record_consent_entry

        record_consent_entry(
            task_id=task_id,
            subject=spec["target_url"],
            client_id=client_id,
            operator_id=str(room.get("_owner") or _api._get_principal() or "anonymous"),
            consent_declared=True,
            purpose=str(spec.get("purpose") or "aspasia_command"),
            retention_days=room.get("vault", {}).get("retention_days"),
            channel="aspasia_command",
            storage_root=getattr(_api.get_executor(client_id).memory, "storage_path", None),
        )
    except Exception:
        logger.warning("Aspasia komutu rıza defteri kaydı yazılamadı", exc_info=True)
        return None
    if not _api._record_task_owner(task_id, room.get("_owner") or _api._get_principal()):
        return None
    _api._lifecycle(room).transition(task_id, "processing")
    mission = asyncio.create_task(_api.run_mission(req, task_id))
    room["mission_tasks"][task_id] = mission

    def _on_mission_done(_task, _room=room):
        # [BOSS-2] Görev bitti/iptal edildi: terminal olmayan oda kaydı kalmasın.
        _room["mission_tasks"].pop(task_id, None)
        _room.setdefault("_finished_missions", set()).add(task_id)
        _api._finalize_finished_missions(_room)

    mission.add_done_callback(_on_mission_done)
    return task_id


class AspasiaCommandPayload(BaseModel):
    client_id: str
    user_message: str
    subject_consent: bool = False
    purpose: str = Field(default="profile_investigation", max_length=256)


async def aspasia_command(payload: AspasiaCommandPayload, request: Request):
    """Aspasia: doğal dil niyeti -> yapılandırılmış komut -> gerçek orchestrator.

    Kabul edilen tek yazma eylemi run_profile_analysis'tir ve hedef doğrulama
    (gerçek scraper host sözleşmesi) + gateway politika yığınını aynen geçer.
    """
    if not _api.rate_limit(f"aspasia:{_api._rate_identity(request)}", "aspasia"):
        return JSONResponse(
            {"error": {"code": "RATE_LIMITED", "message": "Aspasia yoğun; kısa bir mola verin."}},
            status_code=429,
        )
    if (blocked := _require_minor_clearance(payload.client_id, subject=payload.user_message)) is not None:
        return blocked
    if (locked := _api._require_vault_open(payload.client_id)) is not None:
        return locked
    room = _api.get_room(payload.client_id)
    aspasia = room.get("aspasia") or _api.aspasia_chief
    if not aspasia or getattr(aspasia, "commands", None) is None:
        return JSONResponse(
            {"error": {"code": "COMMANDS_UNAVAILABLE", "message": "Aspasia komut kanalı tanımlı değil"}},
            status_code=503,
        )
    result = await aspasia.commands.submit(
        payload.user_message,
        client_id=payload.client_id,
        subject_consent=payload.subject_consent,
        purpose=payload.purpose,
    )
    if result.reason == "consent_required":
        return _api._require_subject_consent(payload.subject_consent, "hedef profili / URL kişisel veridir")
    if result.accepted and result.task_id:
        _api.broadcast_log(payload.client_id, "INFO",
                      f"ASPASIA KOMUT [{result.command_id}] {result.intent} → görev {result.task_id}")
    return result.model_dump()


async def aspasia_state(
    client_id: str = "default",
    offset: int = 0,
    limit: int = 40,
):
    """Read-only denetim görünümü: registry + görev durumu + bütçe + kota + anomaliler.

    Yeni bir telemetri sistemi DOĞMAZ; hepsi mevcut SoT okuyucularıdır
    (gateway call_log/budget, QuotaGovernor, executor.agents, lifecycle).

    [API-BÖLME 6] Gövde `backend/services/aspasia_state.py` modülüne taşındı
    (api.py tavanı; kural: satır eklemek yerine MODÜL ÇIKAR). Uç sözleşmesi
    aynen korunur; `offset`/`limit` ile çağrı izi penceresi sayfalanır
    (varsayılanlar eski davranışın aynısı).
    """
    room = _api.get_room(client_id)
    executor = room.get("executor")
    return _api.build_state_payload(
        room=room,
        executor=executor,
        chief_gateway=_api.aspasia_chief.llm,
        offset=offset,
        limit=limit,
    )


async def aspasia_chat(payload: AspasiaChatPayload, request: Request):
    """Aspasia Kokpit Şefi ile canlı Sokratik diyalog"""
    if (locked := _api._require_vault_open(payload.client_id)) is not None:
        return locked
    if not _api.rate_limit(f"aspasia:{_api._rate_identity(request)}", "aspasia"):
        return JSONResponse(
            {"error": {"code": "RATE_LIMITED", "message": "Aspasia yoğun; kısa bir mola verin."}},
            status_code=429,
        )
    room = _api.get_room(payload.client_id)
    aspasia = room.get("aspasia") or _api.aspasia_chief
    if not aspasia:
        return {"error": {"code": "ASPASIA_UNAVAILABLE", "message": "Aspasia Kokpit Şefi yüklenemedi"}}
    
    resp = await aspasia.chat(payload.user_message, room, payload.model_override, payload.image_data)
    return resp.model_dump()
class IntervenePayload(BaseModel):
    client_id: str
    action_type: str
    target_agent: Optional[str] = None
    parameters: dict = Field(default_factory=dict)
    reason: str = ""


class InterventionRecord(BaseModel):
    client_id: str
    action_type: str
    target_agent: Optional[str] = None
    parameters: dict = Field(default_factory=dict)
    reason: str = ""
    requested_at: str
    outcome: str


async def executor_intervene(req: IntervenePayload):
    """Record intervention requests without mutating shared executor safety state."""
    room = _api.get_room(req.client_id)
    record = InterventionRecord(
        client_id=req.client_id,
        action_type=req.action_type,
        target_agent=req.target_agent,
        parameters=req.parameters,
        reason=req.reason,
        requested_at=datetime.now().isoformat(),
        outcome="review_required",
    )
    room.setdefault("interventions", []).append(record.model_dump())

    # These actions previously rewrote uncertainty or deleted agents from the
    # room's shared executor. They are now auditable requests, not bypasses.
    if req.action_type in {"OVERRIDE_CONFIDENCE", "SKIP_AGENT", "HALT"}:
        _api.broadcast_log(req.client_id, "WARNING", f"MÜDAHALE KAYDEDİLDİ: {req.action_type}; otomatik uygulanmadı.")
        return {
            "status": "review_required",
            "message": "Talep kaydedildi. Kanıt/güvenlik kuralları otomatik olarak değiştirilmedi.",
            "intervention": record.model_dump(),
        }

    return {
        "status": "acknowledged",
        "message": "Müdahale talebi kaydedildi; uygulanmadan önce inceleme gerekir.",
        "intervention": record.model_dump(),
    }

class InterpreterPayload(BaseModel):
    client_id: str
    prompt: str
    auto_run: bool = False

async def interpreter_execute(req: InterpreterPayload):
    """Open Interpreter ile otonom kod icra eder"""
    # [ÇOCUK KİLİDİ] Kasa kapısından ÖNCE (istisnasız).
    if (blocked := _require_minor_clearance(req.client_id)) is not None:
        return blocked
    # [KASA MANDALI] Keyfi kod icrası dış ağa sınırsız çıkış demektir; kasa
    # kilitliyse HİÇ BAŞLAMAZ (env kapısından bile önce: kasa istisnasızdır,
    # bkz. PolicyKernel._GATE_ORDER — kasa, ENABLE_* bayraklarından öncedir).
    if (locked := _api._require_vault_open(req.client_id)) is not None:
        return locked
    from agent_core.capabilities.state import flag_enabled as _flag_enabled
    if not _flag_enabled("ENABLE_INTERPRETER"):
        raise _api.HTTPException(status_code=403, detail="Interpreter endpoint is disabled by default for security.")
        
    room = _api.get_room(req.client_id)
    executor = room.get("executor")
    # [E5] Oda kurulmamışsa `executor` None olabilir; eskiden burada
    # AttributeError → 500 sızıyordu. Artık dürüst 503.
    interpreter_agent = executor.agents.get("interpreter") if executor else None

    if not interpreter_agent:
        # [E5] Ajan aktif değilse çağrı 200 dönmez: kod icra edilmedi.
        return _module_unavailable_response(
            req.client_id, "interpreter_agent",
            detail="ENABLE_INTERPRETER açık ama ajan bu odada kayıtlı değil.",
        )
        
    _api.broadcast_log(req.client_id, "INFO", "INTERPRETER: Yanıt isteniyor; icra henüz doğrulanmadı.")
    res = await interpreter_agent.execute_task(
        prompt=req.prompt,
        api_key=executor.llm_gateway.api_key,
        auto_run=req.auto_run
    )
    
    if res.status == "error":
        _api.broadcast_log(req.client_id, "ERROR", "INTERPRETER: Yanıt alınamadı.")
    else:
        _api.broadcast_log(req.client_id, "INFO", f"INTERPRETER: Yanıt durumu {res.status}; icra doğrulanmadı.")
        
    return res.model_dump()


def register_experimental_routes(app: Any) -> None:
    app.post('/api/experimental/maigret/scan')(maigret_scan)
    app.post('/api/experimental/holehe/scan')(holehe_scan)
    app.post('/api/experimental/crawl/fetch')(crawl_fetch)
    app.get('/api/experimental/stealth')(stealth_resolve)
    app.post('/api/experimental/socid/extract')(socid_extract)
    app.post('/api/experimental/shadow/analyze')(shadow_analyze)
    app.post('/api/experimental/shadow/generate')(shadow_generate)
    app.post('/api/experimental/chat/respond')(chat_respond)
    app.post('/api/aspasia/command')(aspasia_command)
    app.get('/api/aspasia/state')(aspasia_state)
    app.post('/api/aspasia/chat')(aspasia_chat)
    app.post('/api/executor/intervene')(executor_intervene)
    app.post('/api/experimental/interpreter/execute')(interpreter_execute)
