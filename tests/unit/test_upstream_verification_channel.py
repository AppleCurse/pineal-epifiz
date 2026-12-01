"""[P1] Doğrulayıcı kararları upstream'de artık kaybolmuyor — ama çıkarımla da karışmıyor.

Eski `classify_upstream_finding(agent) != "inference"` filtresi
`autonomous_verifier` çıktısını SESSİZCE düşürüyordu: jüri "Oyuncu" beyanını
çürütse bile aşağı akış ajanları bunu hiç görmüyordu. Artık kararlar ayrı,
yapılandırılmış, iddia düzeyinde bir kanalda (`_verification_findings`) taşınır.
"""
from agent_core.agents.autonomous_verifier import VerificationResult, VerifierReport
from agent_core.services.upstream_findings import (
    append_verification_findings,
    inference_findings_block,
    upstream_findings_block,
    verification_findings_block,
    verification_findings_from_report,
)
from agent_core.task_executor import _append_upstream_finding


def _report():
    return VerifierReport(
        verifications=[
            VerificationResult(
                claim_text="Oyuncu",
                truth_status="YALAN",
                evidence_url="https://example.test/kaynak",
                contradiction_detail="SERBEST METİN — prompt'a sızmamalı",
                claim_id="clm_0123456789abcdefabcd",
                claim_category="meslek",
                direct_refutation_confirmed=True,
            ),
            VerificationResult(claim_text="Kaynaksız onay", truth_status="DOĞRULANDI"),
            VerificationResult(claim_text="Belirsiz", truth_status="BİLİNMİYOR"),
        ],
        status="CONTRADICTED",
        confidence=0.5,
        data_confidence=True,
    )


def test_verifier_verdicts_reach_the_shared_prompt_in_their_own_section():
    data: dict = {}
    _append_upstream_finding(data, "mirror_truth", "doğrulanmamış analiz iddiası")
    _append_upstream_finding(data, "autonomous_verifier", "REFUTED")  # çıkarım kanalına giremez
    append_verification_findings(data, _report())

    block = upstream_findings_block(data)
    assert "doğrulanmamış analiz iddiası" in block
    assert "BAĞIMSIZ DOĞRULAYICI SONUÇLARI" in block
    assert '[REFUTED] "Oyuncu" (meslek) · kaynak: https://example.test/kaynak' in block
    # Kaynaksız "onay" kesin hüküm olarak gösterilmez.
    assert '[UNVERIFIED] "Kaynaksız onay"' in block
    assert '[UNVERIFIED] "Belirsiz"' in block
    # Serbest metin taşınmaz.
    assert "SERBEST METİN" not in block
    # Çıkarım bölümü doğrulayıcıdan arınmış kalır.
    assert "Oyuncu" not in inference_findings_block(data)


def test_records_are_structured_and_fail_closed():
    records = verification_findings_from_report(_report())
    assert [r["verdict"] for r in records] == ["REFUTED", "UNVERIFIED", "UNVERIFIED"]
    assert records[0]["claim_id"] == "clm_0123456789abcdefabcd"
    assert records[0]["direct_refutation_confirmed"] is True
    assert all(r["epistemic_type"] == "verification" for r in records)
    assert "contradiction_detail" not in records[0]


def test_hostile_or_relabelled_verification_entries_are_rejected():
    hostile = {
        "_verification_findings": [
            {"agent": "mirror_truth", "epistemic_type": "verification", "origin": "task_executor",
             "claim_text": "taklit", "verdict": "VERIFIED", "evidence_url": "https://x.test"},
            {"agent": "autonomous_verifier", "epistemic_type": "inference", "origin": "task_executor",
             "claim_text": "yanlış tip", "verdict": "VERIFIED", "evidence_url": "https://x.test"},
            {"agent": "autonomous_verifier", "epistemic_type": "verification", "origin": "caller",
             "claim_text": "dış kaynak", "verdict": "VERIFIED", "evidence_url": "https://x.test"},
            {"agent": "autonomous_verifier", "epistemic_type": "verification", "origin": "task_executor",
             "claim_text": "uydurma etiket", "verdict": "KESIN"},
        ]
    }
    assert verification_findings_block(hostile) == ""
    assert upstream_findings_block(hostile) == ""


def test_sourced_verdict_without_url_is_downgraded_at_render_time():
    data = {"_verification_findings": [{
        "agent": "autonomous_verifier", "epistemic_type": "verification", "origin": "task_executor",
        "claim_text": "Doktor", "verdict": "VERIFIED", "evidence_url": "",
    }]}
    assert '[UNVERIFIED] "Doktor"' in verification_findings_block(data)


def test_empty_payloads_are_back_compatible():
    assert verification_findings_block({}) == ""
    assert verification_findings_block(None) == ""
    assert verification_findings_from_report(None) == []
    assert upstream_findings_block({"_upstream_findings": [], "_verification_findings": []}) == ""
