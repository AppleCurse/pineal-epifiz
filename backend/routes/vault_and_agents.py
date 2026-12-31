"""Extracted route module: vault_and_agents (GENESIS G4 monolith split)."""

from __future__ import annotations

from typing import Any

import backend.api as _api

from backend.api import (  # noqa: E402
    BaseModel,
    Dict,
    Field,
    JSONResponse,
    Optional,
    RoomForbiddenError,
    asyncio,
    datetime,
    hashlib,
    json,
    logger,
    os,
)

class VaultPayload(BaseModel):
    client_id: str
    x_cookie: str = ""
    ig_cookie: str = ""
    ig_sessionid: str = ""
    api_key: str = ""
    tavily_key: str = ""
    serpapi_key: str = ""
    exa_key: str = ""
    local_url: str = ""
    local_model: str = ""
    # Optional so omitted != explicit false (UI toggle must be able to turn local OFF).
    use_local: Optional[bool] = None
    # FAZ 3: dogrudan-saglayici anahtarlari {provider_id: key}. Yalniz odaya
    # ozel gateway bellegine yazilir; degerler asla loglanmaz/dondurulmez.
    provider_keys: Optional[Dict[str, str]] = None
    capability_profile: Optional[str] = None
    allow_cross_platform_fallback: Optional[bool] = None
    retention_days: Optional[int] = Field(default=None, ge=1, le=3650)
    
def _is_loopback_local_url(raw: str) -> bool:
    import urllib.parse

    try:
        parsed = urllib.parse.urlsplit(raw.strip())
    except Exception:
        return False
    if parsed.scheme not in {"http", "https"} or parsed.username is not None or parsed.password is not None:
        return False
    host = (parsed.hostname or "").strip().lower()
    if os.getenv("PINEAL_ALLOW_REMOTE_LOCAL_LLM", "").strip().lower() in {"1", "true", "yes"}:
        return bool(host)
    return host in {"127.0.0.1", "localhost", "::1"}


async def api_vault(req: VaultPayload):
    # [FORENSIC VAULT-INTERLOCK] Placeholder ve SSRF retleri HER ŞEYDEN ÖNCE
    # yapılır, böylece reddedilen istek HİÇBİR bayrak kuramaz (kısmi mutasyon yok).
    if req.local_url and not _is_loopback_local_url(req.local_url):
        return JSONResponse(
            {"error": {"code": "LOCAL_URL_NOT_LOOPBACK", "message": "KASA REDDETTİ: local_url yalnız loopback (127.0.0.1 / localhost / ::1) olabilir."}},
            status_code=400,
        )
    if req.api_key and not _api._is_real_key(req.api_key):
        return JSONResponse(
            {"error": {"code": "PLACEHOLDER_KEY", "message": "KASA REDDETTİ: API anahtarı placeholder (ör. sk-or-v1-YOUR...); gerçek anahtar girin."}},
            status_code=400,
        )
    if req.x_cookie and not _api._cookie_pool_has_key(req.x_cookie):
        return JSONResponse(
            {"error": {"code": "PLACEHOLDER_KEY", "message": "KASA REDDETTİ: cookie havuzunda gerçek anahtar malzemesi yok (boş/placeholder)."}},
            status_code=400,
        )
    ig_session = req.ig_sessionid or req.ig_cookie
    if ig_session and not _api._is_real_key(ig_session):
        return JSONResponse(
            {"error": {"code": "PLACEHOLDER_KEY", "message": "KASA REDDETTİ: Instagram oturum çerezi placeholder (boş/örnek); gerçek sessionid girin."}},
            status_code=400,
        )
    is_global_op = _api._get_principal() in (None, "root")
    vault = _api.get_vault(req.client_id)
    executor = _api.get_executor(req.client_id)
    credential_submitted = bool(req.x_cookie or req.api_key or ig_session)
    if req.x_cookie:
        vault["x_cookie"] = req.x_cookie
        _api.broadcast_log(req.client_id, "INFO", "KASA: Twitter/X Cookie belleğe mühürlendi.")
    if ig_session:
        vault["ig_sessionid"] = ig_session.strip()
        _api.broadcast_log(req.client_id, "INFO", "KASA: Instagram oturum çerezi (sessionid) belleğe mühürlendi.")
    if req.api_key:
        executor.llm_gateway.set_key(req.api_key, unlock_live=True)
        if is_global_op:
            if _api.shadow_executor is not None:
                _api.shadow_executor.llm_gateway.set_key(req.api_key, unlock_live=True)
            if _api.dialogue_manager is not None:
                _api.dialogue_manager.llm.set_key(req.api_key, unlock_live=True)
            if _api.aspasia_chief is not None and getattr(_api.aspasia_chief, "llm", None) is not None:
                _api.aspasia_chief.llm.set_key(req.api_key, unlock_live=True)
        vault["or_key"] = True
        _api.broadcast_log(req.client_id, "INFO", "KASA: API Anahtarı girildi. Ağ geçidi aktif — canlı LLM kilidi açıldı.")

    if req.provider_keys:
        applied = []
        gateways = [executor.llm_gateway]
        if is_global_op:
            if _api.shadow_executor is not None:
                gateways.append(_api.shadow_executor.llm_gateway)
            if _api.dialogue_manager is not None:
                gateways.append(_api.dialogue_manager.llm)
            if _api.aspasia_chief is not None and getattr(_api.aspasia_chief, "llm", None) is not None:
                gateways.append(_api.aspasia_chief.llm)
        for provider_id, provider_key in req.provider_keys.items():
            if not _api._is_real_key(provider_key):
                _api.broadcast_log(req.client_id, "WARNING", f"KASA: placeholder saglayici anahtari reddedildi: {provider_id}")
                continue
            ok = True
            for gateway in gateways:
                try:
                    gateway.set_provider_key(provider_id, provider_key)
                except (ValueError, AttributeError):
                    ok = False
            if ok:
                applied.append(str(provider_id))
            else:
                _api.broadcast_log(req.client_id, "WARNING", f"KASA: saglayici anahtari uygulanamadi: {provider_id}")
        if applied:
            credential_submitted = True
            vault["provider_keys_set"] = sorted(set(applied))
            _api.broadcast_log(req.client_id, "INFO", f"KASA: {len(applied)} dogrudan-saglayici anahtari havuza eklendi.")

    if req.local_url or req.local_model or req.use_local is not None:
        active = bool(req.use_local) if req.use_local is not None else bool(vault.get("use_local", False))
        executor.llm_gateway.set_local_config(
            base_url=req.local_url or None,
            model_name=req.local_model or None,
            active=active,
        )
        if is_global_op and _api.aspasia_chief is not None and getattr(_api.aspasia_chief, "llm", None) is not None:
            _api.aspasia_chief.llm.set_local_config(
                base_url=req.local_url or None,
                model_name=req.local_model or None,
                active=active,
            )
        if req.use_local is not None:
            vault["use_local"] = active
        _api.broadcast_log(req.client_id, "INFO", f"KASA: Yerel Kısıtlamasız LLM Yapılandırıldı ({req.local_model or 'Ollama/LM Studio'}).")

    if req.tavily_key or req.serpapi_key or req.exa_key:
        real_search = {
            name: val for name, val in (
                ("tavily", req.tavily_key),
                ("serpapi", req.serpapi_key),
                ("exa", req.exa_key),
            ) if _api._is_real_key(val)
        }
        provided = [name for name, val in (
            ("tavily", req.tavily_key),
            ("serpapi", req.serpapi_key),
            ("exa", req.exa_key),
        ) if val]
        rejected = [name for name in provided if name not in real_search]
        if rejected:
            _api.broadcast_log(req.client_id, "WARNING", f"KASA: placeholder arama anahtari reddedildi: {', '.join(rejected)}")
        if real_search:
            executor.search_engine.set_keys(
                tavily=real_search.get("tavily"),
                serpapi=real_search.get("serpapi"),
                exa=real_search.get("exa"),
            )
        try:
            executor.search_engine.set_policy(
                {"vault_locked": not _check_vault_interlock(req.client_id)}
            )
        except Exception:
            logger.error("ARAMA MOTORU POLİTİKASI AKTARILAMADI (/api/vault) — dar taraf: kasa KİLİTLİ")
            _api.get_room(req.client_id)["vault_manually_locked"] = True
            return JSONResponse({"error": {"code": "VAULT_POLICY_FAILED", "message": "Kasa politikası uygulanamadı; kasa kilitli."}}, status_code=503)
        if real_search:
            vault["search_keys"] = True
            credential_submitted = True
            _api.broadcast_log(req.client_id, "INFO", "KASA: Arama Motoru anahtarları mühürlendi.")

    if req.capability_profile is not None and str(req.capability_profile).strip() != "":
        from agent_core.capabilities.state import set_runtime_capability_profile

        try:
            applied_profile = set_runtime_capability_profile(req.capability_profile)
        except ValueError:
            return JSONResponse(
                {"error": {"code": "INVALID_CAPABILITY_PROFILE", "message": "Geçersiz çalışma kipi seçimi."}},
                status_code=400,
            )
        vault["capability_profile"] = applied_profile
        _api.broadcast_log(req.client_id, "INFO", f"AYARLAR: Çalışma kipi güncellendi ({applied_profile}).")

    if req.allow_cross_platform_fallback is not None:
        vault["allow_cross_platform_fallback"] = bool(req.allow_cross_platform_fallback)

    if req.retention_days is not None:
        vault["retention_days"] = int(req.retention_days)
        if is_global_op:
            os.environ["PINEAL_RETENTION_DAYS"] = str(int(req.retention_days))
        try:
            executor.memory.purge_expired(float(req.retention_days))
        except Exception:
            logger.debug("Saklama süresi temizliği atlandı", exc_info=True)

    if credential_submitted and _api._room_vault_unlocked(vault):
        _api.get_room(req.client_id)["vault_manually_locked"] = False
    return {"status": "secured"}

class OverridePayload(BaseModel):
    client_id: str
    # [FIX #3] Sınırsız str alanları learnings.json'a sınırsız büyütme
    # + inject promptuna sınırsız enjeksiyon oluyordu; sınırlar hem
    # depolamayı hem prompt maliyetini sınırlar.
    fact: str = Field(min_length=1, max_length=2000)
    tag: str = Field(min_length=1, max_length=64)


def _read_learnings_safe(lp: str) -> tuple:
    """[AUDIT P2-9] learnings.json'ı her zaman (liste, sorun) olarak döndürür.

    Eskiden `json.load` try/except'i OLMADAN çağrılıyordu: dosya bir kez
    bozulursa (elle düzenleme, yarım yazma) endpoint KALICI 500 üretiyordu.
    Bozuk/şemasız dosya [] sayılır; orijinal baytlar ayrı yedeklenir (aşağı).
    """
    if not os.path.exists(lp):
        return [], None
    try:
        with open(lp, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError, OSError, RecursionError) as exc:
        # [AUDIT N2] RecursionError: derin nested JSON (geçerli JSON ama
        # ~60.000 seviye) json.load'ı RecursionError'a düşürür; eski catch
        # tuple'ında YOKTU -> endpoint KALICI 500 üretiyordu ve dosya
        # quarantine'edilmiyordu (dosya bozulmadan kaldığı için her istek
        # aynı 500'ü veriyordu).
        logger.warning(
            "LEARNINGS_CORRUPT: %s okunamadı (%s: %s); boş liste + yedek",
            lp, type(exc).__name__, str(exc)[:80],
        )
        return [], "corrupt"
    if not isinstance(data, list):
        logger.error("LEARNINGS_SCHEMA_INVALID: %s bir JSON listesi değil (%s)", lp, type(data).__name__)
        return [], "schema"
    return data, None


def _quarantine_learnings(lp: str, problem: str) -> Optional[str]:
    """Bozuk dosyayı okunabilir kalıcılıkla yedekler; dönen değer yedek yolu.

    [AUDIT N3] Yedekler ARTIK Sınırlı: her bozuk olay 1 dosya üretiyordu
    (ölçülen: 20 olay -> 20 dosya) ve hiçbir temizleyici yoktu — R1 deseninin
    disk versiyonu. Yedek başına `PINEAL_LEARNINGS_BACKUP_KEEP` (5) son
    yedek tutulur; en eski fazlası silinir. Ad içindeki mikrosaniye damgası
    sözlük sıralamasında kronolojiktir.
    """
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    backup = f"{lp}.{problem}.{stamp}"
    try:
        os.replace(lp, backup)
    except OSError as exc:
        logger.warning("LEARNINGS_BACKUP_FAILED: %s (%s)", lp, str(exc)[:80])
        return None
    try:
        keep = max(1, int(os.getenv("PINEAL_LEARNINGS_BACKUP_KEEP", "5")))
    except (TypeError, ValueError):
        keep = 5
    base, _ = os.path.split(lp)
    prefix = os.path.basename(lp) + "."
    try:
        backups = sorted(
            (
                name for name in os.listdir(base)
                if name.startswith(prefix) and name[len(prefix):].split(".")[0] in ("corrupt", "schema")
            )
        )
        for name in backups[:-keep]:
            try:
                os.remove(os.path.join(base, name))
            except OSError as exc:
                # Eski yedek temizliği: dosya zaten gone/erişilemez — debug izi.
                logger.debug("[_quarantine_learnings] eski yedek silinemedi: %s -> %s", name, exc)
    except OSError as exc:
        # Listeleme/erişim hatası: karantina yine de üst katmana bildirilir.
        logger.warning("[_quarantine_learnings] yedekler listelenemedi — iz bırakıldı: %s", exc, exc_info=True)
    return backup


def _write_learnings_atomic(lp: str, data: list) -> None:
    """[AUDIT P2-9] Atomik yazım: yarım/kısmi dosya bir daha asla oluşmaz."""
    tmp = f"{lp}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, lp)


async def api_override(req: OverridePayload):
    quarantined = None
    if req.fact.strip():
        executor = _api.get_executor(req.client_id)
        mem_dir = executor.memory.storage_path
        lp = executor.injector.resolve_path(mem_dir)
        def _locked_override_write():
            from backend.routes.commander import locked_learnings
            with locked_learnings(lp):
                learn, problem = _read_learnings_safe(lp)
                backup = _quarantine_learnings(lp, problem) if problem else None
                learn.append({"fact": req.fact.strip(), "tag": req.tag.strip(), "ts": datetime.now().isoformat(), "hash": hashlib.sha256(req.fact.strip().encode()).hexdigest()[:12]})
                _write_learnings_atomic(lp, learn)
                return backup
        quarantined = await asyncio.to_thread(_locked_override_write)
        if quarantined:
            _api.broadcast_log(req.client_id, "WARNING", f"HAFIZA: bozuk learnings.json yedeklendi ({os.path.basename(quarantined)}); kayıtsız devam")
        _api.broadcast_log(req.client_id, "INFO", f"HAFIZA: Yeni konsept mühürlendi [{req.tag.strip()}]")
    return {"status": "sealed", "quarantined": quarantined}

# [API-BÖLME 3 · 2026-10-16] `/api/telemetry` ucu `backend/routes/telemetry.py`
# modülüne taşındı (api.py tek-modül tavanı; bkz. API_MONOLITH_SPLIT_PLAN §4).
# Dış sözleşme korunur: ad, yol ve gövde aynen; yalnız bağımlılıklar ENJEKTE
# edilir. `api_telemetry` adı dışarıdan yeniden ihraç edilir. Kayıt, bağımlılık
# tanımları TAMAMlandıktan sonra yapılır (aşağıda `app.include_router` bloğu).
def _agent_statuses_snapshot() -> dict:
    """Agent Rack durum anlık görüntüsü (hata halinde boş sözlük)."""
    if not _api.HAS_AGENT_RACK or not _api.get_tracker:
        return {}
    try:
        tracker = _api.get_tracker()
        return tracker.get_all_statuses() if tracker else {}
    except Exception:
        return {}





# ─── v5.0: Agent Rack + Vault + Dialogue Manager canlı köprüleri ─────────

async def api_agents_status():
    """12 ajanin anlik durumu - Agent Rack beslenir.

    ``source`` UI'nin KAYNAK satırını besler ve GERÇEK taşıyıcıyı beyan eder:
      - ``redis_bus``  : PING'lenmiş Redis bağlantısı üzerinden okundu
      - ``in_memory``  : Redis yok/bağlanamadı, süreç-içi bellek
      - ``fallback``   : Agent Rack modülü hiç yüklenmedi
      - ``error``      : okuma patladı
    [RÖNTGEN 2026-09-23] Eskiden tracker varsa koşulsuz ``redis_bus``
    yazılıyordu; Redis kapalıyken bile UI "REDIS PUB/SUB" etiketi basıyordu.
    """
    if not _api.HAS_AGENT_RACK or not _api.get_tracker:
        return {"agents": [], "source": "fallback", "count": 0}
    try:
        tracker = _api.get_tracker()
        agents = tracker.get_status_list()
        state_fn = getattr(getattr(tracker, "redis_bus", None), "connection_state", None)
        source = state_fn() if callable(state_fn) else "in_memory"
        return {
            "agents": agents, "source": source, "count": len(agents),
            # Çok-süreçli işaretçi filosu: sinyal kaybı (deaf/unreachable)
            # AÇIKça yüzeye çıkar — son sinyalin yaşı ve dinamik eşik.
            "beacon": await _api._beacon_liveness(getattr(_api.app.state, "redis_bus", None)),
        }
    except Exception as e:
        logger.warning(f"Agent status okuma hatasi: {e}")
        return {"agents": [], "source": "error", "error": str(e)[:100], "count": 0}


async def api_update_agent_status(agent_id: str, status: str, metadata: Optional[dict] = None):
    """Ajan durumunu guncelle - yalniz kok (root) ya da dahili tek-operator kabul edilir."""
    if _api._get_principal() not in (None, "root"):
        raise RoomForbiddenError("agents_status")
    if not _api.HAS_AGENT_RACK or not _api.get_tracker:
        return {"status": "fallback", "agent_id": agent_id}
    try:
        tracker = _api.get_tracker()
        result = await tracker.update_status(agent_id, status, metadata)
        # WS uzerinden de yayinla
        # Tum odalara broadcast
        for client_id in list(_api.app.state.rooms.keys()):
            room = _api.app.state.rooms.get(client_id)
            if room:
                payload = _api._ws_json({
                    "type": "agent_status_update",
                    "agent_id": agent_id,
                    "status": status,
                    "timestamp": result.get("timestamp"),
                    "metadata": metadata or {}
                })
                # Kuyruga ekle - dogrudan WS gonderimi
                try:
                    await _api._send_ws(room, payload)
                except Exception as exc:
                    logger.warning(
                        "[api_update_agent_status] beklenmeyen hata (Exception) yutulmadı — iz bırakıldı: %s", exc, exc_info=True
                    )
        return {"status": "updated", "agent": result}
    except Exception as e:
        return JSONResponse({"error": {"code": "AGENT_UPDATE_FAILED", "message": str(e)[:200]}}, status_code=500)


class VaultStatusPayload(BaseModel):
    client_id: str = "default"
    action: Optional[str] = None


async def api_vault_status(client_id: str = "default"):
    """Vault kilit durumu - mandal baglantisi.

    [FORENSIC VAULT-INTERLOCK] `locked`/`can_scrape`, `/api/initiate` ile
    AYNI kapıdan (`_check_vault_interlock`) okunur: dosya varlığı kilidi
    açmaz, yalnızca gerçek anahtar malzemesi açar.
    """
    room = _api.get_room(client_id)
    vault = room["vault"]
    unlocked = _check_vault_interlock(client_id)
    file_vault = _api._load_vault()
    return {
        "locked": not unlocked,
        "has_api_key": vault.get("or_key") is True,
        "has_session": _api._is_real_key(vault.get("ig_sessionid")),
        "has_cookie": _api._cookie_pool_has_key(vault.get("x_cookie")),
        "file_vault_exists": bool(file_vault),
        "file_vault_has_keys": _api._vault_file_has_key_material(file_vault),
        "can_scrape": unlocked,  # Vault kilidi: anahtar yoksa OSINT/Scraper cikmaz
        "message": "VAULT ACIK - dis dunya erisimi serbest" if unlocked else "VAULT KILITLI - operator anahtari cevirmeden OSINT/Scraper cikmaz"
    }


async def api_llm_routing(client_id: str = "default"):
    """Salt-okunur ajan/ozellik -> model yonlendirme haritasi ve aktif saglayici durumu (sir donmez)."""
    room = _api.get_room(client_id)
    vault = room["vault"]
    executor = _api.get_executor(client_id)
    snapshot = executor.llm_gateway.effective_routing_snapshot()
    from agent_core.capabilities.state import capability_profile_summary

    return {
        "provider_keys_set": list(vault.get("provider_keys_set") or []),
        "has_openrouter": vault.get("or_key") is True,
        "use_local": bool(vault.get("use_local", False)),
        "has_tavily": bool(vault.get("tavily") or getattr(executor.search_engine, "tavily_key", None) or os.getenv("TAVILY_API_KEY")),
        "has_serpapi": bool(vault.get("serpapi")),
        "has_exa": bool(vault.get("exa")),
        "capability_profile": vault.get("capability_profile") or capability_profile_summary().get("profile", "strict"),
        "allow_cross_platform_fallback": bool(vault.get("allow_cross_platform_fallback", False)),
        "retention_days": int(vault.get("retention_days") or os.environ.get("PINEAL_RETENTION_DAYS") or 30),
        "routing": snapshot,
    }


async def api_vault_status_toggle(payload: VaultStatusPayload):
    """Vault kilit durumu gecisi (POST /api/vault/status toggle)"""
    if payload.action == "lock":
        return await api_vault_lock(payload)
    elif payload.action == "unlock":
        return await api_vault_unlock(payload)
    return await api_vault_status(payload.client_id)


async def api_vault_lock(payload: VaultStatusPayload):
    """Vault'u kilitle - dis dunya erisimini durdur"""
    room = _api.get_room(payload.client_id)
    # Anahtar silinmez: yalnız dış-çıkış mandalı kapanır. Unlock aynı
    # malzemeyle tekrar açabilmeli.
    room["vault_manually_locked"] = True
    _api.broadcast_log(payload.client_id, "WARNING", "VAULT KILITLENDI: Dis dunya erisimi durduruldu, OSINT/Scraper bloklandi")
    return {"status": "locked", "message": "Kasa kilitlendi, dis dunya erisimi durduruldu"}


async def api_vault_unlock(payload: VaultStatusPayload):
    """Vault kilidini ac - backend tarafinda sadece durum raporu, gercek acma /api/vault ile"""
    room = _api.get_room(payload.client_id)
    previously_locked = room.get("vault_manually_locked", False)
    room["vault_manually_locked"] = False
    if not _check_vault_interlock(payload.client_id):
        room["vault_manually_locked"] = previously_locked
        return JSONResponse(
            {"error": {"code": "VAULT_LOCKED", "message": "Kasada anahtar yok, once /api/vault ile anahtar girin"}},
            status_code=423
        )
    _api.broadcast_log(payload.client_id, "INFO", "VAULT ACILDI: Dis dunya erisimi serbest")
    return {"status": "unlocked", "can_scrape": True}


# Vault interlock helper
_VAULT_KEY_FIELDS = (
    "api_key",       # OpenRouter master (eski düz şema)
    "or_key",        # oda kasasında "gerçek anahtar uygulandı" bayrağı
    "ig_sessionid",  # Instagram oturum kimliği
    "x_cookie",      # Instagram çerez malzemesi
    "tavily_key",
    "serpapi_key",
    "exa_key",
)

# Yer tutucu değerler anahtar DEĞİLDİR: .env.example'dan kopyalanan
# "sk-or-v1-YOUR..." satırı kasayı açmamalı.
_VAULT_PLACEHOLDER_MARKERS = ("your", "changeme", "placeholder", "xxx", "<", "ornek", "örnek")


def _vault_bears_key_material(vault: dict) -> bool:
    """Kasa dict'i GERÇEK anahtar/oturum malzemesi taşıyor mu?

    [RÖNTGEN 2026-09-23] `.pineal_vault.json` dosyasının VARLIĞI yetki
    değildi ama eski `_check_vault_interlock` onu öyle sayıyordu
    (`or ... or _load_vault()`): `{"providers": {}}` gibi bomboş bir dosya
    bile dış-dünya mandalını açıyordu. Bu yardımcı "dosya var" ile "anahtar
    var" ayrımını tek yerde yapar:
      - providers/provider_keys içinde uygulanabilir anahtar, VEYA
      - _VAULT_KEY_FIELDS'te yer tutucu olmayan gerçek değer.
    """
    if not isinstance(vault, dict) or not vault:
        return False
    applied, openrouter_key, _skipped = _api._extract_vault_provider_keys(vault)
    # `_extract_*` yer tutucu süzmez; çıkarılan her değer gerçeklik kapısından
    # geçirilir (örn. providers.gemini.api_key="PLACEHOLDER" mandalı açamaz).
    if openrouter_key and _api._is_real_key(openrouter_key):
        return True
    if any(_api._is_real_key(key) for key in applied.values()):
        return True
    for field in _VAULT_KEY_FIELDS:
        raw = vault.get(field)
        if raw is True:  # oda kasasında "uygulandı" bayrağı
            return True
        if not isinstance(raw, str):
            continue
        value = raw.strip()
        if not value:
            continue
        lowered = value.lower()
        if any(marker in lowered for marker in _VAULT_PLACEHOLDER_MARKERS):
            continue
        return True
    return False


def _check_vault_interlock(client_id: str) -> bool:
    """True = acik, False = kilitli (dis dunya erisimi yok).

    [RÖNTGEN 2026-09-23] Eskiden son koşul `_load_vault()` idi: diskteki
    `.pineal_vault.json` dosyasının VARLIĞI (içinde tek anahtar olmasa bile,
    ör. `{"providers": {}}`) mandalı açıyordu. Dosya varlığı yetki değildir;
    kasa ancak GERÇEK anahtar/oturum malzemesi taşıyorsa açıktır.
    """
    try:
        room = _api.get_room(client_id)
        if room.get("vault_manually_locked"):
            return False
        # PINEAL_ROUTER_LIVE tek başına mandalı açamaz (anahtar malzemesi aranır)
        vault = room.get("vault") or {}
        unlocked = bool(
            vault.get("or_key") or vault.get("ig_sessionid") or vault.get("x_cookie")
        )
        if not unlocked:
            # Dosya kasası: VARLIK değil, GERÇEK anahtar malzemesi aranır.
            unlocked = _vault_bears_key_material(_api._load_vault())
    except Exception:
        # Fail-closed (dar taraf: KİLİTLİ) — ama arıza YUTULMAZ: mandalın
        # neden okunamadığı logda görünür, yoksa "kasa kilitli" ile "kasa
        # kontrolü çöktü" ayırt edilemez.
        logger.error(
            "KASA MANDALI DEĞERLENDİRİLEMEDİ — dar taraf: KİLİTLİ (client_id=%s)",
            client_id, exc_info=True,
        )
        unlocked = False
    # [E-GÖZ2-3 · YAPRAK HAT] Karar, `_require_vault_open` içinde yaprak kasa
    # kapısına (agent_core.scraper.vault_gate) bildirilir — sınır kapısı
    # atlanırsa yaprak katmanı ikinci savunmadır. Kararın tek sahibi
    # `_check_vault_interlock`'tür; yaprak uydurmaz.
    return unlocked


def register_vault_and_agents_routes(app: Any) -> None:
    app.post('/api/vault')(api_vault)
    app.post('/api/override')(api_override)
    app.get('/api/agents/status')(api_agents_status)
    app.post('/api/agents/status/{agent_id}')(api_update_agent_status)
    app.get('/api/vault/status')(api_vault_status)
    app.get('/api/llm/routing')(api_llm_routing)
    app.post('/api/vault/status')(api_vault_status_toggle)
    app.post('/api/vault/lock')(api_vault_lock)
    app.post('/api/vault/unlock')(api_vault_unlock)
