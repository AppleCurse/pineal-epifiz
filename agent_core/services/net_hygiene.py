"""Ağ hijyeni — hedef GERÇEKTEN dış ağda mı? (SSRF kapısı, fail-closed).

Üç sensör ailesi bu kapıyı paylaşır (kurum taraması · medya indirme · benzeri
dış istekler). Kural tek yerde yaşar; kopyası yasak:

    Hedef adı özel/yerel bir IP'ye çözülüyorsa istek REDDEDİLİR.
    Operatör açıkça istisna verdiyse (ortam değişkeni) geçer.

Ortam değişkeni bilinçli olarak ÇAĞIRANDAN gelir: her aile kendi anahtarını
kullanır (``PINEAL_COMPANY_ALLOW_PRIVATE`` · ``PINEAL_MEDIA_ALLOW_PRIVATE``),
böylece bir ailenin istisnası diğerini sessizce açmaz.
"""

from __future__ import annotations

import ipaddress
import os
import socket

__all__ = ["allow_private", "is_private_host"]

_TRUTHY = frozenset({"1", "true", "yes", "on"})


def allow_private(env_name: str) -> bool:
    """Operatör bu aile için özel adres istisnası verdi mi?"""
    return os.getenv(env_name, "").strip().lower() in _TRUTHY


def _ip_is_non_public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None and _ip_is_non_public(mapped):
        return True
    return (
        (not ip.is_global)
        or ip.is_multicast
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_unspecified
    )


def is_private_host(hostname: str, *, env_name: str) -> bool:
    """Hedef özel/yerel ağa mı çözülüyor?

    Çözülemiyorsa ``False`` döner (kararı ağ katmanı verir; uydurma ret yok).
    """
    if allow_private(env_name):
        return False
    host = (hostname or "").strip().strip("[]").rstrip(".").lower()
    if not host:
        return False
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
        return True
    try:
        literal = ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        literal = None
    if literal is not None:
        return _ip_is_non_public(literal)
    try:
        infos = socket.getaddrinfo(host, None)
    except Exception:
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(str(info[4][0]).split("%", 1)[0])
        except Exception:
            continue
        if _ip_is_non_public(ip):
            return True
    return False
