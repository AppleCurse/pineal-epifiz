"""Politika durumunun TEK üretim yeri (Faz A · üretim bağlantısı).

Spine bugüne dek yalnızca testlerden çağrılıyordu: `PolicyState` elle
kuruluyordu. Üretim yolu (backend/api.py → platform_registry) artık durumu
buradan alır. Kural [009]: ikinci bir "env okuyup durum üreten" katman
YARATILMAZ — kapılar `PolicyKernel`'de, durum burada.

[DENETİM 2026-10-14] Kapı ADLARI da tek kaynaktır: `policy.MANAGED_GATE_FLAGS`.
Bu modül onu yalnız yeniden ihraç eder (iki kopya = "adaptörde kapı var,
durumda yok" kusuru; bkz. B1).

Kasıtlı olarak sade tutuldu:
- Hiçbir gizli değer okunmaz, hiçbir anahtar saklanmaz.
- Bilinmeyen/belirsiz değer → dar taraf (vault_locked=True, rate_ok=None).
"""

from __future__ import annotations

import dataclasses
import os
from typing import Any, Mapping

from agent_core.capabilities.policy import (
    CONSENT_ONLY_FLAGS,
    CORPORATE_OSINT_FLAGS,
    EXTERNAL_KEYED_FLAGS,
    LOCAL_CORE_FLAGS,
    MANAGED_GATE_FLAGS,
    RESEARCH_OPERATOR_FLAGS,
    PolicyState,
)

__all__ = [
    "CAPABILITY_PROFILE_ENV",
    "CONSENT_GATED_FLAGS",
    "CONSENT_ONLY_FLAGS",
    "CORPORATE_OSINT_FLAGS",
    "EXTERNAL_KEYED_FLAGS",
    "LOCAL_CORE_FLAGS",
    "MANAGED_GATE_FLAGS",
    "PROFILE_FLAG_MAP",
    "RESEARCH_OPERATOR_FLAGS",
    "capability_profile_summary",
    "enabled_flags",
    "flag_enabled",
    "get_runtime_capability_profile",
    "parse_bool",
    "policy_state",
    "set_runtime_capability_profile",
    "with_operator_consent",
]

CAPABILITY_PROFILE_ENV = "PINEAL_CAPABILITY_PROFILE"
PROFILE_FLAG_MAP: dict[str, frozenset[str]] = {
    "strict": frozenset(),
    "local_core": frozenset(LOCAL_CORE_FLAGS),
    "corporate_osint": frozenset(CORPORATE_OSINT_FLAGS),
    "research_operator": frozenset(RESEARCH_OPERATOR_FLAGS),
}

_RUNTIME_CAPABILITY_PROFILE: str | None = None
_RUNTIME_DISABLED_FLAGS: frozenset[str] = frozenset()
_OPERATOR_PROFILES: dict[str, tuple[str | None, frozenset[str]]] = {}


def _operator_ns() -> str:
    from agent_core.utils.operator_scope import active_operator_namespace

    return active_operator_namespace()


def set_runtime_capability_profile(
    profile: str | None, *, exclude_company: bool = True
) -> str:
    """Ayarlar ekranından çalışma zamanı yetenek kipini günceller (operatör-izole)."""
    global _RUNTIME_CAPABILITY_PROFILE, _RUNTIME_DISABLED_FLAGS
    ns = _operator_ns()
    if profile is None or str(profile).strip() == "":
        if ns:
            _OPERATOR_PROFILES.pop(ns, None)
        else:
            _RUNTIME_CAPABILITY_PROFILE = None
            _RUNTIME_DISABLED_FLAGS = frozenset()
        return "strict"
    cleaned = str(profile).strip().lower()
    if cleaned not in PROFILE_FLAG_MAP:
        raise ValueError(f"unknown_capability_profile:{cleaned}")
    disabled = (
        frozenset({"ENABLE_COMPANY_TARGETING"})
        if (exclude_company and cleaned != "corporate_osint")
        else frozenset()
    )
    if ns:
        _OPERATOR_PROFILES[ns] = (cleaned, disabled)
    else:
        _RUNTIME_CAPABILITY_PROFILE = cleaned
        _RUNTIME_DISABLED_FLAGS = disabled
    return cleaned


def get_runtime_capability_profile() -> str | None:
    """Çalışma zamanında Ayarlar üzerinden seçilmiş profili döndürür."""
    ns = _operator_ns()
    if ns and ns in _OPERATOR_PROFILES:
        return _OPERATOR_PROFILES[ns][0]
    return _RUNTIME_CAPABILITY_PROFILE


def _active_disabled_flags() -> frozenset[str]:
    ns = _operator_ns()
    if ns and ns in _OPERATOR_PROFILES:
        return _OPERATOR_PROFILES[ns][1]
    return _RUNTIME_DISABLED_FLAGS


#: Spine'in bildiği env kapıları — TEK KAYNAK: ``policy.MANAGED_GATE_FLAGS``.
_TRUTHY = frozenset({"1", "true", "yes", "on", "enabled"})


def parse_bool(value: str | None, default: bool = False) -> bool:
    """Env değerini bayrağa çevirir; belirsizlikte `default` (dar taraf)."""
    if value is None:
        return default
    return str(value).strip().lower() in _TRUTHY


CONSENT_GATED_FLAGS: tuple[str, ...] = (
    "ENABLE_CROSS_PLATFORM",
    "ENABLE_X_SENSOR",
    "ENABLE_IG_SECONDARY",
)


def _effective_profile_name(env: Mapping[str, str] | None) -> str:
    source = os.environ if env is None else env
    raw = str(source.get(CAPABILITY_PROFILE_ENV, "") or "").strip().lower()
    if raw:
        return raw if raw in PROFILE_FLAG_MAP else "strict"
    active = get_runtime_capability_profile() if env is None else None
    if env is None and active in PROFILE_FLAG_MAP:
        return str(active)
    return "strict"


def flag_enabled(flag: str, env: Mapping[str, str] | None = None) -> bool:
    """Tek bir bayrağın AÇIK olup olmadığı — ``parse_bool`` + profil kurallarıyla."""
    source = os.environ if env is None else env
    raw = source.get(flag)
    if raw is not None and str(raw).strip() != "":
        return parse_bool(raw)
    if env is None and flag in _active_disabled_flags():
        return False
    profile = _effective_profile_name(env)
    return flag in PROFILE_FLAG_MAP.get(profile, frozenset())


def enabled_flags(env: Mapping[str, str] | None = None) -> dict[str, bool]:
    """Yönetilen tüm kapıların anlık durumu.

    Varsayılan profil ``strict`` (fail-closed): yeni bir yetenek operatör
    açmadan koşmaz. ``PINEAL_CAPABILITY_PROFILE=local_core`` seçildiğinde
    tüm ``LOCAL_CORE_FLAGS`` tek şalterle açılır; açıkça ``false`` yazılanlar
    yine kapalı kalır.
    """
    return {flag: flag_enabled(flag, env) for flag in MANAGED_GATE_FLAGS}


def capability_profile_summary(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """17 yönetilen ENABLE_* bayrağını profil özetinde özetler (local_core / external_keyed / consent_only)."""
    flags = enabled_flags(env)
    profile = _effective_profile_name(env)
    local_core = {f: flags[f] for f in LOCAL_CORE_FLAGS}
    external_keyed = {f: flags[f] for f in EXTERNAL_KEYED_FLAGS}
    consent_only = {f: flags[f] for f in CONSENT_ONLY_FLAGS}
    return {
        "profile": profile,
        "available_profiles": tuple(PROFILE_FLAG_MAP.keys()),
        "profile_env": CAPABILITY_PROFILE_ENV,
        "local_core": {
            "label": "Anahtarsız / Yerel Çekirdek (kasa açılınca dış ağa / egress çıkar)",
            "egress_warning": (
                "Anahtarsız ≠ ağsız: kasa kilitliyken dış çıkış olmaz, ancak kasa "
                "açıldığında bu modüller dış ağa (egress) istek atar. Kapalı tutmak için "
                "PINEAL_CAPABILITY_PROFILE=strict kullanın."
            ),
            "active_count": sum(1 for v in local_core.values() if v),
            "total_count": len(local_core),
            "flags": local_core,
        },
        "external_keyed": {
            "label": "Hesap / Harici Servis / Yerel Model",
            "active_count": sum(1 for v in external_keyed.values() if v),
            "total_count": len(external_keyed),
            "flags": external_keyed,
        },
        "consent_only": {
            "label": "Yalnız Açık Operatör Onayı (profille AÇILAMAZ)",
            "active_count": sum(1 for v in consent_only.values() if v),
            "total_count": len(consent_only),
            "flags": consent_only,
        },
        "active_count": sum(1 for v in flags.values() if v),
        "total_count": len(flags),
    }


def with_operator_consent(
    state: PolicyState,
    authorized: bool,
    env: Mapping[str, str] | None = None,
) -> PolicyState:
    """Operatör onayı verildiyse onaya bağlı kapıları açar.

    Sözleşme (dar taraf korunur):
      * ``authorized=False`` → durum DEĞİŞMEZ (onay yoksa hiçbir kapı açılmaz).
      * Kapı env'de AÇIKÇA ``false`` yazılmışsa → yine DEĞİŞMEZ; operatörün
        elle kapattığı bir kapıyı oda onayı ezemez.
      * Env'de hiç yazılmamış (ya da ``true``) → o görev için açılır.
    """
    if not authorized:
        return state
    source = os.environ if env is None else env
    flags = dict(state.enabled_flags)
    for flag in CONSENT_GATED_FLAGS:
        raw = str(source.get(flag, "") or "").strip()
        if raw and not parse_bool(raw):
            continue  # açıkça kapatılmış — onay ezmez
        flags[flag] = True
    return dataclasses.replace(state, enabled_flags=flags)


def policy_state(
    *,
    vault_locked: bool = False,
    rate_ok: bool | None = None,
    budget_usd: float | None = None,
    spent_usd: float = 0.0,
    minor_case: Any | None = None,
    subject_consent: bool | None = None,
    env: Mapping[str, str] | None = None,
) -> PolicyState:
    """Üretim çağrıları için standart `PolicyState`.

    `vault_locked` çağıran taraf verir (kasa interlock'unun tek sahibi
    `backend/api.py::_check_vault_interlock`). `rate_ok=None` bilinçlidir:
    hız durumu BİLİNMİYORSA "rate" kapısı ret verir (fail-closed).

    [KVKK · 2026-11-23] `subject_consent` aynı disiplindedir: varsayılan
    `None` = beyan yok = ``consent`` kapısı RET. Kişisel veri işleyen
    yetenekleri çağıran kod, rızayı AÇIKÇA beyan etmelidir; etmeyen
    çağrı "unutuldu" yüzünden sessizce geçemez.
    """
    return PolicyState(
        vault_locked=bool(vault_locked),
        spent_usd=float(spent_usd or 0.0),
        budget_usd=budget_usd,
        rate_ok=rate_ok,
        enabled_flags=enabled_flags(env),
        minor_case=minor_case,
        subject_consent=subject_consent,
    )
