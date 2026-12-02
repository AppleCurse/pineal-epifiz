"""[P2] Kanıt özeti ↔ sentez kararı ayrımı ve kristal kapısı.

1. ``build_evidence_ledger`` yalnız kanıtı kimlikli kayıtlara çevirir
   (``build_evidence_digest`` aynı defterin metin hâlidir).
2. ``validate_synthesis`` evidence_ids'siz / bilinmeyen kimlikli /
   karar-dışı kanıta dayanan cümleyi REDDEDER.
3. Hafıza kristaline yalnız doğrulanmış/gözlenmiş, kaynaklı kayıt girer.
"""

from __future__ import annotations

from types import SimpleNamespace

from agent_core.services import memory_crystal
from agent_core.services import verdict_synthesizer as vs


def _room():
    snap = SimpleNamespace(
        status="completed",
        evidence_chain=[
            {"agent": "osint", "evidence_id": "ev_bio", "evidence_type": "observation",
             "result": {"summary_line": "Bio 'Oyuncu' ve IMDb kaydı eşleşiyor."}},
            {"agent": "human_behavior", "evidence_type": "agent_output",
             "result": {"data_confidence": False, "fallback_reason": "llm_unavailable",
                        "text": "Karar dışı bir metin burada."}},
        ],
    )
    return {"active_tasks": {"op_1": snap}}


def test_digest_assigns_ids_and_eligibility():
    digest = vs.build_evidence_ledger(_room())
    assert digest is not None and digest.task_id == "op_1"
    ids = [e.evidence_id for e in digest.entries]
    assert ids == ["ev_bio", "E2"]
    assert digest.eligible_ids == frozenset({"ev_bio"})
    assert vs.build_evidence_ledger({"active_tasks": {}}) is None


def test_synthesis_requires_evidence_ids_per_sentence():
    digest = vs.build_evidence_ledger(_room())
    decision = vs.validate_synthesis(digest, [
        {"text": "Hedef oyuncu olarak doğrulandı.", "evidence_ids": ["ev_bio"]},
        {"text": "Hedef mutsuz görünüyor.", "evidence_ids": []},
        {"text": "Kanıtsız iddia.", "evidence_ids": "ev_bio"},
        {"text": "Uydurma kimlik.", "evidence_ids": ["ev_ghost"]},
        {"text": "Karar dışına dayanan.", "evidence_ids": ["E2"]},
        {"text": "Kimlik alanı hiç yok."},
    ])
    assert [s.text for s in decision.accepted] == ["Hedef oyuncu olarak doğrulandı."]
    reasons = [r.reason for r in decision.rejected]
    assert reasons == [
        "missing_evidence_ids",
        "missing_evidence_ids",
        "unknown_evidence_id:ev_ghost",
        "non_decision_evidence:E2",
        "missing_evidence_ids",
    ]
    assert decision.cited_evidence_ids == frozenset({"ev_bio"})


def test_default_synthesis_only_cites_eligible_evidence_and_renders_ids():
    text = vs.build_verdict_digest(_room())
    assert "#ev_bio" in text
    assert "SENTEZ: 1 cümle, kanıt kimlikleri: ev_bio" in text
    assert "Karar dışı bir metin" not in text


def test_no_eligible_evidence_means_no_verdict():
    snap = SimpleNamespace(status="running", evidence_chain=[])
    text = vs.build_verdict_digest({"active_tasks": {"t": snap}})
    assert "SENTEZ: hüküm yok" in text
    assert vs.validate_synthesis(None).has_verdict is False


# ------------------------------------------------------------------ kristal kapısı
def _obs(content, **extra):
    item = {"content": content, "source_engine": "maigret", "source_status": "ok",
            "provenance_refs": ["https://github.com/hedef"], "observed_at": "2026-10-01T10:00:00+00:00"}
    item.update(extra)
    return item


def test_admission_reasons():
    assert memory_crystal.admission_reason(_obs("x")) is None
    assert memory_crystal.admission_reason(_obs("x", epistemic_type="observation")) is None
    assert memory_crystal.admission_reason(_obs("x", verification_state="VERIFIED")) is None
    assert memory_crystal.admission_reason(_obs("x", epistemic_type="inference")) == "epistemic:inference"
    assert memory_crystal.admission_reason(_obs("x", epistemic_type="strategy")) == "epistemic:strategy"
    assert memory_crystal.admission_reason(_obs("x", epistemic_type="absence")) == "epistemic:absence"
    assert memory_crystal.admission_reason(_obs("x", verification_state="UNVERIFIED")) == "state:unverified"
    assert memory_crystal.admission_reason(_obs("x", status="NOT_OBSERVED_IN_SAMPLE")) == "state:not_observed_in_sample"
    assert memory_crystal.admission_reason(_obs("x", status="LOW_POWER")) == "state:low_power"
    assert memory_crystal.admission_reason(_obs("x", data_confidence=False)) == "data_confidence_false"
    assert memory_crystal.admission_reason(_obs("x", source_status="failed")) == "source_failed"
    assert memory_crystal.admission_reason({"content": "LLM çıktısı", "agent": "x"}) == "unsourced"
    assert memory_crystal.admission_reason(
        {"content": "x", "epistemic_type": "observation", "provenance_refs": []}
    ) == "observation_without_source"


def test_crystal_refuses_unverified_and_inferred_records(tmp_path):
    crystal = memory_crystal.crystallize("hedef", "t1", [
        _obs("Ada GitHub'da kıdemli mühendis olarak listeleniyor"),
        _obs("Ada muhtemelen içe dönük", epistemic_type="inference"),
        _obs("Ada doktor", verification_state="UNVERIFIED"),
        {"agent": "human_behavior", "result": {"summary": "Kaynaksız LLM özeti metni"}},
    ], base=str(tmp_path))
    assert [f.text for f in crystal.fragments] == ["Ada GitHub'da kıdemli mühendis olarak listeleniyor"]
    assert "3 doğrulanmamış/gözlenmemiş kayıt reddedildi" in crystal.machine_note


def test_text_digest_is_rendered_from_the_same_ledger():
    text = vs.build_evidence_digest(_room())
    assert text.startswith("GÖREV op_1")
    assert "#ev_bio: Bio 'Oyuncu' ve IMDb kaydı eşleşiyor." in text
    assert "#E2 (karar dışı — veri güveni yok · llm_unavailable)" in text
    assert vs.build_evidence_digest({"active_tasks": {}}) == ""


def test_explicitly_ungrounded_timeline_entry_never_becomes_synthesis():
    snap = {"evidence_timeline": [{
        "evidence_id": "ev_x", "epistemic_type": "observation", "content": "Sarkan referans",
        "provenance_refs": ["ev_ghost"], "provenance_grounded": False,
    }]}
    decision = vs.build_synthesis_decision(snap)
    assert decision["sentences"] == [] and decision["decision_ready"] is False
