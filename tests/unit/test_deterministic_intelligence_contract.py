"""AK-3 & AK-4 — Pineal Deterministic Intelligence ve pineal.report.v2 kabul testleri."""

from __future__ import annotations

import json
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent_core.pipeline.deterministic_core import (
    COMPLETION_POLICY_DETERMINISTIC,
    DeterministicModeViolationError,
    ZeroEgressGuard,
    ZeroLLMGatewayGuard,
    run_deterministic_intelligence,
)
from agent_core.services.archive_ingestion import parse_archive_payload
from agent_core.services.report_factory import build_report, verify_report_package


@pytest.mark.asyncio
async def test_deterministic_core_bit_identical_zero_llm_zero_egress():
    t0 = datetime(2025, 3, 1, tzinfo=timezone.utc)
    profile = {
        "username": "det_subject",
        "bio": "Müzik ve doğa günlükleri.",
        "followers_count": 1200,
        "following_count": 300,
        "posts": [f"Bugün sahilde yürüyüş yaptık {i}" for i in range(15)],
        "post_times": [(t0 + timedelta(days=i * 3, hours=14)).isoformat() for i in range(15)],
        "posts_meta": [{"like_count": 40, "comment_count": 3} for _ in range(15)],
    }
    r1 = await run_deterministic_intelligence(profile, subject_id="det_subject", now=t0)
    r2 = await run_deterministic_intelligence(profile, subject_id="det_subject", now=t0)

    assert r1 == r2
    assert r1["status"] == "completed"
    assert r1["execution_mode"] == "deterministic"
    assert r1["epistemic_scope"] == "deterministic_observation_only"
    assert r1["completion_policy"] == COMPLETION_POLICY_DETERMINISTIC
    assert r1["llm_calls"] == 0
    assert r1["egress_blocked_attempts"] == 0
    assert len(r1["wave_engines"]) == 7
    assert all(ev["evidence_id"].startswith("ev_") and len(ev["evidence_id"]) == 23 for ev in r1["evidence_chain"])


@pytest.mark.asyncio
async def test_deterministic_guards_block_llm_and_outbound_network():
    gw = ZeroLLMGatewayGuard()
    with pytest.raises(DeterministicModeViolationError, match="LLM_FORBIDDEN"):
        await gw.query("hello")

    with ZeroEgressGuard():
        with pytest.raises(DeterministicModeViolationError, match="EGRESS_FORBIDDEN"):
            socket.create_connection(("example.com", 80), timeout=1)


@pytest.mark.asyncio
async def test_deterministic_core_empty_input_halts_with_halted_evidence():
    res = await run_deterministic_intelligence({"posts": [], "post_times": []}, subject_id="empty_sub")
    assert res["status"] == "halted_evidence"
    assert res["halted_reason"] == "NO_GROUNDED_OBSERVATIONS"


def test_archive_ingestion_instagram_twitter_csv_and_jsonl():
    ig_raw = json.dumps({
        "ig_media": [
            {"title": "Bugün güneşli", "creation_timestamp": 1735689600, "uri": "media/1.jpg"},
            {"title": "Akşam yürüyüşü", "creation_timestamp": 1735776000, "uri": "media/2.jpg"},
        ]
    })
    ig_prof = parse_archive_payload(ig_raw, filename="posts_1.json")
    assert ig_prof["archive_format"] == "instagram_json"
    assert ig_prof["post_evidence_types"] == ["platform_post", "platform_post"]
    assert len(ig_prof["posts"]) == 2

    tw_raw = 'window.YTD.tweets.part0 = [{"tweet": {"id_str": "101", "full_text": "Merhaba X", "created_at": "Wed Oct 10 20:19:24 +0000 2024", "favorite_count": 5}}];'
    tw_prof = parse_archive_payload(tw_raw, filename="tweets.js")
    assert tw_prof["archive_format"] == "twitter_archive"
    assert tw_prof["posts"] == ["Merhaba X"]

    csv_raw = "timestamp,text,like_count\n2025-02-01T10:00:00Z,İlk satır,12\n2025-02-02T11:00:00Z,İkinci satır,15\n"
    csv_prof = parse_archive_payload(csv_raw, filename="posts.csv")
    assert csv_prof["archive_format"] == "csv"
    assert len(csv_prof["posts"]) == 2


def test_deterministic_endpoint_vault_exempt_but_enforces_451_423_and_verifies_report(tmp_path, monkeypatch):
    from backend import api
    from backend.security.principal import bind_principal, reset_principal

    monkeypatch.setenv("PINEAL_REPORT_DIR", str(tmp_path / "reports"))
    tok = bind_principal("det_tester")
    client = TestClient(api.app)
    try:
        # 1) Minor gate -> 451
        r_minor = client.post(
            "/api/analyze/deterministic",
            json={
                "subject": "minor_target",
                "subject_declared_minor": True,
                "subject_consent_declared": True,
                "target_profile": {"posts": ["test"]},
            },
        )
        assert r_minor.status_code == 451

        # 2) Consent gate -> 423
        r_consent = client.post(
            "/api/analyze/deterministic",
            json={
                "subject": "adult_target",
                "subject_declared_minor": False,
                "subject_consent_declared": False,
                "target_profile": {"posts": ["test"]},
            },
        )
        assert r_consent.status_code == 423

        # 3) Vault locked olsa dahi deterministik analiz + pineal.report.v2 üretimi 200 döner
        r_ok = client.post(
            "/api/analyze/deterministic",
            json={
                "subject": "adult_target",
                "subject_declared_minor": False,
                "subject_consent_declared": True,
                "build_report": True,
                "report_formats": ["markdown", "pdf"],
                "archive_text": "timestamp,text\n2025-01-01T10:00:00Z,Gündüz parkta yürüyüş\n2025-01-05T12:00:00Z,Ailemle kahvaltı\n",
                "archive_filename": "archive.csv",
            },
        )
        assert r_ok.status_code == 200, r_ok.text
        body = r_ok.json()
        assert body["status"] == "completed"
        assert body["llm_calls"] == 0
        manifest_name = body["report_package"]["manifest_name"]
        assert manifest_name.endswith(".manifest.json")

        # 4) GET /api/report/verify/{manifest_name}
        r_ver = client.get(f"/api/report/verify/{manifest_name}")
        assert r_ver.status_code == 200, r_ver.text
        ver = r_ver.json()
        assert ver["valid"] is True
        assert ver["schema"] == "pineal.report.v2"
        assert ver["hmac_ok"] is True
        assert ver["artifacts_ok"] is True
    finally:
        reset_principal(tok)


def test_report_v2_turkish_unicode_pdf_and_tamper_detection(tmp_path):
    items = [
        {
            "evidence_id": "ev_" + "a" * 20,
            "source_engine": "frequency",
            "epistemic_type": "observation",
            "content": "Türkçe karakter testi: ğüşöçıİĞÜŞÖÇ — yağmurlu akşam.",
            "provenance_refs": ["profile:tr_test:posts:1"],
            "observed_at": "2025-05-01T12:00:00+00:00",
        }
    ]
    pkg = build_report(
        items,
        title="Türkçe Şifrelemeli Rapor — ğüşöçıİ",
        subject="tr_test",
        formats=("markdown", "pdf"),
        out_dir=tmp_path,
        wave_engines={"frequency": {"status": "OBSERVED", "machine_note": "7 gün periyot"}},
        life_rupture={"status": "NO_RUPTURE", "root_cause": "UNKNOWN", "family_count": 0, "axes": []},
    )
    assert pkg.available is True
    md_path = Path(pkg.artifact("markdown").path)
    pdf_path = Path(pkg.artifact("pdf").path)
    manifest_path = Path(pkg.manifest_path)

    md_text = md_path.read_text(encoding="utf-8")
    assert "## 4. Yedi Dalga Motoru Özeti" in md_text
    assert "## 5. Yaşam Kırılması (7 Eksen Matrisi)" in md_text
    assert "ğüşöçıİĞÜŞÖÇ" in md_text

    # PDF içinde DejaVuSans Unicode TTF gömülü olmalı
    pdf_bytes = pdf_path.read_bytes()
    assert b"DejaVuSans" in pdf_bytes

    ver_ok = verify_report_package(manifest_path)
    assert ver_ok["valid"] is True
    assert ver_ok["hmac_ok"] is True
    assert ver_ok["artifacts_ok"] is True

    # Kurcalama (tamper) testi: .md dosyasına 1 byte ekle -> valid=False
    md_path.write_text(md_text + "\nTAMPERED", encoding="utf-8")
    ver_tampered = verify_report_package(manifest_path)
    assert ver_tampered["valid"] is False
    assert ver_tampered["artifacts_ok"] is False


@pytest.mark.asyncio
async def test_ak4_bit_identical_canonical_chain_sha256_and_single_byte_tamper(
    tmp_path, monkeypatch
):
    """[AK-4] Patlayan LLM stub'ı ve kapalı socket altında iki koşumun
    canonical_chain_sha256 değeri bit-birebir eşit; tek bayt tahrifat
    verify_report_package()['valid'] == False döndürür."""
    import json
    from agent_core.services import llm_gateway as _gw
    from agent_core.pipeline.deterministic_core import ZeroEgressGuard

    def _boom(*args, **kwargs):
        raise RuntimeError("LLM_STUB_EXPLODED_IN_AK4")

    monkeypatch.setattr(_gw.LLMGateway, "query", _boom, raising=False)
    monkeypatch.setattr(_gw.LLMGateway, "generate", _boom, raising=False)

    t0 = datetime(2025, 6, 15, 12, 0, tzinfo=timezone.utc)
    profile = {
        "username": "ak4_target",
        "bio": "Şehir içi koşu ve fotoğraf notları.",
        "followers_count": 850,
        "following_count": 210,
        "posts": [f"Sabah koşusu ve kahve #{i}" for i in range(12)],
        "post_times": [(t0 + timedelta(days=i * 2)).isoformat() for i in range(12)],
        "posts_meta": [{"like_count": 20 + i, "comment_count": 2} for i in range(12)],
    }

    with ZeroEgressGuard():
        r1 = await run_deterministic_intelligence(profile, subject_id="ak4_target", now=t0)
        r2 = await run_deterministic_intelligence(profile, subject_id="ak4_target", now=t0)

    assert r1 == r2
    pkg1 = build_report(
        r1["evidence_chain"],
        title="AK-4 Determinizm Raporu",
        subject="ak4_target",
        formats=("markdown", "pdf"),
        out_dir=tmp_path / "run1",
        wave_engines=r1["wave_engines"],
        life_rupture=r1["life_rupture"],
    )
    pkg2 = build_report(
        r2["evidence_chain"],
        title="AK-4 Determinizm Raporu",
        subject="ak4_target",
        formats=("markdown", "pdf"),
        out_dir=tmp_path / "run2",
        wave_engines=r2["wave_engines"],
        life_rupture=r2["life_rupture"],
    )
    m1 = json.loads(Path(pkg1.manifest_path).read_text(encoding="utf-8"))
    m2 = json.loads(Path(pkg2.manifest_path).read_text(encoding="utf-8"))
    assert len(m1["canonical_chain_sha256"]) == 64
    assert m1["canonical_chain_sha256"] == m2["canonical_chain_sha256"]

    assert verify_report_package(pkg1.manifest_path)["valid"] is True

    md_path = Path(pkg1.artifact("markdown").path)
    raw = md_path.read_bytes()
    flipped = raw[:-1] + (b"X" if raw[-1:] != b"X" else b"Y")
    assert len(flipped) == len(raw)
    md_path.write_bytes(flipped)
    assert verify_report_package(pkg1.manifest_path)["valid"] is False

