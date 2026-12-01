"""6 Adımlı Dürüstlük, Epistemik Etiketleme ve Rıza/TTL Bütünleştirme Testleri.

Kilitlenen sözleşmeler:
  1. CRE-21 (Adım 1): `/api/aspasia/command` üzerinden profil incelemesi başlatmak
     `subject_consent=True` olmadan 423 CONSENT_REQUIRED ile reddedilir; durum
     sorguları engellenmez; onaylı komut rıza defterine yazılır.
  2. CRE-20 (Adım 2): `LILITH_SYSTEM_PROMPT` sahte beyin bölgesi / nöron ateşlemesi
     iddiası taşımaz; geriye dönük `NeuroMetrics` şeması korunur.
  3. CRE-17 (Adım 3): `KeyEngine` aktif motor oranını `güven=` olarak değil
     `kapsam=N/6 motor aktif` olarak raporlar; `report_factory.render_markdown`
     her kanıtı `[GÖZLEM]`, `[ÖLÇÜM]`, `[YORUM]` veya `[EKSİK]` ile etiketler.
  4. CRE-16 (Adım 4): Bireysel görevlerde `memory/ledger/consent-records.jsonl`
     ham kişisel URL sızdırmadan SHA-256 özetli denetim kaydı yazar;
     `CanonicalMemory.purge_expired` süresi dolan görev dosyalarını temizler;
     `cross_profiler` eşleşmeleri `"Aday Eşleşme (Olasılıklı)"` olarak mühürlenir.
  5. CRE-19 (Adım 6): `/api/media/analyze` teknik kare ölçümlerini
     `measurement_layer="technical_measurement"` sınırı ile döndürür.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from agent_core.agents.lilith_growth import LILITH_SYSTEM_PROMPT, NeuroMetrics
from agent_core.aspasia.interface import AspasiaIntent
from agent_core.capabilities.base import make_evidence
from agent_core.domain.pillar_models import EvidenceStatus
from agent_core.domain.pillar_wave2_models import (
    FrequencyReport,
    GravityReport,
    PulseReport,
    SeismosReport,
    StrataReport,
    VoidReport,
)
from agent_core.engines.key_engine import KeyEngine
from agent_core.services.canonical_memory import CanonicalMemory
from agent_core.services.consent_ledger import hash_subject, read_consent_entries
from agent_core.services.cross_profiler import correlate_profiles
from agent_core.services.evidence_timeline import build_evidence_timeline
from agent_core.services.report_factory import render_markdown
from backend import api as backend_api


def test_aspasia_command_requires_consent_for_profile_launch_and_logs_ledger(tmp_path, monkeypatch):
    """Adım 1 & 4: Aspasia doğal dil komutu rıza olmadan görev başlatamaz; rızayla deftere yazar."""
    ledger_file = tmp_path / "ledger" / "consent-records.jsonl"
    monkeypatch.setenv("PINEAL_CONSENT_LEDGER_PATH", str(ledger_file))
    monkeypatch.setattr(backend_api, "VAULT_FILE", str(tmp_path / "vault.json"))

    async def _noop_mission(req, task_id=None):
        return None

    monkeypatch.setattr(backend_api, "run_mission", _noop_mission)

    client = TestClient(backend_api.app)
    room_id = "consent_gate_room"
    client.post(
        "/api/vault",
        json={
            "client_id": room_id,
            "api_key": "sk-or-v1-9f8e7d6c5b4a3210fedcba9876543210",
            "retention_days": 14,
        },
    )
    client.post("/api/vault/unlock", json={"client_id": room_id})

    room = backend_api.get_room(room_id)

    async def _fake_query_json_chain(**kwargs):
        prompt = kwargs.get("prompt", "")
        if "instagram.com/mimar_ada" in prompt:
            return AspasiaIntent(
                intent="run_profile_analysis",
                target_url="https://www.instagram.com/mimar_ada/",
                rationale="kullanıcı inceleme istedi",
                goals=["profile_analysis"],
            )
        return AspasiaIntent(intent="explain_status", rationale="durum sorusu", goals=[])

    monkeypatch.setattr(room["executor"].llm_gateway, "query_json_chain", _fake_query_json_chain)

    # 1) Salt-okunur durum sorusu rıza olmadan çalışmaya devam eder
    status_res = client.post(
        "/api/aspasia/command",
        json={"client_id": room_id, "user_message": "Sistemin genel durumu nedir?"},
    )
    assert status_res.status_code == 200
    assert status_res.json()["intent"] == "explain_status"

    # 2) Profil inceleme komutu rıza olmadan 423 CONSENT_REQUIRED ile reddedilir
    denied = client.post(
        "/api/aspasia/command",
        json={
            "client_id": room_id,
            "user_message": "https://www.instagram.com/mimar_ada/ profilini incele",
            "subject_consent": False,
        },
    )
    assert denied.status_code == 423
    assert denied.json()["error"]["code"] == "CONSENT_REQUIRED"

    # Doğrudan iç dispatch fonksiyonu da savunma derinliğiyle reddeder
    assert (
        backend_api._aspasia_command_dispatch(
            {"client_id": room_id, "target_url": "https://www.instagram.com/mimar_ada/", "goals": []}
        )
        is None
    )

    # 3) Rıza verildiğinde görev başlar ve denetim defterine ham URL sızdırmadan yazılır
    accepted = client.post(
        "/api/aspasia/command",
        json={
            "client_id": room_id,
            "user_message": "https://www.instagram.com/mimar_ada/ profilini incele",
            "subject_consent": True,
            "purpose": "iletisim_hazirligi",
        },
    )
    assert accepted.status_code == 200, accepted.text
    body = accepted.json()
    assert body["accepted"] is True
    assert body["task_id"]

    entries = read_consent_entries()
    assert len(entries) == 1
    rec = entries[0]
    assert rec["task_id"] == body["task_id"]
    assert rec["consent_declared"] is True
    assert rec["purpose"] == "iletisim_hazirligi"
    assert rec["retention_days"] == 14
    assert rec["channel"] == "aspasia_command"
    assert rec["subject_sha256"] == hash_subject("https://www.instagram.com/mimar_ada/")
    raw_ledger_text = ledger_file.read_text(encoding="utf-8")
    assert "mimar_ada" not in raw_ledger_text


def test_canonical_memory_retention_ttl_purges_only_expired_tasks(tmp_path):
    """Adım 4: Saklama süresi (TTL) dolan görev kayıtları silinir; taze kayıtlar ve learnings.json korunur."""
    mem = CanonicalMemory(storage_path=str(tmp_path))
    now = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
    old_ts = (now - timedelta(days=45)).isoformat()
    fresh_ts = (now - timedelta(days=5)).isoformat()

    (tmp_path / "op_expired_1.json").write_text(
        json.dumps({"task_id": "op_expired_1", "last_updated": old_ts, "evidence": []}),
        encoding="utf-8",
    )
    (tmp_path / "op_fresh_1.json").write_text(
        json.dumps({"task_id": "op_fresh_1", "last_updated": fresh_ts, "evidence": []}),
        encoding="utf-8",
    )
    (tmp_path / "learnings.json").write_text(json.dumps([{"fact": "korunmali"}]), encoding="utf-8")

    purged = mem.purge_expired(retention_days=30, now=now)
    assert purged == ["op_expired_1"]
    assert not (tmp_path / "op_expired_1.json").exists()
    assert (tmp_path / "op_fresh_1.json").exists()
    assert (tmp_path / "learnings.json").exists()


def test_cross_profiler_marks_matches_as_probabilistic_candidates():
    """Adım 4: Çapraz platform eşleşmeleri kesin kimlik değil olasılıklı aday eşleşme olarak etiketlenir."""
    corr = correlate_profiles(
        target_profile={"username": "deniz_mimar_34", "platform": "instagram", "bio": ""},
        osint_footprint={
            "username_scan": {
                "found_sites": [{"site": "GitHub", "url": "https://github.com/deniz_mimar_34"}],
            }
        },
    )
    assert len(corr.items) == 1
    item = corr.items[0]
    assert "Aday Eşleşme (Olasılıklı)" in item.content
    assert "kesin kimlik tespiti DEĞİLDİR" in item.content
    assert item.scope.get("identity_certainty") == "candidate_probabilistic"


def test_lilith_prompt_and_key_engine_and_report_epistemic_badges():
    """Adım 2 & 3: Lilith beyin kimyası iddiası taşımaz; KeyEngine N/6 kapsam yazar; rapor 3'lü rozet basar."""
    lowered = LILITH_SYSTEM_PROMPT.lower()
    for forbidden in ("nucleus accumbens", "amigdala", "nöron ateşlemesi", "dopamin dalgası"):
        assert forbidden not in lowered, f"Lilith promptunda sahte nörobiyoloji terimi kaldı: {forbidden}"

    metrics = NeuroMetrics(dominant_neurotransmitter="serotonin", viral_coefficient_score=7.5)
    assert metrics.dominant_neurotransmitter == "serotonin"

    key_out = KeyEngine()._sync(
        FrequencyReport(status=EvidenceStatus.OBSERVED, night_energy_share=0.2),
        SeismosReport(status=EvidenceStatus.OBSERVED),
        VoidReport(status=EvidenceStatus.OBSERVED, top_voids=["dinlenme"]),
        StrataReport(status=EvidenceStatus.INSUFFICIENT_DATA),
        GravityReport(status=EvidenceStatus.INSUFFICIENT_DATA),
        PulseReport(status=EvidenceStatus.INSUFFICIENT_DATA),
    )
    assert "kapsam=3/6 motor aktif" in key_out.machine_note
    assert "güven=" not in key_out.machine_note

    items = [
        make_evidence(
            content="Açık biyografi metni okundu.",
            source_engine="instagram_scraper",
            epistemic_type="observation",
            provenance_refs=["https://www.instagram.com/ornek/"],
        ),
        make_evidence(
            content="Gece paylaşım oranı 0.22 olarak hesaplandı.",
            source_engine="frequency_engine",
            epistemic_type="observation",
            provenance_refs=["engine:frequency"],
        ),
        make_evidence(
            content="Mesafeli iletişim dili tercih ediyor olabilir.",
            source_engine="depth_analyst",
            epistemic_type="inference",
            provenance_refs=["agent:depth_analyst"],
        ),
    ]
    timeline = build_evidence_timeline(items)
    md = render_markdown(
        title="Epistemik Etiket Testi",
        subject="@ornek",
        created_at="2026-11-28T12:00:00Z",
        entries=list(timeline.entries),
        stats={"rejected_item_count": 0, "excluded_strategy_count": 0},
    )
    assert "[GÖZLEM]" in md
    assert "[ÖLÇÜM]" in md
    assert "[YORUM]" in md
    assert "**GÖZLEM (Kaynaktan Doğrudan Okunan):** 1 kayıt" in md
    assert "**ÖLÇÜM (Deterministik Motor Hesabı):** 1 kayıt" in md
    assert "**YORUM (Olası Değerlendirme — kesin kanıt değildir):** 1 kayıt" in md


def test_report_does_not_default_unsourced_observation_to_gozlem():
    """[P0 · EPİSTEMİK KAPI] Kaynaksız 'gözlem' GÖZLEM rozeti almaz, 'Ne biliyoruz?'a girmez."""
    items = [
        make_evidence(
            content="Ajan: hedef yalnız yaşıyor gibi görünüyor.",
            source_engine="human_behavior",
            epistemic_type="observation",
            provenance_refs=[],
        ),
    ]
    timeline = build_evidence_timeline(items)
    md = render_markdown(
        title="Kaynaksız Gözlem Testi",
        subject="@ornek",
        created_at="2026-12-01T12:00:00Z",
        entries=list(timeline.entries),
        stats={"rejected_item_count": 0, "excluded_strategy_count": 0},
    )
    assert "[KAYNAKSIZ]" in md
    assert "[GÖZLEM]" not in md
    assert "**GÖZLEM (Kaynaktan Doğrudan Okunan):** 0 kayıt" in md
    assert "**KAYNAKSIZ (Kaynak referansı olmayan beyan — gözlem sayılmaz):** 1 kayıt" in md
    assert "Doğrudan doğrulanmış gözlem kaydı henüz oluşmadı." in md
