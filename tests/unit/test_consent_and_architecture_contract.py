"""[CRE-6 · SÖZLEŞME KİLİDİ] Tüzük/mimari belgeleri ile kod kapılarının uyumu.

Bu modül giriş ve anayasa belgelerindeki (`ARCHITECTURE.md`, `docs/PINEAL_TUZUK.md`,
`README.md`, `README_TECHNICAL.md`) güvenlik, rıza ve arayüz iddialarını canlı
koda karşı kilitler:

  1. `PolicyKernel.KNOWN_GATES` gerçekten `{vault, consent, budget, rate}` kümesidir
     ve `consent` kapısı `subject_consent=None/False` durumunda fail-closed reddeder.
  2. Bireysel hedef giriş uçları (`backend/api.py`, `backend/routes/brain_hub.py`,
     `backend/routes/commander.py`) `subject_consent` denetimi taşır.
  3. Temel belgelerde geçmişte kalmış çelişkili ifadeler ("hedef rıza kapısı YOKTUR",
     "yapay engeller çıkarmaz", "Python backend'e **hiç bağlanmaz.**",
     `AtlasPortal.svelte`) yeniden beliremez.
  4. `README.md` ve `ARCHITECTURE.md` içinde adıyla anılan her `.svelte` bileşeni
     `frontend/src/` altında gerçekten var olmak zorundadır (404 bileşen yasağı).
"""

from __future__ import annotations

import re
from pathlib import Path

from agent_core.capabilities.policy import BUILTIN_GATES, PolicyKernel, PolicyState

REPO_ROOT = Path(__file__).resolve().parents[2]
ARCHITECTURE = REPO_ROOT / "ARCHITECTURE.md"
TUZUK = REPO_ROOT / "docs" / "PINEAL_TUZUK.md"
README = REPO_ROOT / "README.md"
README_TECHNICAL = REPO_ROOT / "README_TECHNICAL.md"


def test_policy_kernel_enforces_consent_fail_closed():
    """`consent` yerleşik kapıdır; `None` ve `False` durumları fail-closed reddedilir."""
    assert BUILTIN_GATES == frozenset({"vault", "consent", "budget", "rate"})
    kernel = PolicyKernel()

    missing_decl = kernel.evaluate(
        {"vault", "consent"},
        PolicyState(vault_locked=False, subject_consent=None),
    )
    assert not missing_decl.allowed
    assert (missing_decl.gate, missing_decl.reason) == (
        "consent",
        "consent_not_declared",
    )

    denied_decl = kernel.evaluate(
        {"vault", "consent"},
        PolicyState(vault_locked=False, subject_consent=False),
    )
    assert not denied_decl.allowed
    assert (denied_decl.gate, denied_decl.reason) == ("consent", "consent_missing")

    allowed_decl = kernel.evaluate(
        {"vault", "consent"},
        PolicyState(vault_locked=False, subject_consent=True),
    )
    assert allowed_decl.allowed


def test_http_initiation_routes_carry_subject_consent_gates():
    """Üç bireysel tarama giriş ucu da `subject_consent` kontrolü taşımalı."""
    api_src = (REPO_ROOT / "backend" / "routes" / "mission_runner.py").read_text(encoding="utf-8")
    brain_src = (REPO_ROOT / "backend" / "routes" / "brain_hub.py").read_text(
        encoding="utf-8"
    )
    commander_src = (REPO_ROOT / "backend" / "routes" / "commander.py").read_text(
        encoding="utf-8"
    )

    assert "_require_subject_consent(req.subject_consent" in api_src
    assert "payload.subject_consent is not True" in brain_src
    assert "if not payload.subject_consent:" in commander_src


def test_entry_documents_align_with_consent_minor_and_mobile_coach_reality():
    """Tüzük, mimari ve teknik kılavuz kod kapılarıyla çelişen eski iddiaları taşımaz."""
    arch = ARCHITECTURE.read_text(encoding="utf-8")
    tuzuk = TUZUK.read_text(encoding="utf-8")
    readme = README.read_text(encoding="utf-8")
    technical = README_TECHNICAL.read_text(encoding="utf-8")

    forbidden = (
        "hedef rıza kapısı YOKTUR",
        "yapay engeller çıkarmaz",
        "AtlasPortal.svelte",
        "Python backend'e **hiç bağlanmaz.**",
        "zorunlu güvenlik kapısına sahip değildir",
    )
    for doc_name, content in (
        ("ARCHITECTURE.md", arch),
        ("docs/PINEAL_TUZUK.md", tuzuk),
        ("README.md", readme),
        ("README_TECHNICAL.md", technical),
    ):
        for phrase in forbidden:
            assert phrase not in content, f"{doc_name} eski çelişkili ifadeyi taşıyor: {phrase!r}"

    for doc_name, content in (
        ("ARCHITECTURE.md", arch),
        ("docs/PINEAL_TUZUK.md", tuzuk),
        ("README_TECHNICAL.md", technical),
    ):
        assert "subject_consent" in content, f"{doc_name} subject_consent kapısını anmıyor"
        assert "MinorGate" in content or "minor_gate.py" in content, (
            f"{doc_name} çocuk koruma kapısını anmıyor"
        )

    # Android istemcisinin gerçek `/api/mobile/coach` köprüsü belgelenmiş olmalı.
    kotlin_bridge = (
        REPO_ROOT
        / "android/app/src/main/java/com/aistudio/pineal/heretic/engine/backend/PinealBackendClient.kt"
    )
    assert kotlin_bridge.is_file()
    assert "api/mobile/coach" in kotlin_bridge.read_text(encoding="utf-8")
    assert "/api/mobile/coach" in arch


def test_every_svelte_component_named_in_readme_and_architecture_exists():
    """Giriş belgelerinde adıyla geçen her `.svelte` bileşeni diskte gerçekten var olmalı."""
    existing = {p.name for p in (REPO_ROOT / "frontend" / "src").rglob("*.svelte")}
    assert existing, "frontend/src altında hiç .svelte dosyası bulunamadı"

    pattern = re.compile(r"\b([A-Za-z0-9_]+\.svelte)\b")
    for doc_path in (README, ARCHITECTURE):
        text = doc_path.read_text(encoding="utf-8")
        mentioned = sorted(set(pattern.findall(text)))
        missing = [name for name in mentioned if name not in existing]
        assert not missing, (
            f"{doc_path.name} var olmayan Svelte bileşenlerini belgeliyor: {missing}"
        )
