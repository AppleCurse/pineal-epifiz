"""[P0 · EPİSTEMİK KAPI] Hüküm belgesi: gerekçe/hata alanları bulgu değildir;
görev seçimi dict sırasına değil odak + zaman damgasına dayanır."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from agent_core.services import verdict_synthesizer as vs

T0 = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


def _snap(status, evidence, **ts):
    return SimpleNamespace(status=status, evidence_chain=evidence, **ts)


def test_core_excludes_reasons_unsupported_claims_and_metadata():
    core = vs._core({
        "summary_line": "Bio ile gönderiler arasında meslek tutarlılığı var.",
        "fallback_reason": "insufficient_behavioral_evidence",
        "unsupported_claims": "Hedef kesinlikle depresyonda (kanıtsız).",
        "halted_reason": "agent_timeout_after_120_seconds",
        "decision_rule": "panel:kanit_kapisi_gecildi",
        "model": "anthropic/claude-sonnet-5",
        "custom_reason": "a very long internal reason string",
    })
    assert core == "Bio ile gönderiler arasında meslek tutarlılığı var."


def test_non_decision_output_is_labeled_not_promoted():
    result = {
        "data_confidence": False,
        "fallback_reason": "llm_unavailable",
        "observations_text": "Bu metin karar dışı olduğu için hükme girmemeli.",
    }
    assert vs._core(result) == ""
    digest = vs.build_verdict_digest({"active_tasks": {"t": _snap("completed", [
        {"agent": "human_behavior", "evidence_type": "agent_output", "result": result},
    ])}})
    assert "karar dışı — veri güveni yok · llm_unavailable" in digest
    assert "hükme girmemeli" not in digest


def test_task_selection_uses_timestamps_not_dict_order():
    fresh = _snap("completed", [{"agent": "a", "evidence_type": "agent_output",
                                 "result": {"finding": "Taze görevin gerçek bulgusu burada."}}],
                  created_at=T0, completed_at=T0 + timedelta(minutes=5))
    stale = _snap("completed", [{"agent": "b", "evidence_type": "agent_output",
                                 "result": {"finding": "Eski görevin bayat bulgusu burada."}}],
                  created_at=T0 - timedelta(days=1))
    # Bayat snapshot dict'e SONRA yazılmış (yeniden yayın) olsa da taze görev seçilir.
    digest = vs.build_verdict_digest({"active_tasks": {"op_new": fresh, "op_old": stale}})
    assert digest.startswith("GÖREV op_new")
    assert "Taze görevin" in digest and "bayat" not in digest


def test_focused_session_task_wins():
    a = _snap("completed", [], created_at=T0 + timedelta(hours=1))
    b = _snap("running", [], created_at=T0)
    session = SimpleNamespace(active_task_id="op_b")
    digest = vs.build_verdict_digest({"active_tasks": {"op_a": a, "op_b": b}, "aspasia_session": session})
    assert digest.startswith("GÖREV op_b")


def test_legacy_snapshots_without_timestamps_fall_back_to_insertion_order():
    digest = vs.build_verdict_digest({"active_tasks": {
        "op_1": _snap("completed", []),
        "op_2": _snap("running", []),
    }})
    assert digest.startswith("GÖREV op_2")
