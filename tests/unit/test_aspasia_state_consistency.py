"""FAZ 2 — Aspasia durum/telemetri tutarlilik sozlesmeleri.

B1. Enum repr sizintisi yok: "PipelineStatus.COMPLETED" metni ne API
    status alaninda ne digest/telemetri ozetinde gorunur.
B2. Terminal kumesi api._TERMINAL_PIPELINE_STATES ile senkron: iptal
    gorevler bayat sayilir ve SONUC dongusune girer.
B3. Paylasim-artikli gercek URL'ler (?igsh=, #fragman) kabul edilir;
    lookalike host ve hedefsiz komut yine reddedilir.
B4. Kota statusu lowercase kanonik degerdir ("unknown"/"healthy");
    bilinmeyen kota gozlemlenmis gibi gosterilmez, KOTA gurultu satiri uretmez.
B5. Aday rota gozlemlenmis gercek gibi sunulmaz (ROUTING-ADAY vs ROUTING).
B6. RAM bosken diskteki CanonicalMemory okunur (HAFIZA-DISK koprusu).
"""

import contextlib
from types import SimpleNamespace
from unittest.mock import MagicMock

from agent_core.aspasia.aspasia_chief import AspasiaChief
from agent_core.aspasia.interface import (
    AgentInspector,
    AspasiaCommandGateway,
    AspasiaIntent,
    FINAL_TASK_STATUSES,
    MissionResultReader,
    QuotaReader,
    build_oversight_digest,
)
from agent_core.domain.pipeline_status import PipelineStatus
from agent_core.services.provider_manager import QuotaSnapshot, QuotaStatus


# ------------------------------------------------------------------ #
# B1. enum repr sizintisi
# ------------------------------------------------------------------ #
def _room_with(status):
    return {"active_tasks": {
        "op_1": SimpleNamespace(
            task_id="op_1", status=status, planned_agents=["human_behavior"],
            completed_agents=[], current_agent="human_behavior", agent_runs={},
        ),
    }}


def test_run_status_normalizes_pipeline_enum():
    st = AgentInspector(None).run_status(_room_with(PipelineStatus.PROCESSING))
    assert st["status"] == "processing"
    assert st["is_final"] is False
    assert "PipelineStatus" not in str(st)


def test_run_status_final_enum_is_final():
    st = AgentInspector(None).run_status(_room_with(PipelineStatus.COMPLETED))
    assert st["status"] == "completed"
    assert st["is_final"] is True


def test_telemetry_summary_never_shows_enum_repr():
    chief = AspasiaChief(llm_gateway=MagicMock())
    text = chief.build_telemetry_summary(_room_with(PipelineStatus.COMPLETED))
    assert "Durum: completed" in text
    assert "PipelineStatus" not in text


def test_telemetry_summary_dict_snapshot_with_enum():
    chief = AspasiaChief(llm_gateway=MagicMock())
    room = {"active_tasks": {"op_2": {
        "task_id": "op_2", "status": PipelineStatus.HALTED_CRITICAL,
        "planned_agents": [], "completed_agents": [], "current_agent": None,
        "halted_reason": "x", "agent_runs": {},
    }}}
    text = chief.build_telemetry_summary(room)
    assert "halted_critical" in text
    assert "PipelineStatus" not in text


# ------------------------------------------------------------------ #
# B2. terminal kumesi senkronu
# ------------------------------------------------------------------ #
def test_terminal_sets_stay_in_sync_with_api():
    from backend.api import _TERMINAL_PIPELINE_STATES

    assert set(FINAL_TASK_STATUSES) == set(_TERMINAL_PIPELINE_STATES)


def test_cancelled_task_is_final_not_live():
    st = AgentInspector(None).run_status(_room_with("cancelled"))
    assert st["is_final"] is True
    st2 = AgentInspector(None).run_status(_room_with("halted_user"))
    assert st2["is_final"] is True


def test_latest_finished_finds_cancelled_task():
    room = {"active_tasks": {
        "op_old": SimpleNamespace(task_id="op_old", status="processing"),
        "op_cancel": SimpleNamespace(task_id="op_cancel", status="cancelled"),
    }}
    assert MissionResultReader.latest_finished_task_id(room) == "op_cancel"


# ------------------------------------------------------------------ #
# B3. paylasim URL normalizasyonu
# ------------------------------------------------------------------ #
class _IntentGW:
    """Niyet cikarimini konserve AspasiaIntent ile donduren sahte gateway."""

    def __init__(self, intent):
        self._intent = intent

    def capture_calls(self, task_id, agent_id):
        return contextlib.nullcontext()

    async def query_json_chain(self, **kwargs):
        return self._intent


async def _submit(url):
    launched = []
    intent = AspasiaIntent(
        intent="run_profile_analysis", target_url=url, rationale="test",
        goals=["profile_analysis"],
    )
    gw = _IntentGW(intent)
    commands = AspasiaCommandGateway(
        dispatch=lambda spec: launched.append(spec) or "op_test_1", gateway=gw,
    )
    result = await commands.submit("su profili analiz et", client_id="c1")
    return result, launched


async def test_share_url_with_tracking_params_is_accepted():
    result, launched = await _submit("https://www.instagram.com/hedef/?igsh=abc123&hl=tr")
    assert result.accepted and result.task_id == "op_test_1"
    # Dispatch'e temiz URL gider (asagi akis ayni hedefi gorur).
    assert launched and launched[0]["target_url"] == "https://www.instagram.com/hedef/"


async def test_share_url_with_fragment_is_accepted():
    result, launched = await _submit("https://instagram.com/hedef#fragman")
    assert result.accepted
    assert launched[0]["target_url"] == "https://instagram.com/hedef"


async def test_lookalike_host_and_missing_target_still_rejected():
    result, launched = await _submit("https://instagram.example.com/victim/?igsh=x")
    assert not result.accepted and result.reason == "unsupported_or_missing_target"
    result2, launched2 = await _submit("")
    assert not result2.accepted and result2.reason == "unsupported_or_missing_target"
    assert launched == [] and launched2 == []


# ------------------------------------------------------------------ #
# B4. kota status kanonik degeri
# ------------------------------------------------------------------ #
class _FakeGov:
    def __init__(self, status):
        self._status = status

    def snapshot(self, provider, model=None):
        return QuotaSnapshot(status=self._status, source="test")


class _QuotaGW:
    """Quota disinda hicbir gercek veri uretmeyen sahte gateway."""

    def __init__(self, quota_status):
        self.call_log = []
        self._quota_status = quota_status

    def get_agent_chain(self, agent, task):
        raise RuntimeError("no chain")

    def budget_status(self):
        raise RuntimeError("no budget")

    def _quota_governor(self):
        return _FakeGov(self._quota_status)


def test_quota_reader_returns_lowercase_canonical_status():
    assert QuotaReader(governor=_FakeGov(QuotaStatus.HEALTHY)).snapshot("groq")["status"] == "healthy"
    assert QuotaReader(governor=_FakeGov(QuotaStatus.UNKNOWN)).snapshot("groq")["status"] == "unknown"


def test_digest_omits_quota_line_when_nothing_observed():
    digest = build_oversight_digest(_QuotaGW(QuotaStatus.UNKNOWN), None, None, None)
    assert digest == ""
    assert "KOTA" not in digest


def test_digest_shows_quota_line_when_observed():
    digest = build_oversight_digest(_QuotaGW(QuotaStatus.HEALTHY), None, None, None)
    assert "KOTA: groq:healthy | cerebras:healthy" in digest


# ------------------------------------------------------------------ #
# B5. aday rota gozlemlenmis gercek gibi sunulmaz (halusinasyon kilidi)
# ------------------------------------------------------------------ #
class _RoutingGW:
    """ROUTING satiri icin minimal stub; call_log ile oynanabilir."""

    AGENT_CHAINS = {"friction_detector": ["m1"]}
    MODEL_PRICING = {}
    openrouter_base_url = "https://openrouter.ai/api/v1"

    def __init__(self, call_log):
        self.call_log = call_log

    def get_agent_chain(self, agent, task):
        return ["m1"]

    def agent_route_variants(self, model):
        return [None]

    def budget_status(self):
        raise RuntimeError("no budget")


def test_idle_digest_labels_routing_as_candidate():
    digest = build_oversight_digest(_RoutingGW([]), None, None, None)
    assert "ROUTING-ADAY[friction_detector]" in digest
    assert "henüz çağrı yok" in digest
    assert "ROUTING[friction_detector]" not in digest


def test_digest_after_observed_call_states_fact():
    call_log = [{
        "call_id": "c1", "agent_id": "friction_detector", "model": "m1",
        "requested_model": "m1", "actual_model": "m1-real",
        "provider": "groq",
    }]
    digest = build_oversight_digest(_RoutingGW(call_log), None, None, None)
    assert "ROUTING[friction_detector]" in digest
    assert "ROUTING-ADAY" not in digest
    assert "gozlemlenen=m1-real@groq" in digest


def test_chat_instruction_distinguishes_candidate_from_observed():
    captured = {}

    class _ChatGW(_RoutingGW):
        async def query_chain(self, **kwargs):
            captured.update(kwargs)
            return "Elbette Mösyö."

    chief = AspasiaChief(llm_gateway=_ChatGW([]))
    import asyncio
    asyncio.run(chief.chat("routing neden boyle?", room_state=None))
    prompt = captured["prompt"]
    assert "ROUTING-ADAY" in prompt
    assert "PLANLANAN" in prompt
    assert "GÖZLEMLENMİŞ" in prompt


# ------------------------------------------------------------------ #
# B6. RAM-DISK KOPRUSU: RAM bosken disk okunur, uydurma yok
# ------------------------------------------------------------------ #
def _disk_executor(tmp_path, files):
    import json as _json

    from agent_core.services.canonical_memory import CanonicalMemory

    for name, payload in files.items():
        path = tmp_path / name
        if isinstance(payload, str):
            path.write_text(payload, encoding="utf-8")
        else:
            path.write_text(_json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return SimpleNamespace(memory=CanonicalMemory(storage_path=str(tmp_path)))


def _task_doc(task_id, n_evidence=1, confidence=0.8):
    return {
        "task_id": task_id, "last_updated": "2026-01-01T00:00:00+00:00",
        "evidence": [{"agent": f"a{i}", "result": {"confidence": confidence}}
                     for i in range(n_evidence)],
        "confidence": confidence,
    }


def test_disk_bridge_reports_last_task_when_ram_empty(tmp_path):
    from agent_core.aspasia.interface import DiskMemoryBridge

    ex = _disk_executor(tmp_path, {
        "op_20260101000000_ab12cd34.json": _task_doc("op_20260101000000_ab12cd34"),
    })
    bridge = DiskMemoryBridge(ex).latest()
    assert bridge["state"] == "ok"
    assert bridge["tasks"][0]["task_id"] == "op_20260101000000_ab12cd34"
    assert bridge["tasks"][0]["evidence_count"] == 1
    digest = build_oversight_digest(_RoutingGW([]), {}, ex, None)
    assert "HAFIZA-DISK:" in digest
    assert "op_20260101000000_ab12cd34" in digest
    assert "(RAM boş; diskten okundu)" in digest


def test_disk_bridge_reports_corruption_fail_closed(tmp_path):
    ex = _disk_executor(tmp_path, {"bozuk_gorev.json": "{bozuk-json"})
    digest = build_oversight_digest(_RoutingGW([]), {}, ex, None)
    assert "HAFIZA-DISK:" in digest
    assert "bozuk=1(kurtarma-gerekir)" in digest
    assert "bozuk-json" not in digest  # icerik asla sizmaz


def test_disk_bridge_silent_when_ram_live(tmp_path):
    ex = _disk_executor(tmp_path, {
        "op_20260101000000_ab12cd34.json": _task_doc("op_20260101000000_ab12cd34"),
    })
    digest = build_oversight_digest(_RoutingGW([]), _room_with("processing"), ex, None)
    assert "HAFIZA-DISK:" not in digest


def test_disk_bridge_silent_when_disk_empty(tmp_path):
    ex = _disk_executor(tmp_path, {})
    digest = build_oversight_digest(_RoutingGW([]), {}, ex, None)
    assert "HAFIZA-DISK:" not in digest


def test_disk_bridge_ignores_learnings_and_artifacts(tmp_path):
    from agent_core.aspasia.interface import DiskMemoryBridge

    ex = _disk_executor(tmp_path, {
        "learnings.json": [{"fact": "x"}],
        "op_1.json.tmp": "yarim",
        "op_1.json.corrupt.20260101T000000": "bozuk-baytlar",
    })
    assert DiskMemoryBridge(ex).latest()["state"] == "empty"


def test_chat_instruction_lists_disk_lines_as_observed():
    captured = {}

    class _ChatGW(_RoutingGW):
        async def query_chain(self, **kwargs):
            captured.update(kwargs)
            return "Elbette Mösyö."

    chief = AspasiaChief(llm_gateway=_ChatGW([]))
    import asyncio
    asyncio.run(chief.chat("hafizada ne var?", room_state=None))
    assert "HAFIZA-DISK" in captured["prompt"]


# ---------------------------------------------------------------------------
# GET /api/aspasia/state — uç gövdesi (`backend/services/aspasia_state.py`)
# GERÇEK FastAPI uygulaması + GERÇEK okuyucular üzerinden. MIMARI_HARITA bu
# modülün fonksiyon gövdesinin hiçbir testte yürümediğini gösterdi (S2 boşluğu).
# ---------------------------------------------------------------------------
def test_aspasia_state_endpoint_serves_the_read_only_audit_view(monkeypatch):
    from fastapi.testclient import TestClient

    import backend.api as api

    rooms: dict = {}
    monkeypatch.setattr(api, "get_room", lambda cid: rooms.setdefault(cid, {}), raising=False)
    room = rooms.setdefault("c_state", {})
    room["active_tasks"] = {
        "t1": {
            "task_id": "t1",
            "status": "running",
            "planned_agents": ["mirror_truth"],
            "completed_agents": [],
            "current_agent": "mirror_truth",
            "agent_runs": {"mirror_truth": {"status": "done"}},
        }
    }
    response = TestClient(api.app).get(
        "/api/aspasia/state", params={"client_id": "c_state", "offset": 0, "limit": 5}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    # Uç sözleşmesi: anahtarlar AYNEN korunur (API-BÖLME 6).
    assert {
        "registry", "run", "budget", "pricing", "quota", "anomalies",
        "calls", "call_count", "call_binding", "call_window",
    } <= set(body)
    # Yürütücü yokken kayıt defteri UYDURULMAZ; koşu görünümü odadan okunur.
    assert body["registry"] == []
    assert body["run"]["task_id"] == "t1" and body["run"]["current"] == "mirror_truth"
    assert set(body["quota"]) == {"groq", "cerebras"}
    assert body["call_count"] == len(body["calls"]) <= 5
    assert body["call_window"]["offset"] == 0 and body["call_window"]["limit"] == 5


def test_build_state_payload_clamps_window_and_prefers_executor_gateway():
    from backend.services.aspasia_state import build_state_payload

    class _Gateway:
        call_log: list = []

    class _Executor:
        agents = {"mirror_truth": object(), "osint": object()}
        llm_gateway = _Gateway()

    chief = object()  # yürütücü varken şefin ağ geçidi KULLANILMAZ
    payload = build_state_payload(
        room={}, executor=_Executor(), chief_gateway=chief, offset=-3, limit=-1
    )
    assert payload["registry"] == ["mirror_truth", "osint"]
    assert payload["call_window"]["offset"] == 0 and payload["call_window"]["limit"] == 0
    assert payload["calls"] == [] and payload["call_count"] == 0
