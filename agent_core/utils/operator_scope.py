"""Operatör kapsam yardımcısı — paylaşımlı hafıza ve önbelleği operatöre göre ayırır.

Tek token'lı (`root`) veya kimlik doğrulaması kapalı (`None`) geliştirme
ortamında boş dize (`""`) döndürerek tüm mevcut dosya yollarını ve karmaları
birebir korur. `PINEAL_OPERATOR_TOKENS` ile tanımlı çoklu operatör ortamında ise
her operatör için güvenli bir ad alanı üretir; böylece bir operatörün kristal
hafızası, değişim geçmişi, kural enjeksiyonu veya yanıt önbelleği başka bir
operatöre dolaylı yoldan sızmaz.
"""

from __future__ import annotations

import re
from typing import Optional

_SAFE_OPERATOR_RE = re.compile(r"[^a-z0-9._-]+")


def normalize_operator_namespace(principal: Optional[str]) -> str:
    """Ham operatör kimliğini dosya/önbellek güvenli ad alanına çevirir."""
    raw = str(principal or "").strip()
    if not raw or raw == "root":
        return ""
    slug = _SAFE_OPERATOR_RE.sub("_", raw.lower()).strip("_")[:64]
    return slug


def active_operator_namespace(explicit: Optional[str] = None) -> str:
    """Etkin istek bağlamındaki operatör ad alanını döndürür (yoksa `""`)."""
    if explicit is not None:
        return normalize_operator_namespace(explicit)
    try:
        from backend.security.principal import current_principal

        return normalize_operator_namespace(current_principal())
    except Exception:
        return ""
