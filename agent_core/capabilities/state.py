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


def set_runtime_capability_profile(
    profile: str | None, *, exclude_company: bool = True
) -> str:
    """Ayarlar ekranından çalışma zamanı yetenek kipini günceller.

    ``exclude_company=True`` iken henüz tam olmayan kurumsal hedefleme
    (``ENABLE_COMPANY_TARGETING``) çalışma zamanında kapalı tutulur.
    """
    global _RUNTIME_CAPABILITY_PROFILE, _RUNTIME_DISABLED_FLAGS
    if profile is None or str(profile).strip() == "":
        _RUNTIME_CAPABILITY_PROFILE = None
        _RUNTIME_DISABLED_FLAGS = frozenset()
        return "strict"
    cleaned = str(profile).strip().lower()
    if cleaned not in PROFILE_FLAG_MAP:
        raise ValueError(f"unknown_capability_profile:{cleaned}")
    _RUNTIME_CAPABILITY_PROFILE = cleaned
    _RUNTIME_DISABLED_FLAGS = (
        frozenset({"ENABLE_COMPANY_TARGETING"})
        if (exclude_company and cleaned != "corporate_osint")
        else frozenset()
    )
    return cleaned


def get_runtime_capability_profile() -> str | None:
    """Çalışma zamanında Ayarlar üzerinden seçilmiş profili döndürür."""
    return _RUNTIME_CAPABILITY_PROFILE


#: Spine'in bildiği env kapıları — TEK KAYNAK: ``policy.MANAGED_GATE_FLAGS``.
#: (Denetim 2026-10-14 · B1) Liste burada TUTULMAZ, yalnız yeniden ihraç edilir:
#: iki kopya, ses kapılarının "adaptörde var, durumda yok" hâline yol açmıştı.
#: Burada OLMAYAN bir ``ENABLE_*`` anahtarı geliştirici hatasıdır: ``PolicyKernel``
#: onu ``unknown_gate`` ile reddeder ve denetim izinde görünür (sessizce yok sayılmaz).
#:
#: [DENETİM 2026-10-14 · B2] Bu cümlenin ÖNCEDEN yanlış olduğu ölçüldü: çekirdek
#: ``ENABLE_`` dalını bilinmeyen-kapı denetiminden önce işlediği için uydurma bir
#: bayrak bile ``gate_disabled`` dönüyordu. Sıra artık ``policy.py``'de doğru;
#: ``tests/unit/test_capability_spine_faz0.py`` ikisini de kilitler.
_TRUTHY = frozenset({"1", "true", "yes", "on", "enabled"})


def parse_bool(value: str | None, default: bool = False) -> bool:
    """Env değerini bayrağa çevirir; belirsizlikte `default` (dar taraf)."""
    if value is None:
        return default
    return str(value).strip().lower() in _TRUTHY


#: Operatörün AÇIK onayıyla açılabilen kapılar.
#:
#: [2026-10-23 · ÖLÜ KAPI] Bu iki sensörün bayrağı `.env.example`'da `false`
#: geliyordu; `POST /api/scraper/authorize-alternative` ile "çapraz arama"
#: onayı verilse bile kapı KAPALI kalıyordu — yani onay kablosu yalnız
#: `sensor.identity.handle_probe` için işliyordu, Instagram/X derin taraması
#: varsayılan kurulumda hiç koşmuyordu (ölçüm: `policy:gate_disabled`).
#: Bu liste onayın hangi kapıları açtığının TEK kaynağıdır.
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
    if env is None and _RUNTIME_CAPABILITY_PROFILE in PROFILE_FLAG_MAP:
        return str(_RUNTIME_CAPABILITY_PROFILE)
    return "strict"


def flag_enabled(flag: str, env: Mapping[str, str] | None = None) -> bool:
    """Tek bir bayrağın AÇIK olup olmadığı — ``parse_bool`` + profil kurallarıyla.

    Profil kuralları:
      * ``PINEAL_CAPABILITY_PROFILE`` (veya Ayarlar üzerinden seçilen çalışma
        zamanı profili) ilgili bayrak kümesini açar (env'de açıkça ``false``/``0``
        yazılmamışsa).
      * ``CONSENT_ONLY_FLAGS`` (ör. ``ENABLE_CROSS_PLATFORM``) profil tarafından
        HİÇBİR ZAMAN açılmaz — yalnız env'de açık ``true`` ya da görev bazlı
        oda onayı (``with_operator_consent``) açar.
      * Varsayılan (``strict`` veya tanımsız): fail-closed (yalnız env'de açık olanlar).
      * Env'de açıkça yazılmış her değer profili ezer.
    """
    source = os.environ if env is None else env
    raw = source.get(flag)
    if raw is not None and str(raw).strip() != "":
        return parse_bool(raw)
    if env is None and flag in _RUNTIME_DISABLED_FLAGS:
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
