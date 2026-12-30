"""Yaprak kasa kapısı (leaf vault gate) — E-GÖZ2-3.

Denetim (2026-10-06, E-GÖZ2-3): kasa kilidi yalnız API sınırında
(``backend/api.py::_require_vault_open``) duruyordu; scraper/OSINT yaprak
katmanı kilit durumunu HİÇ okumuyordu. Yani kapı atlanırsa (yeni bir iç
çağrı yolu, MCP, worker, CLI) ikinci bir savunma yoktu.

Bu modül o ikinci hattır:

* ``agent_core/scraper/run_scraper.py``  — CLI, tarayıcıyı kilitliyken AÇMAZ.
* ``agent_core/services/holehe_scanner.py`` — taramaya girmeden kilit okur.
* ``agent_core/capabilities/egress.py`` — OSINT amaçlı istemciyi kurmaz.

Karar kaynağı (öncelik sırası — tek yer, tek söz):

1. **Bağlam yetkisi**: API sınırı ``_require_vault_open`` kapısından geçtiyse
   aynı istek görevinde ``authorize_vault_egress()`` bağlamı işaretlenir.
   Oda kasası (bellek içi anahtar) bu sayede yaprak katmana akar.
2. **Dosya kasası**: ``.pineal_vault.json`` GERÇEK anahtar/oturum malzemesi
   taşıyorsa açık (dosya VARLIĞI yetki değildir — placeholder anahtar sayılmaz).
3. **Ortam**: ``PINEAL_ENV=production`` ise ve yukarılarındaki yetki yoksa
   **fail-closed: KİLİTLİ**. Geliştirme ortamında kapı (bilinçli) sınır
   katmanına devredilir; asıl zorlama üretimdedir ve testlerle kilitlenir.

Dürüstlük: kilitliyken iş "başarısız gibi görünmez" — ``VaultLockedError``
veya ``available:false + vault_locked`` olarak AÇIKÇA bildirilir.
"""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator, Optional

logger = logging.getLogger(__name__)

__all__ = [
    "VaultLockedError",
    "authorize_vault_egress",
    "get_vault_status",
    "is_locked",
    "mark_vault_egress_authorized",
    "require_open",
    "vault_egress_authorized",
]

#: API sınırının işaretlediği istek-bağlamı yetkisi (None = sınır geçilmedi).
_auth_ctx: ContextVar[Optional[bool]] = ContextVar(
    "pineal_vault_egress_authorized", default=None
)

from agent_core.utils.vault_path import default_vault_file  # noqa: E402  (modül docstring sonrası)

DEFAULT_VAULT_FILE = default_vault_file()

#: Yer tutucu değerler anahtar DEĞİLDİR (backend/_vault_bears_key_material
#: ile aynı sözleşme): "sk-or-v1-YOUR..." satırı mandalı açamaz.
_PLACEHOLDER_MARKERS = (
    "YOUR_", "YOUR-", "YOUR ", "_YOUR",
    "PLACEHOLDER", "EXAMPLE", "CHANGE_ME", "CHANGEME",
    "REPLACE_ME", "REPLACEME", "INSERT_", "SAMPLE_KEY",
    "ORNEK", "ÖRNEK",
)
_PLACEHOLDER_PREFIXES = ("sk-or-v1-YOUR", "sk-ant-YOUR", "AIzaSyYOUR")

#: Düz seviyede aranacak anahtar alanları (odada ``or_key`` gibi).
_KEY_FIELDS = frozenset({
    "or_key",
    "ig_sessionid",
    "ig_cookie",
    "x_cookie",
    "api_key",
    "openrouter_api_key",
    "tavily_key",
    "serpapi_key",
    "exa_key",
})
_PROVIDER_CONTAINERS = frozenset({"providers", "provider_keys", "pineal", "vault"})
_DEV_ENV_NAMES = frozenset({"", "development", "dev", "test", "testing"})


class VaultLockedError(RuntimeError):
    """Kasa kilitliyken dışa çıkma denemesi — fail-closed, gizli değil."""

    code = "VAULT_LOCKED"


def _is_real_key(value: object) -> bool:
    """Uygulanabilir gerçek anahtar mı? (dosya VARLIĞI yetki değildir.)"""
    if value is True:  # oda kasasında "uygulandı" bayrağı
        return True
    if not isinstance(value, str):
        return False
    raw = value.strip()
    if len(raw) < 8:
        return False
    if raw.startswith("<") and raw.endswith(">"):
        return False
    for prefix in _PLACEHOLDER_PREFIXES:
        if raw.startswith(prefix):
            return False
    upper = raw.upper()
    return not any(marker in upper for marker in _PLACEHOLDER_MARKERS)


def _walk_key_material(node: object, *, _in_provider_map: bool = False) -> bool:
    """Sözlük içinde YALNIZ tanınan anahtar alanlarında gerçek malzeme var mı?"""
    if isinstance(node, dict):
        for key, value in node.items():
            k = str(key).lower()
            if k in _KEY_FIELDS:
                if _is_real_key(value):
                    return True
                if isinstance(value, list) and any(
                    isinstance(item, dict) and any(_is_real_key(v) for v in item.values())
                    or _is_real_key(item)
                    for item in value
                ):
                    return True
            elif k in _PROVIDER_CONTAINERS and isinstance(value, dict):
                if _walk_key_material(value, _in_provider_map=True):
                    return True
            elif _in_provider_map:
                if _is_real_key(value):
                    return True
                if isinstance(value, dict) and _walk_key_material(value, _in_provider_map=False):
                    return True
    return False


def _file_vault_open(path: Optional[str] = None) -> bool:
    """Dosya kasası GERÇEK anahtar taşıyorsa açık; okunamazsa dar taraf (kilitli)."""
    from agent_core.utils.vault_path import read_vault_dict

    vault_path = path or os.getenv("PINEAL_VAULT_FILE", default_vault_file())
    data, status = read_vault_dict(vault_path)
    if not status.startswith("ok_"):
        return False
    return _walk_key_material(data)


def mark_vault_egress_authorized() -> None:
    """API sınırı kapıyı açtığında aynı istek görevini işaretler."""
    _auth_ctx.set(True)


@contextmanager
def authorize_vault_egress() -> Iterator[None]:
    """Bloğu kasa-yetkili işaretle (çağıran katmanın görevi)."""
    token = _auth_ctx.set(True)
    try:
        yield
    finally:
        _auth_ctx.reset(token)


def get_vault_status(*, strict: bool = False) -> dict:
    """Kilit kararının TEK okuması (makine-okunur iz ile)."""
    ctx = _auth_ctx.get()
    raw_env = os.getenv("PINEAL_ENV", "").strip().lower()
    production = raw_env not in _DEV_ENV_NAMES
    file_open = _file_vault_open()
    if ctx is not None:
        authorized, source = bool(ctx), "boundary_context"
    elif file_open:
        authorized, source = True, "file_vault"
    elif production:
        authorized, source = False, "production_fail_closed"
    elif strict:
        authorized, source = False, "strict_no_authorization"
    else:
        authorized, source = True, "dev_boundary_deferred"
    return {
        "open": authorized,
        "locked": not authorized,
        "source": source,
        "production": production,
    }


def vault_egress_authorized(purpose: str = "", *, strict: bool = False) -> bool:
    """Kasa açık mı? (egress/OSINT precheck girişi.)"""
    status = get_vault_status(strict=strict)
    logger.debug(
        "VAULT_GATE okundu purpose=%s open=%s source=%s",
        purpose or "-",
        status["open"],
        status["source"],
    )
    return bool(status["open"])


def is_locked(*, strict: bool = False) -> bool:
    """``vault_egress_authorized()``nin tersi (yaprak katman çağrısı kolaylığı)."""
    return not vault_egress_authorized(strict=strict)


def require_open(purpose: str = "", *, strict: bool = False) -> None:
    """Kilitliyse ``VaultLockedError`` fırlat — sessiz devam YOKTUR."""
    status = get_vault_status(strict=strict)
    if status["open"]:
        return
    logger.warning(
        "VAULT_GATE RET: purpose=%s source=%s — dışa çıkış engellendi",
        purpose or "unspecified",
        status["source"],
    )
    raise VaultLockedError(
        f"VAULT_LOCKED purpose={purpose or 'unspecified'} source={status['source']}"
    )
