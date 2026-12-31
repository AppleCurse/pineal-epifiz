"""Extracted route module: mission_runner (GENESIS G4 monolith split)."""

from __future__ import annotations

import backend.api as _api  # noqa: E402

from typing import Any

from backend.api import (  # noqa: E402
    BaseModel,
    ChannelRun,
    ConfigDict,
    Field,
    InsufficientEvidenceError,
    JSONResponse,
    List,
    Optional,
    Request,
    ScraperInsufficientEvidenceError,
    _MAX_CLIENT_ID_LENGTH,
    _ROOM_ACTIVE_TASKS_CAP,
    asyncio,
    datetime,
    logger,
)

from backend.routes.minor_gate import (  # noqa: E402
    _minor_case_for,
)

from backend.routes.vault_and_agents import (  # noqa: E402
    _check_vault_interlock,
)

class InvestigationContext(BaseModel):
    """Operator-supplied context, not a verified observation about the subject."""

    rituals: str = Field(default="", max_length=32_000)
    playlist: str = Field(default="", max_length=32_000)
    envies: str = Field(default="", max_length=32_000)
    model_config = ConfigDict(extra="forbid")


class InitiatePayload(BaseModel):
    # [AUDIT 2026-09-11 P2] Public /api/initiate gövdesi sınırsız string
    # kabul ediyordu (OpenAI ucu 1 MiB + alan limitliyken burası değildi).
    # Bellek/istismar yüzeyini daraltmak için katı alan tavanları:
    client_id: str = Field(max_length=_MAX_CLIENT_ID_LENGTH)
    url: str = Field(max_length=8_192)
    # [main 481edb8'den taşındı] Alanlar opsiyonel: `default=""` olmadan istemci
    # bu üç alanı göndermezse 422 alıyordu. Bellek tavanı (max_length) korunur.
    rituals: str = Field(default="", max_length=32_000)
    playlist: str = Field(default="", max_length=32_000)
    envies: str = Field(default="", max_length=32_000)
    # New clients separate the operator's own data from unverified subject notes.
    # None preserves the legacy top-level operator fields for older clients.
    operator_context: Optional[InvestigationContext] = None
    subject_context: Optional[InvestigationContext] = None
    scraper_type: str = Field(default="instagram", max_length=64)
    # ASPASIA TRUE CHIEF LAYER: kullanicinin AMACI (goal id'leri) görev
    # verisiyle birlikte tasinir — ama AJAN SECIMI degil; sozlesme tek
    # kaynagi CognitiveRouter.GOAL_FOCUS. Bos = eski davranis (compat).
    aspasia_goals: List[str] = Field(default_factory=list, max_length=64)
    outreach_intent: str = Field(default="", max_length=32_000)
    # Kişisel veri (profil URL'si) işlenir; beyan yoksa kapı 423.
    subject_consent: bool = False
    consent_purpose: str = Field(default="profile_investigation", max_length=256)
    # [037] fix: aggressiveness/evidence_th kabul ediliyordu ama HİÇBİR davranışa
    # bağlanmamıştı (ölü API sözleşmesi). Kaldırıldı; eşik ayarı gerekiyorsa
    # DecisionConfig üzerinden gerçek davranışla bağlanmalı. Eski istemcilerin
    # bu alanları göndermesi pydantic tarafından sessizce yok sayılır.

# [W4.2] Tek sahiplik: platform kararları agent_core/services/platform_registry'de.
# Rust TaskManager (scripts/run_task.py) aynı registry'yi kullanır; ikinci bir
# karar katmanı YARATILMAZ ([009] duplication dersi). Geriye uyumluluk için
# isimler burada da geçerli.
from agent_core.services.platform_registry import (
    effective_scraper_type as _effective_scraper_type,  # noqa: F401 — yeniden ihraç, silme (backend.api)
    scrape_instagram,  # noqa: F401 — yeniden ihraç, silme (backend.api)
    scrape_x,  # noqa: F401 — yeniden ihraç, silme (backend.api)
    build_user_context,
)
# Geriye uyumluluk re-export'u: Dalga 1 sözleşme testleri bu adı backend.api'den
# içe aktarıyor ([024]/[025]/[026] mapping testleri).
from agent_core.services.platform_registry import (  # noqa: F401
    ig_target_profile_update as _ig_target_profile_update,
)


def _x_sensor_ready() -> bool:
    """X sensörü gerçekten kullanılabilir mi? (tek kaynak: capability spine).

    Eskiden `/api/telemetry` alanı sabit `False` idi — sensör eklense bile
    UI "yok" demeye devam ederdi. Şimdi kasa + env kapısı + kütüphane
    durumunu registry'den okur; sebep makine-okunur olarak loglanır.
    """
    try:
        from agent_core.capabilities import bootstrap
        from agent_core.capabilities.state import policy_state

        registry = bootstrap()
        cap = registry.get("sensor.x.twscrape")
        availability = cap.availability()
        if not availability.available:
            logger.debug("x sensörü kapalı: %s", availability.reason)
            return False
        from agent_core.capabilities.policy import PolicyKernel

        state = policy_state(vault_locked=False, rate_ok=True)
        return PolicyKernel().evaluate(cap.gates, state).allowed
    except Exception as exc:  # telemetri asla API'yı düşürmez
        logger.debug("x sensör durumu okunamadı: %s", type(exc).__name__)
        return False


def _new_task_id() -> str:
    """[029] fix: saniye-çözünürlüklü op_HHMMSS çakışıyordu; aynı saniyede iki
    görev (farklı client'lar dahil) aynı memory dosyasında birleşiyordu.
    Tarihi saniye + uuid4 öneki -> CanonicalMemory task_id regex'i ile uyumlu."""
    import uuid
    return f"op_{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}"


async def run_mission(req: InitiatePayload, task_id: Optional[str] = None):
    client_id = req.client_id
    executor = _api.get_executor(client_id)
    vault = _api.get_vault(client_id)
    
    try:
        # [009] Kullanıcı göndermediyse ASLA örnek/placeholder ritüel ÜRETME.
        # Boş kullanıcı verisi -> boş listeler; MirrorOfTruth "user_data_missing"
        # fallback'iyle çalışır. Sahte ritüel ile kullanıcı frekansı kirletilmez.
        operator = req.operator_context or InvestigationContext(
            rituals=req.rituals, playlist=req.playlist, envies=req.envies
        )
        user_rituals = [r.strip() for r in operator.rituals.split(",") if r.strip()]
        user_playlist = [operator.playlist.strip()] if operator.playlist.strip() else []
        user_envies = [e.strip() for e in operator.envies.split(",") if e.strip()]

        # [BOSS-3] Kullanıcı bölümleri TEK kaynaktan kurulur: aynı yardımcı
        # scripts/run_task.py (Rust/Tauri yolu) tarafından da kullanılır. Satır
        # içi kopya, tüketici ajanlarla sözleşme ayrışmasına yol açmıştı
        # (resonance_synthesizer bio/posts bekliyordu → her görevde erken dönüş).
        payload = {
            **build_user_context(user_rituals, user_playlist, user_envies),
            # Preserve the original strings independently; subject notes are
            # operator assertions, never inserted into collected evidence.
            "operator_context": operator.model_dump(),
            "subject_context": req.subject_context.model_dump() if req.subject_context else None,
            "target_profile": {"bio": "", "posts": [], "post_times": [], "images": []},
            # Amaç kaybi fix: Aspasia goal'leri payload'da yasar; router yoksa
            # eski plani aynen kurar. Gecerlilik/uydurma filtresi router'da.
            "aspasia_goals": list(req.aspasia_goals or []),
            "outreach_intent": (getattr(req, "outreach_intent", "") or "").strip(),
        }
        
        # Otonom Cookie Rotasyonu — canlı LCD oturumu önceliklidir.
        cookie = ""
        live_session = (vault.get("ig_sessionid", "") or "").strip()
        if live_session:
            cookie = live_session
            _api.broadcast_log(client_id, "INFO", "DAEMON: Canlı LCD oturum çerezi kullanılıyor.")
        else:
            cookie_pool = vault.get("x_cookie", "").strip()
            if cookie_pool:
                cookie_list = [c.strip() for c in cookie_pool.split('\n') if c.strip()]
                if cookie_list:
                    import random
                    cookie = random.choice(cookie_list)
                    _api.broadcast_log(client_id, "INFO", "DAEMON: Rotasyondan rastgele cookie seçildi.")
                
        room = _api.get_room(client_id)
        operator_id = _api.room_operator_id(room, _api._get_principal)
        authorized_for_this_task = _api.consume_room_authorization(
            room,
            alternative="cross_platform",
            url=(req.url or "").strip(),
            operator_id=operator_id,
            task_id=task_id,
        )
        enable_cross = (
            _api._flag_env("ENABLE_CROSS_PLATFORM")
            or bool(vault.get("allow_cross_platform_fallback"))
            or authorized_for_this_task
        )
        effective_type = _api._effective_scraper_type(req.url, req.scraper_type)
        if req.url and effective_type == "cross" and not enable_cross:
            _api.broadcast_log(
                client_id, "WARNING",
                f"ÇAPRAZ OSINT KAPALI: {req.url} — Çapraz platform OSINT taraması sistem ayarlarında (ENABLE_CROSS_PLATFORM) devre dışı bırakılmış.",
            )
            _api.offer_alternative_authorization(
                room,
                url=req.url,
                task_id=task_id,
                reason="cross_platform_disabled",
                principal_getter=_api._get_principal,
                broadcast_log=_api.broadcast_log,
                client_id=client_id,
            )
            _api.broadcast_result_error(
                client_id, "cross_platform_disabled",
                "Çapraz platform araması şu an kapalı. Ayarlar ekranından 'Açık kaynak ve çapraz aramaya otomatik geç' seçeneğini açarak tekrar deneyebilirsiniz.",
                task_id,
            )
            return
        if req.url and effective_type == "unsupported_web":
            if not enable_cross:
                _api.broadcast_log(
                    client_id, "WARNING",
                    f"PLATFORM DESTEKLENMİYOR: {req.url} — tanınmayan URL; çapraz arama (ENABLE_CROSS_PLATFORM) kapalı olduğu için analiz başlatılmadı.",
                )
                _api.offer_alternative_authorization(
                    room,
                    url=req.url,
                    task_id=task_id,
                    reason="unsupported_platform",
                    principal_getter=_api._get_principal,
                    broadcast_log=_api.broadcast_log,
                    client_id=client_id,
                )
                _api.broadcast_result_error(
                    client_id, "unsupported_platform",
                    "Bu bağlantı doğrudan kazınamaz. Ayarlar ekranından 'Açık kaynak ve çapraz aramaya otomatik geç' seçeneğini açarak inceleme başlatabilirsiniz.",
                    task_id,
                )
                return
            effective_type = "cross"
        task_id = task_id or _new_task_id()

        # [FAZ A · Retina] X DELİĞİ KAPANDI. Eskiden X'in sensörü yoktu: istek
        # "yetki bekliyor" diye geri çevriliyor, yetki verildiğinde ise arama
        # snippet'leri profil diye giydiriliyordu (uydurma takipçi sayısı
        # dâhil). Artık X de Instagram gibi OMURGADAN kazınır:
        #   platform_registry.scrape_x → capability spine → sensor.x.twscrape
        # Sensör kanıt üretemezse sahte profil ÜRETİLMEZ; açık kaynak dosyası
        # olduğu gibi işaretlenerek devam edilir (aşağıdaki web dosyası yolu).
        x_sensor_reason = ""
        x_profile: dict = {}
        # [P0 · DENETİM 2026-10-16] Kanal durumu defteri: her sensör/araştırma
        # "koştu / ÇALIŞMADI(sebep) / hata" üretir. Boş liste dönmek YASAK.
        channel_runs: list[ChannelRun] = []
        if req.url and effective_type == "x":
            x_dispatch = await _api.run_x_dispatch(
                url=req.url,
                vault_locked=not _check_vault_interlock(client_id),
                scrape_x=_api.scrape_x,
                log=lambda lvl, msg: _api.broadcast_log(client_id, lvl, msg),
            )
            x_sensor_reason = x_dispatch.reason
            x_profile = x_dispatch.profile
            channel_runs.extend(x_dispatch.channel_rows)

        if req.url and effective_type == "instagram":
            _api.broadcast_log(client_id, "INFO", f"UPLINK: Hedefe sızılıyor -> {req.url} [INSTAGRAM]")
            scrape_max = _api._bounded_env_int("PINEAL_SCRAPE_MAX_ATTEMPTS", 3, 1, 5)
            # [ALTYAPI ÖLÇÜMÜ] Deneme döngüsü modülde (scrape_dispatch.py): tarayıcı
            # ikilisi yoksa TEK denemede durur ve kurulum komutunu söyler.
            attempt_result = await _api.run_scrape_attempts(
                url=req.url, cookie=cookie, max_attempts=scrape_max,
                scrape=_api.scrape_instagram,
                log=lambda lvl, msg: _api.broadcast_log(client_id, lvl, msg),
            )
            if attempt_result.insufficient_evidence is not None:
                exc = attempt_result.insufficient_evidence
                if not enable_cross:
                    raise exc
                # [GİZLİ HESAP KANIT KURTARMA] kurtarılan bio/isim/bağlı hesaplar:
                priv_profile = getattr(exc, "profile_update", None) or {}
                if priv_profile:
                    payload["target_profile"].update(priv_profile)
                    _api.broadcast_log(
                        client_id, "INFO",
                        f"GİZLİ PROFİL KANITI KURTARILDI: bio='{priv_profile.get('bio', '')[:60]}', "
                        f"takipçi={priv_profile.get('followers')}, takip={priv_profile.get('following')}"
                    )
                x_sensor_reason = str(exc)[:200]
                _api.broadcast_log(client_id, "WARNING", f"IG DOĞRUDAN KAZIMA KANIT ÜRETEMEDİ ({x_sensor_reason}); açık kaynak OSINT ile devam ediliyor.")
                effective_type = "cross"
            elif attempt_result.last_error is None:
                payload["target_profile"].update(attempt_result.profile)
                channel_runs.extend(
                    _api.instagram_channel_rows(
                        post_count=len(payload["target_profile"].get("posts") or [])
                    )
                )
                _api.broadcast_log(client_id, "INFO", "TELEMETRİ: Veri ele geçirildi.")
            elif enable_cross:
                last_err = attempt_result.last_error
                x_sensor_reason = f"{type(last_err).__name__}: {str(last_err)[:120]}"
                _api.broadcast_log(client_id, "WARNING", f"IG ALTYAPI HATASI ({x_sensor_reason}); açık kaynak OSINT ile devam ediliyor.")
                effective_type = "cross"
            else:
                last_err = attempt_result.last_error
                logger.error("HEDEF VERİSİ ALINAMADI: %s", str(last_err)[:200])
                if attempt_result.infrastructure_failure:
                    _api.broadcast_log(client_id, "ERROR", _api.remediation_hint())
                _api.broadcast_result_error(
                    client_id, "failed", attempt_result.reject_message(), task_id,
                )
                return

        if req.url and (effective_type == "cross" or (effective_type == "x" and not x_profile)):
            osint = await _api.run_osint_dossier(
                url=req.url, effective_type=effective_type,
                x_sensor_reason=x_sensor_reason,
                target_profile=payload["target_profile"],
                executor=executor, scrape_instagram=_api.scrape_instagram, cookie=cookie,
                log=lambda lvl, msg: _api.broadcast_log(client_id, lvl, msg),
            )
            channel_runs.extend(osint.channel_rows)
        if x_profile:
            payload["target_profile"].update(x_profile)
        if req.url and effective_type in ("instagram", "x"):
            from agent_core.services.identity_context import enrich_public_identity_context
            id_ctx = await enrich_public_identity_context(payload["target_profile"], getattr(executor, "search_engine", None))
            if id_ctx:
                payload["identity_context"] = id_ctx
        # [FAZ A · Retina] Kasa gerçeği görev payload'ına yazılır: ajanlar
        # capability omurgasını çağırırken durumu TAHMİN ETMEZ, operatörün
        # mandalının tek sahibi olan interlock'tan okur (kasa kapalıysa hiçbir
        # dış yetenek koşamaz). İkinci bir "env'den kasa okuma" katmanı yok.
        # [ÇOCUK KİLİDİ] Beyan görev payload'ına da taşınır: omurga (koşucu)
        # kilidi İKİNCİ kez uygular. Kapı zaten zorunlu tuttu; bu satır kuşak
        # kuşak savunmadır — beyan kaybolsa bile kilit gevşemez, çünkü
        # `coerce_minor_case` yarım/bozuk beyanı REDDEDER (fail-closed).
        # [2026-10-23 · ONAY KABLOSU] Operatör çapraz arama için açık onay
        # verdiyse (POST /api/scraper/authorize-alternative) bu görevde
        # `sensor.identity.handle_probe` kapısı açılır. Onay yoksa hiçbir şey
        # değişmez; env varsayılanı (KAPALI) korunur.
        payload["policy"] = {
            "vault_locked": not _check_vault_interlock(client_id),
            "minor_case": _minor_case_for(client_id),
            "cross_platform_authorized": bool(
                authorized_for_this_task
                or vault.get("allow_cross_platform_fallback")
            ),
            # [P1 · 2026-10-16] Hız kapısı bilinmiyorsa RET eder (fail-closed).
            # Bu görev yolunda hız durumu ölçülmüyor; repo konvansiyonu (aynı
            # dosyanın X kazıma yolu) `rate_ok=True` verir. Kasa kapısı ve
            # ENABLE_* bayrakları ETKİLENMEZ.
            "rate_ok": True,
        }
        # [P0 · DENETİM 2026-10-16] Kanal durumu defteri görev payload'ına taşınır;
        # görev yürütücüsü bunu görev durumuna (WS telemetrisi) kopyalar.
        payload["channel_status"] = _api.serialize_channel_status(channel_runs)
        # Arama motoru da aynı gerçeği görür. [KASA MANDALI] Eskiden burada
        # "ücretsiz DuckDuckGo yolu bugünkü davranışını korur" yazıyordu — yani
        # kasa kilitli olsa bile DuckDuckGo'ya istek ÇIKIYORDU. Bu delik
        # kapatıldı: motor artık `search()` içinde, HTTP istemcisi
        # OLUŞTURULMADAN önce mandala bakar ve kasa kilitliyse Tavily/SerpAPI/
        # Exa/DuckDuckGo/SearXNG ayrımı yapmadan hepsini reddeder
        # (status=VAULT_LOCKED, available=False). Canlı mandal oda kurulurken
        # bağlandığı için bu anlık görüntü yalnız `rate_ok` gibi ek alanları taşır.
        try:
            executor.search_engine.set_policy(payload["policy"])
        except Exception:
            # Sessiz yutma YOK: politika aktarılamadıysa arama motoru dar
            # tarafa (kilitli) düşer ve bunu operatörün görmesi gerekir.
            logger.error(
                "ARAMA MOTORU POLİTİKASI AKTARILAMADI — dar taraf: kasa KİLİTLİ "
                "(dış arama reddedilecek)", exc_info=True,
            )
        (_api.app.state.ckpt_input(task_id, payload, (_api.app.state.rooms.get(client_id) or {}).get("_owner")) if hasattr(_api.app.state, "ckpt_input") else None)
        max_attempts = _api._bounded_env_int("PINEAL_TASK_MAX_ATTEMPTS", 3, 1, 3)
        task_timeout = _api._bounded_env_int("PINEAL_TASK_TIMEOUT_SECONDS", 300, 1, 1800)
        for attempt in range(1, max_attempts + 1):
            try:
                _api.broadcast_log(
                    client_id,
                    "INFO",
                    f"OPERASYON BAŞLATILIYOR (Deneme {attempt}/{max_attempts})...",
                )
                res = await asyncio.wait_for(
                    executor.execute_task(payload, task_id),
                    timeout=task_timeout,
                )
                setattr(res, "target_profile", payload.get("target_profile"))
                _api.broadcast_result(client_id, res)
                return
            except (InsufficientEvidenceError, ScraperInsufficientEvidenceError):
                raise
            except (asyncio.TimeoutError, TimeoutError):
                # [BOSS-8] Zaman aşımı ARTIK yeniden başlatılmaz. Eski davranış:
                # görev 300s'de iptal edilir, aynı ajanlar sıfırdan koşar ve
                # LLM faturası 3'e katlanırdı — sonuç yine aynı darboğaz.
                # Bunun yerine son kısmi durum 'timed_out' olarak yayınlanır.
                _finalize_timed_out_mission(client_id, task_id, task_timeout)
                return
            except Exception as e:
                _api.broadcast_log(client_id, "ERROR", f"HATA: {type(e).__name__}: {str(e)[:100]}")
                if attempt == max_attempts:
                    _api.broadcast_log(client_id, "ERROR", "SİSTEM PANİĞİ: MAKSİMUM DENEME AŞILDI.")
                    # [028] fix: terminal durum MUTLAKA WS'ye düşer; exception'ı
                    # yutmak UI'ı sonsuz 'işleniyor' durumunda asılı bırakır.
                    _api.broadcast_result_error(
                        client_id, "failed",
                        f"SİSTEM PANİĞİ: MAKSİMUM DENEME AŞILDI ({max_attempts}/{max_attempts}).",
                        task_id,
                    )
                    return
    except (InsufficientEvidenceError, ScraperInsufficientEvidenceError):
        _api.broadcast_result_error(
            client_id, "halted_evidence", "DURDURULDU: YETERSİZ KANIT", task_id
        )
    except Exception as e:
        _api.broadcast_result_error(
            client_id, "failed", f"SİSTEM PANİĞİ: {str(e)}", task_id
        )

def _finalize_timed_out_mission(client_id: str, task_id: str, budget_seconds: int) -> None:
    """[BOSS-8] Görev bütçesi dolduğunda kısmi kanıtı terminal durumla yayınlar.

    Eski davranışta timeout sessizce "failed" olur ve o ana kadar üretilen tüm
    kanıt (ajan koşuları, kanıt zinciri, 7-sütun raporları) çöpe giderdi.
    Oda kaydındaki son snapshot terminal işaretlenip `timed_out` durumuyla
    yayınlanır; baştan koşma yoktur.
    """
    from agent_core.domain.pipeline_status import PipelineStatus

    room = _api.app.state.rooms.get(client_id)
    partial = None
    if room is not None:
        partial = (room.get("active_tasks") or {}).get(task_id)
    if partial is not None:
        try:
            partial.status = PipelineStatus.TIMED_OUT
            partial.halted_reason = (
                f"Görev bütçesi doldu ({budget_seconds}s). Kısmi kanıt korundu; "
                "aynı darboğaz tekrar tıkanmasın diye görev baştan koşulmadı."
            )
        except Exception:  # pragma: no cover - savunma: şema dışı snapshot
            partial = None
    _api.broadcast_log(
        client_id,
        "ERROR",
        f"ZAMAN AŞIMI: görev {budget_seconds}s bütçesini aştı. Görev baştan "
        "başlatılmadı (tekrarlanan tıkanma + 3x maliyet önlenir).",
    )
    if partial is not None:
        _api.broadcast_result(client_id, partial)
    _api.broadcast_result_error(
        client_id, PipelineStatus.TIMED_OUT.value,
        f"ZAMAN AŞIMI: {budget_seconds}s bütçesi doldu; kısmi kanıt yayınlandı.", task_id,
    )


def broadcast_result_error(client_id, status, msg, task_id: Optional[str] = None):
    _api.broadcast_log(client_id, "ERROR", msg)
    # [SESSİZ RET 2026-11-11] Ret KALICI kayda da geçer; aksi hâlde görev
    # geçmişte hiç görünmüyordu. Yardımcı ayrı modülde
    # (`backend/services/task_rejection.py`) — api.py tavanı büyümesin.
    room = _api.app.state.rooms.get(client_id)
    if room is not None and task_id:
        _api.record_terminal_reject(
            (room.get("executor").memory if room.get("executor") else None),
            task_id, status, msg,
        )
    # [BOSS-2] Terminal hata bildirimi oda kaydını da kapatır; aksi hâlde
    # snapshot "processing" kalıp odayı kalıcı 503'e kilitliyordu.
    room = _api.app.state.rooms.get(client_id)
    if room is not None:
        _api._close_active_task(room, task_id, status)
        if task_id:
            room["latest_result"] = {"task_id": task_id, "status": status, "halted_reason": msg, **_api.task_state_fields(status)}
    payload = {"type": "result", "status": status, **_api.task_state_fields(status)}
    if task_id:
        payload["task_id"] = task_id
    _api._enqueue(client_id, ("result_error", payload))

async def _send_result_error(room: dict, data: dict):
    await _api._send_ws(room, _api._ws_json(data))

def broadcast_result(client_id, res):
    room = _api.app.state.rooms.get(client_id)
    if room is None:
        return
    _api._prune_room_stale_state(room)  # [AUDIT R1]
    decision = _api._lifecycle(room).transition(res.task_id, res.status)
    if not decision.accepted:
        return
    # [BOSS-2] Snapshot nesnesi terminal duruma geçmemişse (ör. iptal/istisna
    # sonrası geç gelen sonuç) oda kaydı burada kapatılır.
    _api._close_active_task(room, getattr(res, "task_id", None), getattr(res, "status", None)); (_api.app.state.ckpt_persist(client_id, res) if hasattr(_api.app.state, "ckpt_persist") else None)

    def find(chain, name):
        for e in chain:
            if e["agent"] == name:
                return e["result"]
        return None

    def _dump_field(val):
        if val is None:
            return None
        if hasattr(val, "model_dump"):
            return val.model_dump(mode="json")
        return val

    payload = {
        "type": "result",
        **_api.task_state_fields(res),
        "task_id": res.task_id,
        "status": res.status,
        "evidence_chain": _api.redact_structure(getattr(res, "evidence_chain", []) or []),
        "mirror": find(res.evidence_chain, "mirror_truth"),
        "reading": find(res.evidence_chain, "human_behavior"),
        "reso": find(res.evidence_chain, "resonance_calc"),
        "hook": find(res.evidence_chain, "pattern_interrupt"),
        # W4: zincir durumu final result'ta da korunur; UI snapshot bilgisini
        # kaybetmesin diye planned/completed/runs buraya da girer.
        "planned_agents": getattr(res, "planned_agents", []) or [],
        "completed_agents": getattr(res, "completed_agents", []) or [],
        "runs": {
            name: _api._serialize_run_entry(run, with_timestamps=False)
            for name, run in (getattr(res, "agent_runs", None) or {}).items()
        },
        "follower_audit": _dump_field(getattr(res, "follower_audit", None)),
        "timing_forensics": _dump_field(getattr(res, "timing_forensics", None)),
        "depth_report": _dump_field(getattr(res, "depth_report", None)),
        "visual_evidence": _dump_field(getattr(res, "visual_evidence", None)),
        "shadow_profile": _dump_field(getattr(res, "shadow_profile", None)),
        "osint_footprint": _dump_field(getattr(res, "osint_footprint", None)),
        "target_profile": getattr(res, "target_profile", None),
        # [P0 · DENETİM 2026-10-16] Kanal durumu: "koştu / ÇALIŞMADI(sebep)".
        "channel_status": getattr(res, "channel_status", None) or [],
        **_api._pillar_payload_fields(res),
        "telemetry": getattr(res, "telemetry", None)
    }
    # [FAZ B · B7] DEĞİŞİM İZLEME: her biten görev, aynı hedefin GEÇMİŞİNE bir
    # parmak izi bırakır. Sonraki görev "ne değişti?" sorusunu cevaplayabilir.
    # Yazma asla yayını bozmaz (try/except) ve önceki kayıt yoksa fark
    # UYDURULMAZ (rapor `available:false` + sebep `no_baseline` kalır).
    try:
        payload["changes"] = _record_change_snapshot(room, res)
    except Exception as exc:  # değişim izleme asıl sonucu asla bozmasın
        logger.debug("change tracking skipped: %s", type(exc).__name__)
    # [FAZ B · B2/B3] HAFIZA KRİSTALİ: görev bitince kanıt, hedefin KALICI
    # hafızasına işlenir. Sonraki görev aynı hedefe bakarken "geçmişte ne
    # bulmuştuk?" sorusunu cevaplayabilir (recall).
    try:
        payload["memory"] = _crystallize_task(room, res)
    except Exception as exc:  # kristal asıl sonucu asla bozmasın
        logger.debug("memory crystal skipped: %s", type(exc).__name__)


    room["latest_result"] = payload
    _api._enqueue(client_id, ("result", payload))


def _record_change_snapshot(room: dict, res: Any) -> dict:
    """Görevin kanıtını hedef geçmişine yazar + öncekiyle farkını döner."""
    precomputed = getattr(res, "changes", None)
    if isinstance(precomputed, dict) and "available" in precomputed:
        return precomputed

    from agent_core.services.change_tracker import (
        build_snapshot,
        diff_snapshots,
        latest_before,
        record_snapshot,
    )

    executor = room.get("executor")
    storage = getattr(getattr(executor, "memory", None), "storage_path", "./memory/")
    chain = list(getattr(res, "evidence_chain", []) or [])
    profile = getattr(res, "target_profile", None) or {}

    snapshot = build_snapshot(chain, profile, task_id=str(getattr(res, "task_id", "") or ""))
    if not snapshot.target:
        return {"available": False, "reason": "no_target", "machine_note": "DEĞİŞİM: hedef anahtarı yok."}

    previous = latest_before(storage, snapshot.target, snapshot.task_id)
    report = diff_snapshots(previous, snapshot)
    record_snapshot(storage, snapshot)
    return report.model_dump()

def _crystallize_task(room: dict, res: Any) -> dict:
    """Görevin kanıtını hedefin kristaline işler + özetini döner."""
    from agent_core.services import memory_crystal
    from agent_core.services.change_tracker import target_key

    executor = room.get("executor")
    storage = getattr(getattr(executor, "memory", None), "storage_path", "./memory/")
    task_id = str(getattr(res, "task_id", "") or "")
    profile = getattr(res, "target_profile", None) or {}

    memory_payload: Any = {}
    try:
        memory_payload = executor.memory.get_task_memory(task_id) or {}
    except Exception:  # bellek okunamazsa kanıt zinciriyle devam edilir
        memory_payload = {}

    evidence = memory_payload.get("evidence")
    if not evidence:
        evidence = list(getattr(res, "evidence_chain", []) or [])
    if not isinstance(profile, dict):
        profile = {}

    target = target_key(profile, evidence if isinstance(evidence, list) else [])
    if not target:
        return {
            "available": False,
            "reason": "no_target",
            "machine_note": "KRİSTAL: hedef anahtarı yok — hatıra işlenmedi.",
        }

    query = " ".join(
        str(profile.get(field) or "")
        for field in ("username", "name", "bio")
    ).strip()
    crystal = memory_crystal.crystallize(target, task_id, evidence, base=storage)
    payload = memory_crystal.summarize(target, base=storage)
    # Bu görev kendi hatıralarını geri çağırmaz (yalnız GEÇMİŞ bağlam).
    payload["recall_preview"] = [
        hit.model_dump()
        for hit in memory_crystal.recall(
            target, query or target, base=storage, exclude_task_id=task_id
        ).hits
    ]
    payload["crystallized_task"] = task_id
    payload["machine_note"] = crystal.machine_note or payload.get("machine_note", "")
    return payload


async def _send_result(room: dict, data: dict):
    result_telemetry = dict(data.get("telemetry") or {})
    result_telemetry["delivery"] = _api._delivery_status(room)
    result_telemetry["lifecycle"] = _api._lifecycle(room).metrics()
    data = {**data, "telemetry": result_telemetry}
    await _api._send_ws(room, _api._ws_json(data))

async def api_initiate(req: InitiatePayload, request: Request):
    if not _api.rate_limit(f"initiate:{_api._rate_identity(request)}", "initiate"):
        return JSONResponse(
            {"error": {"code": "RATE_LIMITED", "message": "Çok fazla görev başlatma isteği; bir dakika içinde tekrar deneyin."}},
            status_code=429,
        )
    # [ÇOCUK KİLİDİ — API GİRİŞİ] Kasa kapısından ÖNCE ve url koşulundan

    if (blocked := _api._require_minor_clearance(req.client_id, subject=req.url)) is not None:
        return blocked
    if (denied := _api._require_subject_consent(req.subject_consent, "hedef profili / URL kişisel veridir")) is not None:
        return denied
    # VAULT INTERLOCK: anahtar çevrilmeden dünyaya OSINT/Scraper isteği yok.
    # [KASA MANDALI] Artık elle yazılmış ikinci bir kopya değil, tüm
    # dış-çıkış uçlarının paylaştığı TEK kapı (`_require_vault_open`).
    if req.url and req.url.strip():
        if (locked := _api._require_vault_open(req.client_id)) is not None:
            return locked
    room = _api.get_room(req.client_id)
    if _api._active_tasks_full(room):
        return JSONResponse(
            {
                "error": {
                    "code": "ACTIVE_TASKS_FULL",
                    "message": (
                        f"Oda aktif görev tavanını doldurdu (>{_ROOM_ACTIVE_TASKS_CAP}); "
                        "aktif görevler tamamlanana kadar yeni görev başlatılamaz."
                    ),
                }
            },
            status_code=503,
        )
    task_id = _new_task_id()
    # GÖREV SAHİPLİĞİ KAYDI: kanıt dosyası üretilmeden ÖNCE yazılır; aksi halde
    # kayıt ile dosya arasındaki pencerede görev sahipsiz görünür ve başka bir
    # operatör sahiplenebilirdi. `_owner` oda mühründen gelir (`get_room`).
    try:
        from agent_core.services.consent_ledger import record_consent_entry

        record_consent_entry(
            task_id=task_id,
            subject=req.url,
            client_id=req.client_id,
            operator_id=str(room.get("_owner") or _api._get_principal() or "anonymous"),
            consent_declared=True,
            purpose=req.consent_purpose or req.outreach_intent or "profile_investigation",
            retention_days=room.get("vault", {}).get("retention_days"),
            channel="api_initiate",
            storage_root=getattr(_api.get_executor(req.client_id).memory, "storage_path", None),
        )
    except Exception:
        logger.warning("Rıza defteri kaydı yazılamadı", exc_info=True)
        return JSONResponse(
            {"error": {"code": "CONSENT_LEDGER_UNAVAILABLE", "message": "Rıza kaydı yazılamadı; görev başlatılmadı."}},
            status_code=503,
        )
    if not _api._record_task_owner(task_id, room.get("_owner") or _api._get_principal()):
        return JSONResponse(
            {"error": {"code": "TASK_OWNERSHIP_UNAVAILABLE", "message": "Görev sahipliği kaydedilemedi; görev başlatılmadı."}},
            status_code=503,
        )
    _api._lifecycle(room).transition(task_id, "processing")
    # Agent Rack: görev başladı — tüm slotlar BEKLEMEDE (Wait).
    # [RÖNTGEN 2026-09-23] Eskiden burada "tahmini plan" bahanesiyle
    # set_all_ready() çağrılıyordu: daha tek bir ajan çalışmadan rack 12/12
    # READY gösteriyordu. Ready/Active geçişlerinin TEK kaynağı executor'ın
    # gerçek ajan geçişleridir (PinealExecutor._rack_update).
    if _api.HAS_AGENT_RACK and _api.get_tracker:
        try:
            tracker = _api.get_tracker()
            await tracker.set_all_wait()
        except Exception as exc:
            logger.warning(
                "[api_initiate] beklenmeyen hata (Exception) yutulmadı — iz bırakıldı: %s", exc, exc_info=True
            )
    mission = asyncio.create_task(_api.run_mission(req, task_id))
    room["mission_tasks"][task_id] = mission

    def _on_mission_done(_task, _room=room):
        _room["mission_tasks"].pop(task_id, None)
        _room.setdefault("_finished_missions", set()).add(task_id)
        _api._finalize_finished_missions(_room)

    mission.add_done_callback(_on_mission_done)
    return {"status": "started", "task_id": task_id}


def register_mission_runner_routes(app: Any) -> None:
    app.post('/api/initiate')(api_initiate)
