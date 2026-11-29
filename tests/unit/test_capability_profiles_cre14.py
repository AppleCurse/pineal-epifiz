"""Verify CRE-14 capability profiles (strict, local_core, corporate_osint, research_operator)."""

from __future__ import annotations

from agent_core.capabilities.policy import (
    CONSENT_ONLY_FLAGS,
    CORPORATE_OSINT_FLAGS,
    LOCAL_CORE_FLAGS,
    RESEARCH_OPERATOR_FLAGS,
)
from agent_core.capabilities.state import (
    CAPABILITY_PROFILE_ENV,
    PROFILE_FLAG_MAP,
    capability_profile_summary,
    enabled_flags,
    flag_enabled,
)


def test_corporate_osint_profile_enables_only_company_and_web_pipeline():
    env = {CAPABILITY_PROFILE_ENV: "corporate_osint"}
    flags = enabled_flags(env)
    for flag in CORPORATE_OSINT_FLAGS:
        assert flags[flag] is True
    assert flags["ENABLE_MAIGRET"] is False
    assert flags["ENABLE_HOLEHE"] is False
    assert flags["ENABLE_MEDIA_FORENSICS"] is False
    for consent_flag in CONSENT_ONLY_FLAGS:
        assert flags[consent_flag] is False

    summary = capability_profile_summary(env)
    assert summary["profile"] == "corporate_osint"
    assert summary["active_count"] == len(CORPORATE_OSINT_FLAGS)
    assert "research_operator" in summary["available_profiles"]


def test_research_operator_profile_never_opens_consent_or_credential_gates():
    env = {CAPABILITY_PROFILE_ENV: "research_operator"}
    flags = enabled_flags(env)
    for flag in RESEARCH_OPERATOR_FLAGS:
        assert flags[flag] is True
    assert set(LOCAL_CORE_FLAGS).issubset(RESEARCH_OPERATOR_FLAGS)
    for consent_flag in CONSENT_ONLY_FLAGS:
        assert flags[consent_flag] is False
    assert flags["ENABLE_X_SENSOR"] is False
    assert flags["ENABLE_IG_SECONDARY"] is False
    assert flags["ENABLE_INTERPRETER"] is False


def test_explicit_false_overrides_any_profile():
    env = {
        CAPABILITY_PROFILE_ENV: "research_operator",
        "ENABLE_SEARXNG": "false",
        "ENABLE_MAIGRET": "0",
    }
    assert flag_enabled("ENABLE_SEARXNG", env) is False
    assert flag_enabled("ENABLE_MAIGRET", env) is False
    assert flag_enabled("ENABLE_LOCAL_JURY", env) is True
    assert set(PROFILE_FLAG_MAP.keys()) == {"strict", "local_core", "corporate_osint", "research_operator"}
