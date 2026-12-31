"""Extracted route module: minor_gate (GENESIS G4 monolith split)."""

from __future__ import annotations

import backend.api as _api  # noqa: E402

from typing import Any

from backend.api import (  # noqa: E402
    BaseModel,
    Field,
    JSONResponse,
    List,
    MINOR_BLOCKED_MESSAGE,
    Optional,
    Request,
    RoomForbiddenError,
    _MAX_CLIENT_ID_LENGTH,
    hashlib,
    logger,
)

class MinorCasePayload(BaseModel):
    """Operatörün çocuk vakası beyanı (oda bazlı; şartlar `MinorGate`'te).

    `subject_is_minor` varsayılanı ``True``'dur: bu uca gelen gövde ZATEN bir
    çocuk beyanıdır, "emin değilim" diye gönderilmez. Beyan edip dört şartı
    doldurmamak kilidi açmaz — yalnız `POST /api/minor/clear` kaldırır.
    """

    client_id: str = Field(default="default", max_length=_MAX_CLIENT_ID_LENGTH)
    subject_is_minor: bool = True
    case_type: str = Field(default="", max_length=64)
    family_notified: bool = False
    reason: str = Field(default="", max_length=4_000)
    verified: bool = False
    council_approvals: List[str] = Field(default_factory=list, max_length=32)
    case_id: str = Field(default="", max_length=128)


class ClientRefPayload(BaseModel):
    """Yalnız oda kimliği taşıyan gövde (beyan kaldırma vb.)."""

    client_id: str = Field(default="default", max_length=_MAX_CLIENT_ID_LENGTH)



def _require_room_seal(client_id: str):
    """Oda mührü — ama odayı OLUŞTURMADAN (salt-okunur/beyan uçları için).

    Ret durumunda ``RoomForbiddenError`` fırlatır; gövde oda reddiyle birebir
    aynıdır (oda adı ve beyanın varlığı doğrulanmaz). ``None`` -> serbest.
    """
    if _api._check_room_seal(client_id, _api.app.state.rooms, _api._get_principal()) == "forbidden":
        raise RoomForbiddenError(client_id)
    return None


def _minor_case_for(client_id: str):
    """Odaya ait çocuk BEYANI — yoksa ``None``. Oda OLUŞTURMAZ (salt okunur).

    Okuma yolu bilinçli olarak yan etkisizdir: durum sorguları oda açıp
    bellek tüketmemelidir. Beyan oda sözlüğünde DEĞİL, süreç geneli
    `app.state.minor_cases` içinde tutulur — oda tahliyesi (30 dk boşta)
    beyanı düşürseydi kilit sessizce açılırdı.
    """
    from agent_core.safety import coerce_minor_case

    return coerce_minor_case(_api.app.state.minor_cases.get(client_id))


def _minor_ledger_record(case, decision, *, client_id: str, subject: str = "") -> None:
    """Kararı denetim defterine yazar — SESSİZ YUTMA YOK.

    Defter yazılamazsa kilit GEVŞEMEZ (karar zaten verilmiş ve uygulanmıştır)
    ama arıza operatörün göreceği biçimde loglanır.
    """
    from agent_core.safety import MinorCaseLedger

    try:
        MinorCaseLedger().record(
            case, decision, capability_id="api.door", subject=subject,
        )
    except Exception:
        logger.error(
            "ÇOCUK KİLİDİ DEFTERİ YAZILAMADI (karar uygulandı, kayıt eksik) "
            "client_id=%s reason=%s",
            client_id, getattr(decision, "reason_code", "?"), exc_info=True,
        )


def _minor_blocked_response(client_id: str, decision) -> JSONResponse:
    """Çocuk kilidi reddi (451: hukuki/etik gerekçeyle reddedildi)."""
    return JSONResponse(
        {
            "error": {
                "code": "MINOR_BLOCKED",
                "message": MINOR_BLOCKED_MESSAGE,
                "reason_code": getattr(decision, "reason_code", ""),
                "detail": getattr(decision, "detail", ""),
            },
            "minor_case": {
                "subject_is_minor": True,
                "reason_code": getattr(decision, "reason_code", ""),
            },
            "client_id": client_id,
        },
        status_code=451,
    )


def _evaluate_declared_case(
    client_id: str, case, *, subject: str = ""
) -> Optional[JSONResponse]:
    """Tek beyanı değerlendirir: ``None`` = geçti, 451 = durdu (defter yazılır)."""
    from agent_core.safety import MinorDecision, MinorGate

    try:
        decision = MinorGate().evaluate(case)
    except Exception:
        # Sessiz yutma YOK (fail-closed): kilit değerlendirilemiyorsa DAR
        # taraf seçilir — istek reddedilir, çünkü "belki geçer" demek
        # kilidin varlığını anlamsız kılardı.
        logger.error(
            "ÇOCUK KİLİDİ DEĞERLENDİRİLEMEDİ — dar taraf: RED (client_id=%s)",
            client_id, exc_info=True,
        )
        return _minor_blocked_response(
            client_id,
            MinorDecision.deny("gate_error", "Kilit değerlendirilemedi; dar taraf: ret."),
        )
    _minor_ledger_record(case, decision, client_id=client_id, subject=subject)
    if decision.allowed:
        return None
    logger.warning(
        "ÇOCUK KİLİDİ: istek KAPIDA reddedildi (client_id=%s, reason=%s)",
        client_id, decision.reason_code,
    )
    return _minor_blocked_response(client_id, decision)


def _require_minor_clearance(
    client_id: Optional[str], *, subject: str = ""
) -> Optional[JSONResponse]:
    """ÇOCUK KİLİDİ KAPISI. Beyan yoksa ``None``; şartlar eksikse 451 döner.

    Her dış-ağ/tarayıcı ucu gövdesinin İLK işi olarak bunu çağırmak zorundadır
    (kasa kapısından ÖNCE)::

        if (blocked := _require_minor_clearance(req.client_id)) is not None:
            return blocked

    Beyan YOKLUĞU "yetişkin" demek değildir: bu katman yaş uydurmaz, karar
    mercii operatördür (ürün kuralı: yetişkin için sistem engel koymaz).
    Beyan VARSA şartlar `MinorGate` ile değerlendirilir ve karar istisnasız
    uygulanır; onaylı vakada istek normal akışına devam eder.

    ``client_id=None`` → uç, gövdesinde oda ADI taşımıyor ama hedef materyali
    işliyor (profil/ileti/görev). "Odayı söyleyemedim" bir KAÇIŞ YOLU DEĞİLDİR:
    bu modda beyan edilmiş odalardan dört şartı sağlamayan BİRİ varsa istek
    reddedilir. Fail-closed yön bilinçli: oda adı taşımayan ucun beyanı
    atlamasına izin vermek, kilidi isteğe bağlı kılardı.
    """
    if client_id is None:
        for other_id in list(_api.app.state.minor_cases):
            case = _minor_case_for(other_id)
            if case is None:
                continue
            blocked = _evaluate_declared_case(other_id, case, subject=subject)
            if blocked is not None:
                return blocked
        return None
    case = _minor_case_for(client_id)
    if case is None:
        return None
    return _evaluate_declared_case(client_id, case, subject=subject)


async def api_minor_case_register(req: MinorCasePayload):
    """Operatörün çocuk beyanını kaydeder (oda bazlı — TEK kaynak).

    Kayıt, beyanı "onay" değil "dur" olarak kurar: dört şart tamam değilse
    yanıt `allowed:false` döner ve o odanın TÜM dış-çıkış kapıları 451 verir.
    Bağımsız vaka/onay altyapısı yokken beyan izin vermez ve kilit kapalı kalır.
    """
    if not req.client_id or len(req.client_id) > _api._MAX_CLIENT_ID_LENGTH:
        return JSONResponse(
            {"error": {"code": "INVALID_CLIENT_ID", "message": "Geçersiz client_id"}},
            status_code=400,
        )
    try:
        _api.validate_identifier(req.client_id, field="client_id")
    except ValueError:
        return JSONResponse(
            {"error": {"code": "INVALID_CLIENT_ID", "message": "Geçersiz client_id"}},
            status_code=400,
        )
    # ÇAPRAZ OPERATÖR YAZMASI KAPANDI: başka operatörün odasına beyan
    # KONULAMAZ (kilidi kilitleyerek DoS ya da sahte "onaylı vaka" üretme).
    _require_room_seal(req.client_id)
    import backend.api as _api_mod

    if (
        req.client_id not in _api.app.state.minor_cases
        and len(_api.app.state.minor_cases) >= _api_mod._MINOR_CASE_MAX_ENTRIES
    ):
        return JSONResponse(
            {
                "error": {
                    "code": "MINOR_CASE_CAPACITY",
                    "message": (
                        "Çocuk beyanı deposu dolu; önce kapanmış beyanları "
                        "temizleyin (POST /api/minor/clear)."
                    ),
                }
            },
            status_code=503,
        )
    from agent_core.safety import MinorCaseContext, MinorGate, coerce_minor_case

    case = coerce_minor_case(req.model_dump())
    if case is None:
        case = MinorCaseContext(subject_is_minor=bool(req.subject_is_minor))
    decision = MinorGate().evaluate(case)
    # [GENESIS G0.2] Fail-closed: subject_is_minor=True olan her beyan odayı KİLİTLER.
    persisted = bool(case.subject_is_minor)
    if persisted:
        _api.app.state.minor_cases[req.client_id] = case
    _minor_ledger_record(case, decision, client_id=req.client_id)
    return {
        "client_id": req.client_id,
        "declared": persisted,
        "subject_is_minor": case.subject_is_minor,
        "allowed": decision.allowed,
        "reason_code": decision.reason_code,
        "detail": decision.detail,
        "case_id": case.case_id,
    }


async def api_minor_case_clear(req: ClientRefPayload):
    """Çocuk beyanını KALDIRIR (vaka kapandı) — kilidi zaman aşımı açmaz."""
    # EN KRİTİK MÜHÜR: beyanı silmek çocuk KİLİDİNİ AÇAR. Başka bir operatör
    # bunu yapabiliyordu; artık 403 (GO_LIVE.md §5.1).
    _require_room_seal(req.client_id)
    had = _api.app.state.minor_cases.pop(req.client_id, None) is not None
    if had:
        logger.info("ÇOCUK KİLİDİ: beyan operatör tarafından kaldırıldı (client_id=%s)", req.client_id)
    return {"client_id": req.client_id, "cleared": had}


async def api_minor_case_state(client_id: str = "default"):
    """Dürüst durum: beyan var mı, geçiyor mu, geçmiyorsa NEDEN."""
    if not client_id or len(client_id) > _api._MAX_CLIENT_ID_LENGTH:
        return JSONResponse(
            {"error": {"code": "INVALID_CLIENT_ID", "message": "Geçersiz client_id"}},
            status_code=400,
        )
    # ÇAPRAZ OPERATÖR SIZINTISI KAPANDI: beyan durumu başka operatörün odası
    # için okunamaz (case_type/case_id sızıyordu). Oda OLUŞTURMAZ.
    _require_room_seal(client_id)
    case = _minor_case_for(client_id)
    if case is None:
        return {
            "client_id": client_id,
            "declared": False,
            "cleared": True,
            "reason_code": "not_declared",
            "detail": (
                "Bu oda için çocuk beyanı yok. Bu katman yaş UYDURMAZ; "
                "hedefin çocuk olduğu biliniyorsa operatör beyan etmelidir."
            ),
        }
    from agent_core.safety import MinorGate

    decision = MinorGate().evaluate(case)
    return {
        "client_id": client_id,
        "declared": True,
        "cleared": decision.allowed,
        "subject_is_minor": True,
        "case_type": case.case_type,
        "case_id": case.case_id,
        "allowed": decision.allowed,
        "reason_code": decision.reason_code,
        "detail": decision.detail,
    }


def _dialogue_scope_prefix(request: Request) -> str:
    """Server-derived identity prefix for in-memory dialogue session keys.

    Dialogue sessions are not rooms, so they must not use caller-supplied
    ``task_id`` as their whole storage key. The auth middleware's rate identity
    is already derived from the configured token (or client address in local
    development); hashing it keeps raw identity material out of session keys.
    """
    identity = getattr(request.state, "rate_identity", None)
    if not isinstance(identity, str) or not identity:
        identity = _api._get_principal()
    if not identity:
        identity = _api.client_ip(
            forwarded_for=request.headers.get("x-forwarded-for"),
            socket_host=request.client.host if request.client else None,
        )
    if not identity:
        identity = "unknown"
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24] + ":"


async def api_dialogue_sessions(request: Request):
    """List only the authenticated caller's scoped dialogue sessions."""
    if _api.dialogue_manager is None:
        return {"sessions": [], "count": 0}
    try:
        prefix = _dialogue_scope_prefix(request)
        sessions = []
        for session_key, ctx in _api.dialogue_manager.sessions.items():
            if not session_key.startswith(prefix):
                continue
            sessions.append({
                "task_id": session_key[len(prefix):],
                "history_count": len(ctx.history),
                "last_seen": ctx.last_seen,
                "target_profile": bool(ctx.target_profile),
            })
        return {"sessions": sessions, "count": len(sessions), "evicted": _api.dialogue_manager.evicted}
    except Exception as e:
        return {"sessions": [], "count": 0, "error": str(e)[:100]}


def register_minor_gate_routes(app: Any) -> None:
    app.post('/api/minor/case')(api_minor_case_register)
    app.post('/api/minor/clear')(api_minor_case_clear)
    app.get('/api/minor/state')(api_minor_case_state)
    app.get('/api/dialogue/sessions')(api_dialogue_sessions)
