"""Bütüncül tek-akış birleştirme testleri (Adım 1–5 uçtan uca doğrulama).

Kilitlenen 3 gerçek kullanım senaryosu + üslup dürüstlüğü:
  1. Senaryo 1 (Ayarlardan Tam Araştırma Kipi + 3 Bölümlü Rapor):
     Varsayılan sıkı kipte 4 hazır yetenek varken, ``POST /api/vault`` ile
     ``capability_profile='research_operator'`` seçildiğinde hazır bireysel/medya/rapor
     yetenekleri açılır, kurumsal hedefleme (``ENABLE_COMPANY_TARGETING``) kapalı kalır,
     ve mühürlü rapor ``1. Ne biliyoruz? · 2. Hangi kanıtla biliyoruz? · 3. Hangi adımı atabiliriz?``
     yapısıyla üretilir.
  2. Senaryo 2 (Onaylı Çapraz Kaynak Geçişi + Oda Yalıtımı):
     Operatör ``allow_cross_platform_fallback=True`` seçtiğinde ``/api/target/preflight``
     açık kaynak / kullanıcı adı aramasını uygun bulur; onay vermemiş başka bir oda
     kapalı kalmaya devam eder.
  3. Senaryo 3 (Aynı Hedefe İki Farklı Zamanda Tekrar Bakma — Boylamsal Hafıza + Değişim Özeti):
     Birinci taramadaki geçmiş paylaşımlar ``CanonicalMemory`` üzerinden ikinci
     taramanın ``Yaşam Kırılması`` analizine kronolojik olarak birleşir (mevcut profil
     sayısını şişirmeden), ``TaskStatus.changes`` önceki taramayla farkı hesaplar ve
     başka operatörün odasına sızmaz.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from agent_core.capabilities import bootstrap
from agent_core.capabilities.policy import PolicyKernel
from agent_core.capabilities.state import (
    flag_enabled,
    policy_state,
    set_runtime_capability_profile,
)
from agent_core.lifecycle.pipeline import analyze_life_rupture
from agent_core.services import report_factory as rf
from agent_core.services.canonical_memory import CanonicalMemory
from agent_core.task_executor import PinealExecutor, TaskStatus


@pytest.fixture(autouse=True)
def _reset_runtime_profile(monkeypatch):
    monkeypatch.delenv("PINEAL_CAPABILITY_PROFILE", raising=False)
    monkeypatch.delenv("ENABLE_COMPANY_TARGETING", raising=False)
    monkeypatch.delenv("ENABLE_REPORT_FACTORY", raising=False)
    monkeypatch.delenv("ENABLE_CROSS_PLATFORM", raising=False)
    set_runtime_capability_profile(None)
    yield
    set_runtime_capability_profile(None)


def test_scenario_1_settings_profile_unlock_and_three_section_report(tmp_path):
    """Senaryo 1: Ayarlar kipi hazır araçları açar, kurumsal hedefi kapalı tutar ve 3 bölümlü rapor üretir."""
    from backend.api import app

    reg = bootstrap()
    kernel = PolicyKernel()

    strict_state = policy_state(vault_locked=False, subject_consent=True, rate_ok=True)
    strict_ready = [
        r["id"]
        for r in reg.status(strict_state, kernel=kernel)
        if r["available"] and r["policy_allowed"]
    ]
    assert len(strict_ready) == 4

    with TestClient(app) as client:
        res = client.post(
            "/api/vault",
            json={
                "client_id": "senaryo1_oda",
                "capability_profile": "research_operator",
            },
        )
        assert res.status_code == 200

        routing = client.get("/api/llm/routing", params={"client_id": "senaryo1_oda"}).json()
        assert routing["capability_profile"] == "research_operator"

    # Kurumsal hedefleme açıkça kapalı kalmalı
    assert flag_enabled("ENABLE_COMPANY_TARGETING") is False
    assert flag_enabled("ENABLE_REPORT_FACTORY") is True
    assert flag_enabled("ENABLE_MAIGRET") is True
    assert flag_enabled("ENABLE_MEDIA_FORENSICS") is True
    assert flag_enabled("ENABLE_LOCAL_TTS") is True

    unlocked_state = policy_state(vault_locked=False, subject_consent=True, rate_ok=True)
    unlocked_ready = [
        r["id"]
        for r in reg.status(unlocked_state, kernel=kernel)
        if r["available"] and r["policy_allowed"]
    ]
    assert len(unlocked_ready) >= 10
    assert len(unlocked_ready) > len(strict_ready)
    assert "renderer.report.pdf" in unlocked_ready
    assert "sensor.identity.maigret" in unlocked_ready
    assert "sensor.company.seo" not in unlocked_ready

    # 3 bölümlü mühürlü rapor doğrulaması
    evidence = [
        {
            "evidence_id": "ev_" + "1" * 20,
            "epistemic_type": "observation",
            "source_engine": "socid",
            "content": "Açık profilde biyografi ve 12 paylaşım doğrulandı.",
            "provenance_refs": ["https://instagram.com/ornek_kisi"],
            "observed_at": "2026-03-10T12:00:00Z",
        },
        {
            "evidence_id": "ev_" + "2" * 20,
            "epistemic_type": "inference",
            "source_engine": "pineal_7pillar",
            "content": "Akşam saatlerinde düzenli paylaşım ritmi görülüyor.",
            "provenance_refs": ["https://instagram.com/ornek_kisi"],
        },
    ]
    pkg = rf.build_report(
        evidence,
        title="Bütüncül Karar Raporu",
        subject="ornek_kisi",
        formats=("markdown", "pdf"),
        out_dir=tmp_path / "rapor",
    )
    assert pkg.available is True
    md_text = Path(pkg.artifact("markdown").path).read_text(encoding="utf-8")
    assert "## 1. Ne biliyoruz?" in md_text
    assert "## 2. Hangi kanıtla biliyoruz?" in md_text
    assert "## 3. Hangi adımı atabiliriz?" in md_text
    assert "## Kanıt çizelgesi" in md_text
    assert Path(pkg.artifact("pdf").path).stat().st_size > 400


def test_scenario_2_consented_cross_platform_fallback_is_room_isolated():
    """Senaryo 2: Operatör açık kaynak geçişini açtığında yalnız kendi odasında devreye girer."""
    from backend.api import app

    with TestClient(app) as client:
        # Kasa gerçek biçimli anahtarla açılır + çapraz açık kaynak geçişi onaylanır
        r_vault = client.post(
            "/api/vault",
            json={
                "client_id": "oda_izinli",
                "api_key": "sk-or-v1-" + "a9b8c7d6" * 6,
                "allow_cross_platform_fallback": True,
            },
        )
        assert r_vault.status_code == 200

        pre_allowed = client.post(
            "/api/target/preflight",
            json={"client_id": "oda_izinli", "url": "https://github.com/ornek_kullanici"},
        ).json()
        assert pre_allowed["cross_platform_enabled"] is True

        # Başka bir odada onay verilmediği için kapalı kalır
        pre_other = client.post(
            "/api/target/preflight",
            json={"client_id": "oda_izinsiz", "url": "https://github.com/ornek_kullanici"},
        ).json()
        assert pre_other["cross_platform_enabled"] is False


@pytest.mark.asyncio
async def test_scenario_3_longitudinal_rescan_merges_history_and_tracks_changes(tmp_path, monkeypatch):
    """Senaryo 3: Aynı hedef iki ayrı zamanda tarandığında geçmiş paylaşımlar Yaşam Kırılması'na birleşir ve fark hesaplanır."""
    monkeypatch.setenv("PINEAL_TASK_OWNERS_DB", str(tmp_path / "task_owners.db"))
    mem_a = CanonicalMemory(storage_path=str(tmp_path / "op_a"))
    exec_a = PinealExecutor()
    exec_a.memory = mem_a

    # 1. Tarama (Ocak - Şubat dönemi: sakin, uzun ve gündüz paylaşımları)
    profile_t1 = {
        "username": "ada_uzun_vade",
        "platform": "instagram",
        "posts": [
            f"Sabah yürüyüşü, kitap notları ve dingin kahve saati paylaşımı #{i}"
            for i in range(1, 7)
        ],
        "post_times": [
            "2026-01-05T09:15:00Z",
            "2026-01-12T09:30:00Z",
            "2026-01-19T10:00:00Z",
            "2026-01-26T09:45:00Z",
            "2026-02-02T09:20:00Z",
            "2026-02-09T10:10:00Z",
        ],
    }
    exec_a._current_target_profile = profile_t1
    status_1 = TaskStatus(
        task_id="scan_t1",
        evidence_chain=[
            {
                "agent": "socid",
                "epistemic_type": "observation",
                "content": "Ocak-Şubat döneminde 6 sabah paylaşımı doğrulandı.",
            }
        ],
    )
    await exec_a._merge_task_memory("scan_t1", status_1)
    assert status_1.changes is not None
    assert status_1.changes["available"] is False
    assert status_1.changes["reason"] == "no_baseline"

    # 2. Tarama (Mayıs - Haziran dönemi: gece yarısı kısa ve kopuk paylaşımlar)
    profile_t2 = {
        "username": "ada_uzun_vade",
        "platform": "instagram",
        "posts": [
            "uyku yok.",
            "yine gece.",
            "bitti.",
            "sessizlik.",
            "gece 03.",
            "kapanış.",
        ],
        "post_times": [
            "2026-08-02T03:10:00Z",
            "2026-08-09T03:25:00Z",
            "2026-08-16T02:55:00Z",
            "2026-08-23T03:40:00Z",
            "2026-08-30T03:15:00Z",
            "2026-09-06T03:05:00Z",
        ],
    }
    merged_profile = exec_a._build_longitudinal_profile("scan_t2", profile_t2)
    # Mevcut profil şişirilmez (6 kalır), birleşik kopya ise 12 zaman noktasını taşır
    assert len(profile_t2["posts"]) == 6
    assert len(merged_profile["posts"]) == 12
    assert merged_profile["_historical_merged_post_count"] == 6

    single_window_report = analyze_life_rupture(profile_t2, subject_id="scan_t2_single")
    longitudinal_report = analyze_life_rupture(merged_profile, subject_id="scan_t2_merged")
    assert single_window_report.machine_note == "target_window_empty"
    assert longitudinal_report.machine_note != "target_window_empty"
    assert longitudinal_report.diagnostics["aligned_post_count"] == 12
    assert longitudinal_report.evidence_entry_count > single_window_report.evidence_entry_count

    exec_a._current_target_profile = profile_t2
    status_2 = TaskStatus(
        task_id="scan_t2",
        evidence_chain=[
            {
                "agent": "socid",
                "epistemic_type": "observation",
                "content": "Ağustos-Eylül döneminde gece 03:00 kuşağında 6 kısa paylaşım görüldü.",
            },
            {
                "agent": "osint_investigator",
                "epistemic_type": "observation",
                "content": "Yeni açık kaynak GitHub profili tespit edildi.",
            },
        ],
    )
    await exec_a._merge_task_memory("scan_t2", status_2)
    assert status_2.changes is not None
    assert status_2.changes["available"] is True
    assert status_2.changes["before_task_id"] == "scan_t1"
    assert len(status_2.changes["added"]) >= 1
    assert len(status_2.changes["changed"]) >= 1

    # /api/tasks/{task_id}/changes uç noktası sahiplik kontrolü uygular
    from backend.api import app, get_room
    from backend.security.task_ownership import record_owner

    record_owner("scan_t2", "token_owner_a")
    with TestClient(app) as client:
        get_room("yabanci_oda")["_owner"] = "token_owner_b"
        r_forbid = client.get("/api/tasks/scan_t2/changes", params={"client_id": "yabanci_oda"})
        assert r_forbid.status_code == 403

    # Operatör B aynı kullanıcı adına baktığında Operatör A'nın geçmişini GÖREMEZ
    mem_b = CanonicalMemory(storage_path=str(tmp_path / "op_b"))
    exec_b = PinealExecutor()
    exec_b.memory = mem_b
    isolated_profile = exec_b._build_longitudinal_profile("scan_op_b", profile_t2)
    assert len(isolated_profile["posts"]) == 6
    assert "_historical_merged_post_count" not in isolated_profile


@pytest.mark.asyncio
async def test_step4_authentic_vector_prompt_is_sober_and_non_clinical(tmp_path):
    """Adım 4: İç prompt klinik travma uydurmaz, JSON alan sözleşmesini korur."""
    executor = PinealExecutor()
    executor.memory = CanonicalMemory(storage_path=str(tmp_path / "mem"))
    captured_prompts: list[str] = []

    class _StubVec:
        depth = 0.65
        energy = 0.45
        achilles_heel = "Doğrudan eleştiride savunmaya geçme eğilimi"
        core_wound = "Paylaşımlarda tekrarlayan onay beklentisi teması"
        dark_detail = "Sakin söylem ile gece yoğun paylaşım arasındaki fark"

    async def _fake_query_json(prompt, schema, **kwargs):
        captured_prompts.append(prompt)
        return _StubVec()

    executor.llm_gateway.query_json = AsyncMock(side_effect=_fake_query_json)
    out = await executor._calculate_authentic_vector({"posts": ["Merhaba dünya"]})
    assert out == {
        "depth": 0.65,
        "energy": 0.45,
        "achilles_heel": "Doğrudan eleştiride savunmaya geçme eğilimi",
        "core_wound": "Paylaşımlarda tekrarlayan onay beklentisi teması",
        "dark_detail": "Sakin söylem ile gece yoğun paylaşım arasındaki fark",
    }
    assert len(captured_prompts) == 1
    sent = captured_prompts[0]
    assert "ASLA KİBAR OLMA" not in sent
    assert "çocukluk yarasını tanımla" not in sent
    assert "tek bir darbeyle yıkılacağı" not in sent
    assert "Klinik psikolojik teşhis" in sent
