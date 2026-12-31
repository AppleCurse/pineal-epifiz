"""Extracted route module: browser_routes (GENESIS G4 monolith split)."""

from __future__ import annotations

from typing import Any

import backend.api as _api

from backend.api import (  # noqa: E402
    BaseModel,
    Field,
    JSONResponse,
    StreamingResponse,
    io,
)

from backend.routes.minor_gate import (  # noqa: E402
    _require_minor_clearance,
)

class BrowserClientPayload(BaseModel):
    client_id: str


class BrowserOpenPayload(BaseModel):
    client_id: str
    url: str = ""


class BrowserClickPayload(BaseModel):
    client_id: str
    x: int = 0
    y: int = 0


class BrowserTypePayload(BaseModel):
    client_id: str
    text: str = Field(max_length=500)


class BrowserPressPayload(BaseModel):
    client_id: str
    key: str = Field(max_length=24)


def _browser_error_response(e: Exception):
    from agent_core.services.browser_session import (
        BrowserNotOpenError,
        BrowserUnavailableError,
        VaultLockedError,
    )

    # [KASA MANDALI] Tarayıcı katmanı kasayı kilitli görürse 423 Locked.
    # API kapısındaki denetim atlanmış olsa bile burası ikinci sürgüdür.
    if isinstance(e, VaultLockedError):
        return JSONResponse(
            {
                "error": {"code": "VAULT_LOCKED", "message": str(e)[:200]},
                "vault_locked": True,
            },
            status_code=423,
        )
    if isinstance(e, BrowserUnavailableError):
        return JSONResponse(
            {"error": {"code": "BROWSER_UNAVAILABLE", "message": str(e)[:200]}},
            status_code=503,
        )
    if isinstance(e, BrowserNotOpenError):
        return JSONResponse(
            {"error": {"code": "BROWSER_NOT_OPEN", "message": str(e)[:200]}},
            status_code=409,
        )
    if isinstance(e, ValueError):
        return JSONResponse(
            {"error": {"code": "BROWSER_BAD_REQUEST", "message": str(e)[:200]}},
            status_code=400,
        )
    return JSONResponse(
        {"error": {"code": "BROWSER_ERROR", "message": str(e)[:200]}}, status_code=500
    )


async def api_browser_open(req: BrowserOpenPayload):
    # [ÇOCUK KİLİDİ] Kasa kapısından ÖNCE (istisnasız).
    if (blocked := _require_minor_clearance(req.client_id, subject=req.url)) is not None:
        return blocked
    # [KASA MANDALI] Kasa kilitliyse tarayıcı AÇILAMAZ (dış dünyaya kanal).
    if (locked := _api._require_vault_open(req.client_id)) is not None:
        return locked
    room = _api.get_room(req.client_id)
    try:
        result = await _api._room_browser(room).open(req.url)
    except Exception as e:
        return _browser_error_response(e)
    _api.broadcast_log(req.client_id, "INFO", f"TARAYICI: Canlı oturum açıldı -> {result.get('url', '')[:80]}")
    return result


async def api_browser_shot(client_id: str):
    # [ÇOCUK KİLİDİ] Kasa kapısından ÖNCE (istisnasız).
    if (blocked := _require_minor_clearance(client_id)) is not None:
        return blocked
    # [KASA MANDALI] Ekran görüntüsü hedef siteden veri çeker -> dış hareket.
    if (locked := _api._require_vault_open(client_id)) is not None:
        return locked
    room = _api.get_room(client_id)
    try:
        png = await _api._room_browser(room).shot()
    except Exception as e:
        return _browser_error_response(e)
    return StreamingResponse(io.BytesIO(png), media_type="image/png")


async def api_browser_state(client_id: str):
    # [ÇOCUK KİLİDİ] Kasa kapısından ÖNCE (istisnasız).
    if (blocked := _require_minor_clearance(client_id)) is not None:
        return blocked
    # [KASA MANDALI] Durum okuması da kapıdan geçer: kilitliyken "tarayıcı
    # hazır" görüntüsü vermek kilidin etrafından dolaşmaktır.
    if (locked := _api._require_vault_open(client_id)) is not None:
        return locked
    room = _api.get_room(client_id)
    st = await _api._room_browser(room).state()
    st["saved_session"] = "ig_sessionid" in room.get("vault", {})
    return st


async def api_browser_click(req: BrowserClickPayload):
    # [ÇOCUK KİLİDİ] Kasa kapısından ÖNCE (istisnasız).
    if (blocked := _require_minor_clearance(req.client_id)) is not None:
        return blocked
    if (locked := _api._require_vault_open(req.client_id)) is not None:
        return locked
    room = _api.get_room(req.client_id)
    try:
        return await _api._room_browser(room).click(req.x, req.y)
    except Exception as e:
        return _browser_error_response(e)


async def api_browser_type(req: BrowserTypePayload):
    # [ÇOCUK KİLİDİ] Kasa kapısından ÖNCE (istisnasız).
    if (blocked := _require_minor_clearance(req.client_id)) is not None:
        return blocked
    if (locked := _api._require_vault_open(req.client_id)) is not None:
        return locked
    room = _api.get_room(req.client_id)
    try:
        # NOT: metin yalnızca tarayıcıya yazılır; loga/hafızaya alınmaz.
        return await _api._room_browser(room).type_text(req.text)
    except Exception as e:
        return _browser_error_response(e)


async def api_browser_press(req: BrowserPressPayload):
    # [ÇOCUK KİLİDİ] Kasa kapısından ÖNCE (istisnasız).
    if (blocked := _require_minor_clearance(req.client_id)) is not None:
        return blocked
    if (locked := _api._require_vault_open(req.client_id)) is not None:
        return locked
    room = _api.get_room(req.client_id)
    try:
        return await _api._room_browser(room).press(req.key)
    except Exception as e:
        return _browser_error_response(e)


async def api_browser_back(req: BrowserClientPayload):
    # [ÇOCUK KİLİDİ] Kasa kapısından ÖNCE (istisnasız).
    if (blocked := _require_minor_clearance(req.client_id)) is not None:
        return blocked
    if (locked := _api._require_vault_open(req.client_id)) is not None:
        return locked
    room = _api.get_room(req.client_id)
    try:
        return await _api._room_browser(room).back()
    except Exception as e:
        return _browser_error_response(e)


async def api_browser_save(req: BrowserClientPayload):
    # [ÇOCUK KİLİDİ] Kasa kapısından ÖNCE (istisnasız).
    if (blocked := _require_minor_clearance(req.client_id)) is not None:
        return blocked
    if (locked := _api._require_vault_open(req.client_id)) is not None:
        return locked
    room = _api.get_room(req.client_id)
    try:
        sessionid = await _api._room_browser(room).session_cookie()
    except Exception as e:
        return _browser_error_response(e)
    if not sessionid:
        return {
            "status": "no_session",
            "saved": False,
            "hint": "Tarayıcıda Instagram girişi tamamlanmamış (sessionid yok).",
        }
    room["vault"]["ig_sessionid"] = sessionid
    _api.broadcast_log(req.client_id, "INFO", "KASA: Canlı IG oturumu mühürlendi (sessionid).")
    return {"status": "saved", "saved": True}


async def api_browser_close(req: BrowserClientPayload):
    # [KASA MANDALI — BİLİNÇLİ MUAFİYET] `close` dışarıya ÇIKMAZ; açık
    # Chromium kanalını KAPATIR. Kasa kilitliyken reddedilirse arkada canlı
    # tarayıcı süreci sızar (zombi) — yani muafiyet kilidi zayıflatmaz,
    # güçlendirir. Bkz. VAULT_EGRESS_EXEMPT_ROUTES.
    room = _api.get_room(req.client_id)
    return await _api._room_browser(room).close()


def register_browser_routes(app: Any) -> None:
    app.post('/api/browser/open')(api_browser_open)
    app.get('/api/browser/shot')(api_browser_shot)
    app.get('/api/browser/state')(api_browser_state)
    app.post('/api/browser/click')(api_browser_click)
    app.post('/api/browser/type')(api_browser_type)
    app.post('/api/browser/press')(api_browser_press)
    app.post('/api/browser/back')(api_browser_back)
    app.post('/api/browser/save')(api_browser_save)
    app.post('/api/browser/close')(api_browser_close)
