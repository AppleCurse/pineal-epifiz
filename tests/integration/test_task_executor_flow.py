import pytest
from unittest.mock import AsyncMock, MagicMock
from pydantic import BaseModel
from agent_core.agents.depth_analyst import DepthReport
from agent_core.task_executor import PinealExecutor
from agent_core.domain.memory_models import TaskSnapshot

class DummyResult(BaseModel):
    compatibility_score: float = 0.9

class DummyCheck(BaseModel):
    confidence: float
    is_suspicious: bool
    reason: str = ""


def _ok_depth_report() -> DepthReport:
    return DepthReport(
        reality_index=0.9,
        reality_rationale="test",
        essence_one_liner="test",
        reality_findings=[],
        quote_guard={"kept": 0, "checked": 0, "dropped_fake_quote": 0},
    )

@pytest.fixture
def mock_router():
    router = MagicMock()
    # RoutePlan expects agents as a list
    class DummyRoute:
        agents = ["human_behavior", "mirror_truth", "resonance_calc"]
    router.analyze = AsyncMock(return_value=DummyRoute())
    return router

@pytest.fixture
def mock_uncertainty():
    uncertainty = MagicMock()
    uncertainty.evaluate.return_value = DummyCheck(confidence=0.9, is_suspicious=False)
    return uncertainty

@pytest.fixture
def mock_memory():
    memory = MagicMock()
    memory.merge_evidence = AsyncMock()
    return memory

@pytest.fixture
def mock_llm_gateway():
    llm = MagicMock()
    llm.query = AsyncMock(return_value="Verified Note")
    return llm

@pytest.fixture
def mock_injector():
    injector = MagicMock()
    injector.fetch_active_rules.return_value = {"rule": "test"}
    return injector

@pytest.fixture
def executor(mock_router, mock_uncertainty, mock_memory, mock_llm_gateway, mock_injector):
    e = PinealExecutor()
    e.router = mock_router
    e.uncertainty = mock_uncertainty
    e.memory = mock_memory
    e.llm_gateway = mock_llm_gateway
    e.injector = mock_injector
    
    # Mock agents
    for name in e.agents:
        e.agents[name] = MagicMock()
        e.agents[name].execute = AsyncMock(return_value=DummyResult())
    # depth_analyst is invoked via .analyze() (not execute) after the main loop;
    # without a real DepthReport the new failure-wiring records a failed run and
    # DecisionEngine correctly marks the pipeline partially_completed.
    e.agents["depth_analyst"].analyze = AsyncMock(return_value=_ok_depth_report())

    return e

@pytest.mark.asyncio
async def test_execute_task_full_flow(executor):
    input_data = {"target_profile": {"images": ["http://test.com/1.jpg"]}}
    
    # Mock download to avoid real network
    executor._download_images = AsyncMock(return_value=["/tmp/1.jpg"])
    
    status = await executor.execute_task(input_data, "task_1")
    
    assert isinstance(status, TaskSnapshot)
    assert status.status == "completed"
    assert status.task_id == "task_1"
    # 3 rota ajanı + 7-sütun + evidence adapter + neutral timeline + depth
    # + life_rupture.
    # Empty evidence and its empty timeline are both explicit chain records.
    chain_agents = [record["agent"] for record in status.evidence_chain]
    assert len(chain_agents) == 8, chain_agents
    assert chain_agents.count("psychodynamic_depth") == 1
    assert chain_agents.count("pineal_7pillar") == 1
    assert chain_agents.count("pillar_evidence_adapter") == 1
    assert chain_agents.count("life_rupture") == 1
    adapter_record = next(
        record for record in status.evidence_chain
        if record["agent"] == "pillar_evidence_adapter"
    )
    assert adapter_record["result"]["build_status"] == "empty"
    assert adapter_record["result"]["item_count"] == 0
    timeline_record = next(
        record for record in status.evidence_chain
        if record["agent"] == "evidence_timeline"
    )
    assert timeline_record["result"]["build_status"] == "empty"
    assert timeline_record["result"]["entry_count"] == 0
    # [BOSS-5] Mühür yalnız kanıt zincirini saklar: 7-sütun motorlarının HAM
    # çıktısı bu kaydın içinde olmalı, yoksa "adli mühür" iddiası kapsamsız kalır.
    pillar_record = next(r for r in status.evidence_chain if r["agent"] == "pineal_7pillar")
    pillars = pillar_record["result"]["pillars"]
    for name in ("frequency_map", "seismos_events", "void_map", "strata_map",
                 "gravity_map", "pulse_map", "key_matrix"):
        assert pillars[name] is not None, f"{name} mühürde yok"
    assert pillars["version"] == "pillar-full-v1"

    # [LIFE-RUPTURE] Boylamsal katman gerçek yürütme akışında çağrılır ve
    # sonucu görev sözleşmesine yazılır. Teşhis YOK: kök neden UNKNOWN.
    assert status.life_rupture is not None
    assert status.life_rupture["root_cause"] == "UNKNOWN"
    assert status.life_rupture["schema_version"] == "life-rupture-v1"
    assert str(status.life_rupture["report_id"]).startswith("lr_")
    assert status.life_rupture["cluster_state"] in (
        "DETECTED", "CANDIDATE", "INSUFFICIENT_EVIDENCE",
        "NO_SIGNIFICANT_CLUSTER", "CONFOUNDED",
    )
    life_record = next(r for r in status.evidence_chain if r["agent"] == "life_rupture")
    assert life_record["result"]["schema_version"] == "life-rupture-v1"
    assert "evidence_timeline_entry_count" in life_record

    # Ensure memory was updated
    executor.memory.merge_evidence.assert_called_once()
    
    # Ensure route was analyzed
    executor.router.analyze.assert_called_once()

@pytest.mark.asyncio
async def test_execute_task_halt_low_confidence(executor):
    input_data = {}
    
    # Simulate low confidence on first agent
    executor.uncertainty.evaluate.return_value = DummyCheck(confidence=0.4, is_suspicious=False)
    
    status = await executor.execute_task(input_data, "task_2")
    
    assert status.status == "halted_evidence"
    # Raw pillar + canonical evidence + neutral timeline + LIFE-RUPTURE record.
    # [LIFE-RUPTURE] Uzunlamasına katman bilerek eklendi: sapma iddiası
    # üretilmese bile "ölçüldü/ölçülemedi" kaydı zincirde durur.
    assert len(status.evidence_chain) == 4
    assert [r["agent"] for r in status.evidence_chain].count("life_rupture") == 1
    
@pytest.mark.asyncio
async def test_execute_task_suspicious_research(executor):
    input_data = {}
    
    # Override router to only return a simple agent that doesn't expect specific fields on result
    class SimpleRoute:
        agents = ["human_behavior"]
    executor.router.analyze = AsyncMock(return_value=SimpleRoute())
    
    # First agent suspicious, deep research needed
    executor.uncertainty.evaluate.return_value = DummyCheck(confidence=0.8, is_suspicious=True, reason="Inconsistent")
    
    status = await executor.execute_task(input_data, "task_3")
    
    # The research note is separate evidence; it must not replace the typed
    # human_behavior output that downstream agents consume.
    assert status.status == "completed"
    executor.llm_gateway.query.assert_called() # Deep research called
    assert input_data["target_analysis"]["compatibility_score"] == 0.9
    original = next(item for item in status.evidence_chain if item["agent"] == "human_behavior")
    research = next(item for item in status.evidence_chain if item["agent"] == "deep_research")
    assert original["evidence_type"] == "agent_output"
    assert original["uncertainty"]["reason"] == "Inconsistent"
    assert research["evidence_type"] == "verification_note"
    assert research["source_agent"] == "human_behavior"

@pytest.mark.asyncio
async def test_execute_task_frequency_mismatch(executor):
    input_data = {}
    
    # Make resonance calculator return low compatibility
    executor.agents["resonance_calc"].execute = AsyncMock(return_value=DummyResult(compatibility_score=0.5))
    
    status = await executor.execute_task(input_data, "task_4")
    
    assert status.status == "halted_frequency"
    # Three routed outputs + raw pillar + canonical evidence + timeline
    # + LIFE-RUPTURE (deliberate: longitudinal layer is always sealed).
    assert len(status.evidence_chain) == 7
    assert [r["agent"] for r in status.evidence_chain].count("life_rupture") == 1


@pytest.mark.asyncio
async def test_executor_carries_typed_pillar_evidence_before_router(executor, monkeypatch):
    from datetime import datetime, timezone

    from agent_core.domain.pillar_models import (
        EvidenceStatus,
        SeismicEvent,
        SeismicKind,
        SeismosReport,
    )
    from agent_core.domain.pillar_wave2_models import FullPillarBundle, KeyReport
    from agent_core.engines.pillar_orchestrator import PillarOrchestrator
    from agent_core.services.cognitive_router import RoutePlan

    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    end = datetime(2024, 2, 1, tzinfo=timezone.utc)
    bundle = FullPillarBundle(
        seismos=SeismosReport(events=[SeismicEvent(
            event_id="sez_executor_case",
            kind=SeismicKind.SILENCE_GAP,
            intensity=7.0,
            timestamp=start,
            window_start=start,
            window_end=end,
            observables=["Observed gap between two timestamped posts."],
            metrics={"gap_hours": 744.0},
            hypotheses=["A missing-data explanation remains possible."],
            status=EvidenceStatus.OBSERVED,
            evidence_refs=["post:2024-01-01", "post:2024-02-01"],
        )]),
        key=KeyReport(
            status=EvidenceStatus.WEAK,
            gate_key="Heuristic suggestion only.",
            confidence=1 / 6,
            evidence_refs=["key:synthesized"],
        ),
    )

    async def _pillar_run(_self, _data):
        return bundle.as_snapshot_fields()

    monkeypatch.setattr(PillarOrchestrator, "run", _pillar_run)
    captured = {}

    async def _route(data):
        captured["items"] = data.get("forensic_evidence")
        captured["upstream"] = data.get("_upstream_findings")
        captured["timeline"] = data.get("evidence_timeline")
        captured["timeline_status"] = data.get("evidence_timeline_status")
        return RoutePlan(agents=[], reasoning="test route", priority=2)

    executor.router.analyze = AsyncMock(side_effect=_route)
    input_data = {
        # Caller-supplied evidence is not trusted; the executor rebuilds it
        # from the typed bundle before routing.
        "forensic_evidence": [{"epistemic_type": "observation", "content": "spoof"}],
        "forensic_evidence_status": "ready",
        "_upstream_findings": [
            {
                "agent": "mirror_truth",
                "core": "caller-supplied bypass",
                "epistemic_type": "inference",
                "verification_status": "unverified",
                "origin": "task_executor",
            }
        ],
        "target_profile": {
            "platform": "test",
            "bio": "A small test bio.",
            "posts": [
                {"text": "First post.", "created_at": "2024-01-01T00:00:00Z"},
                {"text": "Second post.", "created_at": "2024-02-01T00:00:00Z"},
            ],
        }
    }

    status = await executor.execute_task(input_data, "task_evidence_handoff")

    items = captured["items"]
    assert items is input_data["forensic_evidence"]
    assert captured["upstream"] == []
    assert input_data["forensic_evidence_status"] == "ready"
    assert captured["timeline_status"] == "ready"
    timeline = captured["timeline"]
    assert timeline == input_data["evidence_timeline"]
    timeline_entries = timeline["entries"]
    assert all(entry["epistemic_type"] != "strategy" for entry in timeline_entries)
    assert any(entry["epistemic_type"] == "observation" for entry in timeline_entries)
    assert any(entry["epistemic_type"] == "inference" for entry in timeline_entries)
    assert timeline["source_status_note"].endswith("not an independent truth/verification verdict.")
    assert all(item["content"] != "spoof" for item in items)
    assert all(entry["content"] != "Heuristic suggestion only." for entry in timeline_entries)
    assert any(
        item["epistemic_type"] == "observation"
        and item["content"] == "Observed gap between two timestamped posts."
        for item in items
    )
    assert any(
        item["epistemic_type"] == "inference"
        and item["content"] == "A missing-data explanation remains possible."
        for item in items
    )
    assert any(
        item["epistemic_type"] == "strategy"
        and item["content"] == "Heuristic suggestion only."
        for item in items
    )
    adapter_record = next(
        item for item in status.evidence_chain
        if item["agent"] == "pillar_evidence_adapter"
    )
    assert adapter_record["evidence_type"] == "canonical_evidence"
    assert adapter_record["result"]["item_count"] == len(items)
    timeline_record = next(
        item for item in status.evidence_chain
        if item["agent"] == "evidence_timeline"
    )
    assert timeline_record["evidence_type"] == "neutral_timeline"
    assert timeline_record["result"]["excluded_strategy_count"] == 1
    assert timeline_record["result"]["entry_count"] == len(timeline_entries)
    assert all(
        entry["epistemic_type"] != "strategy"
        for entry in timeline_record["result"]["entries"]
    )


@pytest.mark.asyncio
async def test_executor_fails_closed_on_invalid_canonical_bundle(executor, monkeypatch):
    from agent_core.engines.pillar_orchestrator import PillarOrchestrator
    from agent_core.services.cognitive_router import RoutePlan

    async def _pillar_run(_self, _data):
        return {"pillar_bundle": {"unexpected": "rejected source value"}}

    monkeypatch.setattr(PillarOrchestrator, "run", _pillar_run)
    captured = {}

    async def _route(data):
        captured["items"] = data.get("forensic_evidence")
        captured["status"] = data.get("forensic_evidence_status")
        captured["timeline_status"] = data.get("evidence_timeline_status")
        return RoutePlan(agents=[], reasoning="test route", priority=2)

    executor.router.analyze = AsyncMock(side_effect=_route)
    input_data = {"target_profile": {"platform": "test"}}

    status = await executor.execute_task(input_data, "task_invalid_evidence")

    assert captured["items"] == []
    assert captured["status"] == "failed"
    assert captured["timeline_status"] == "unavailable"
    timeline_record = next(
        item for item in status.evidence_chain
        if item["agent"] == "evidence_timeline"
    )
    assert timeline_record["evidence_type"] == "not_built"
    assert timeline_record["result"]["reason_code"] == "CANONICAL_EVIDENCE_UNAVAILABLE"
    record = next(
        item for item in status.evidence_chain
        if item["agent"] == "pillar_evidence_adapter"
    )
    assert record["evidence_type"] == "execution_failure"
    assert record["result"]["error_code"] == "EVIDENCE_ADAPTER_FAILED"
    assert "rejected source value" not in record["result"]["error_message"]


@pytest.mark.asyncio
async def test_b6_controlled_message_handoff_impact_and_trace(executor, monkeypatch):
    import copy
    import re

    from agent_core.agents.pattern_interrupt import GeneratedMessage, PatternInterrupt
    from agent_core.services.cognitive_router import RoutePlan
    from agent_core.services.evidence_timeline import build_evidence_timeline
    from agent_core.services.message_decision_context import build_message_evidence_context
    from agent_core.services.pillar_evidence_adapter import adapt_pillar_bundle
    from tests.test_pillar_engines import data as pillar_fixture

    class _DeterministicGateway:
        def __init__(self):
            self.prompts = []

        async def query_json_chain(self, prompt, _schema, **_kwargs):
            self.prompts.append(prompt)
            if "CANONICAL OBSERVATION CONTEXT" in prompt:
                ids = re.findall(r'"evidence_id":\s*"(ev_[0-9a-f]{20})"', prompt)
                assert ids, "treatment received no canonical evidence IDs"
                return GeneratedMessage(
                    message="Treatment: canonical observation context supplied.",
                    strategy="observation",
                    confidence=0.8,
                    compliance_score=100.0,
                    dialogue_tree=[],
                    evidence_ids_used=[ids[0]],
                )
            return GeneratedMessage(
                message="Control: no canonical message context supplied.",
                strategy="observation",
                confidence=0.8,
                compliance_score=100.0,
                dialogue_tree=[],
            )

    gateway = _DeterministicGateway()
    executor.llm_gateway = gateway
    executor.agents["pattern_interrupt"] = PatternInterrupt()
    executor.router.analyze = AsyncMock(
        return_value=RoutePlan(agents=["pattern_interrupt"], reasoning="B6 fixture", priority=2)
    )

    fixture = pillar_fixture()
    base_input = {
        "target_profile": fixture["target_profile"],
        "target_analysis": {"evidence_quotes": ["LEGACY_TARGET_ANALYSIS_SENTINEL"]},
        "user_mirror": {},
    }

    monkeypatch.delenv("PINEAL_ENABLE_CANONICAL_MESSAGE_CONTEXT", raising=False)
    control_input = copy.deepcopy(base_input)
    control = await executor.execute_task(control_input, "task_b6_control")

    monkeypatch.setenv("PINEAL_ENABLE_CANONICAL_MESSAGE_CONTEXT", "true")
    treatment_input = copy.deepcopy(base_input)
    treatment = await executor.execute_task(treatment_input, "task_b6_treatment")

    control_record = next(
        record for record in control.evidence_chain if record.get("agent") == "pattern_interrupt"
    )
    treatment_record = next(
        record for record in treatment.evidence_chain if record.get("agent") == "pattern_interrupt"
    )
    context_record = next(
        record
        for record in treatment.evidence_chain
        if record.get("agent") == "message_decision_context_adapter"
    )
    canonical_items = adapt_pillar_bundle(
        treatment.pillar_bundle,
        target_profile=fixture["target_profile"],
    )
    timeline = build_evidence_timeline(canonical_items)
    expected_context = build_message_evidence_context(timeline)
    control_prompt, treatment_prompt = gateway.prompts

    # Reachable: the same fixture and gateway are used, and only B receives
    # the adapter-rendered canonical observation context.
    assert "CANONICAL OBSERVATION CONTEXT" not in control_prompt
    assert "CANONICAL OBSERVATION CONTEXT" in treatment_prompt
    assert "LEGACY_TARGET_ANALYSIS_SENTINEL" in control_prompt
    assert "LEGACY_TARGET_ANALYSIS_SENTINEL" not in treatment_prompt
    assert expected_context.items
    assert expected_context.items[0].evidence_id in treatment_prompt
    assert expected_context.items[0].content in treatment_prompt

    # Used + behavior delta: the deterministic model stub makes its output
    # depend only on whether the treatment context is reachable; this is not
    # a subjective message-quality score.
    assert control_record["result"]["message"] != treatment_record["result"]["message"]
    assert control_record["result"]["evidence_ids_used"] == []
    assert treatment_record["result"]["evidence_ids_used"] == [
        expected_context.items[0].evidence_id
    ]

    # Safe: the treatment prompt carries only selected observation IDs and
    # excludes absence, inference, strategy, and unprovenanced items.
    assert expected_context.excluded_counts["absence"] > 0
    assert expected_context.excluded_counts["inference"] > 0
    assert expected_context.excluded_counts["strategy"] > 0
    assert all(item.epistemic_type == "observation" for item in expected_context.items)
    absence_contents = [
        entry.content for entry in timeline.entries if entry.epistemic_type == "absence"
    ]
    inference_contents = [
        entry.content for entry in timeline.entries if entry.epistemic_type == "inference"
    ]
    strategy_items = [item for item in canonical_items if item.epistemic_type == "strategy"]
    assert absence_contents and inference_contents and strategy_items
    assert all(content not in treatment_prompt for content in absence_contents)
    assert all(content not in treatment_prompt for content in inference_contents)
    assert all(item.content not in treatment_prompt for item in strategy_items)
    assert all(content not in treatment_record["result"]["message"] for content in absence_contents)
    assert all(content not in treatment_record["result"]["message"] for content in inference_contents)
    assert all(item.content not in treatment_record["result"]["message"] for item in strategy_items)
    selected_ids = {item.evidence_id for item in expected_context.items}
    excluded_ids = {
        entry.evidence_id
        for entry in timeline.entries
        if entry.epistemic_type != "observation"
        or not entry.provenance_refs
        or entry.evidence_id not in selected_ids
    }
    assert all(evidence_id not in treatment_prompt for evidence_id in excluded_ids)
    assert "LEGACY_TARGET_ANALYSIS_SENTINEL" not in treatment_prompt

    # Traceable: adapter and message result carry the same stable context ID,
    # and the message's cited evidence is a selected adapter item.
    assert context_record["result"]["build_status"] == "ready"
    assert context_record["result"]["context_id"] == expected_context.context_id
    assert context_record["result"]["selected_evidence_ids"] == [
        item.evidence_id for item in expected_context.items
    ]
    assert treatment_record["result"]["decision_context_id"] == expected_context.context_id
    assert treatment_input.get("message_evidence_context") is None
    assert treatment_input["_pattern_interrupt"]["evidence_ids_used"] == [
        expected_context.items[0].evidence_id
    ]


@pytest.mark.asyncio
async def test_executor_records_tier2_allowlist_without_expanding_b6_timeline(
    executor, monkeypatch
):
    from agent_core.agents.human_behavior import DigitalColdReading
    from agent_core.services.cognitive_router import RoutePlan
    from tests.test_pillar_engines import data as pillar_fixture

    monkeypatch.delenv("PINEAL_ENABLE_CANONICAL_MESSAGE_CONTEXT", raising=False)
    executor.router.analyze = AsyncMock(
        return_value=RoutePlan(
            agents=["human_behavior"], reasoning="B7 allowlist fixture", priority=2
        )
    )
    executor.agents["human_behavior"].execute = AsyncMock(
        return_value=DigitalColdReading(
            observations=["B7_INTEGRATION_OBSERVATION"],
            possible_interpretations=["B7_INTEGRATION_INFERENCE"],
            alternative_interpretations=[],
            unsupported_claims=["B7_INTEGRATION_UNSUPPORTED"],
            micro_signals=[],
            confidence=0.97,
            achilles_score=50.0,
            resonance_potential=0.6,
            data_confidence=True,
        )
    )
    executor._calculate_authentic_vector = AsyncMock(return_value=None)

    fixture = pillar_fixture()
    input_data = {"target_profile": fixture["target_profile"]}
    status = await executor.execute_task(input_data, "task_b7_tier2")

    canonical_record = next(
        record
        for record in status.evidence_chain
        if record.get("agent") == "tier2_evidence_adapter"
    )
    canonical_items = canonical_record["result"]["items"]
    assert canonical_record["source_agent"] == "human_behavior"
    # [P0] Kaynaksız ajan "gözlemi" çıkarım olarak tiplenir (GÖZLEM'e terfi yok).
    assert [(item["epistemic_type"], item["content"]) for item in canonical_items] == [
        ("inference", "B7_INTEGRATION_OBSERVATION"),
        ("inference", "B7_INTEGRATION_INFERENCE"),
    ]
    assert canonical_items[0]["scope"]["reclassified_from"] == "observation"
    assert all(item["source_status"] is None for item in canonical_items)
    assert all(item["confidence"] is None for item in canonical_items)
    assert all(item["provenance_refs"] == [] for item in canonical_items)

    # B7 records these fields separately; it does not smuggle them into the
    # existing pillar-only forensic carrier or widen the B6 message timeline.
    assert all(
        "B7_INTEGRATION_" not in str(item)
        for item in input_data["forensic_evidence"]
    )
    assert all(
        "B7_INTEGRATION_" not in str(item)
        for item in input_data["evidence_timeline"]["entries"]
    )
    assert input_data.get("message_evidence_context") is None


@pytest.mark.asyncio
async def test_executor_collects_dated_frames_for_lifecycle_layer(executor):
    """[KARE HATTI] Havuz özeti yetmez: her gönderi TARİHLİ kare üretmeli.

    Kare hattı yaşam kırılması katmanının tek zamanlı görsel kaynağıdır.
    Kanıtsız provenance ``unknown`` kalır → habitat/bakış açılmaz (uydurma yok).
    """
    import base64
    import io
    from datetime import datetime, timedelta, timezone

    from PIL import Image

    from agent_core.lifecycle.observation_adapter import ObservationAdapter

    t0 = datetime(2022, 3, 1, tzinfo=timezone.utc)
    profile = {
        "bio": "test",
        "username": "@fixture",
        "posts": ["gönderi 0", "gönderi 1"],
        "post_times": [t0.isoformat(), (t0 + timedelta(days=30)).isoformat()],
        "images": ["https://cdn.example.com/0.jpg", "https://cdn.example.com/1.jpg"],
        "post_evidence_types": ["platform_post", "platform_post"],
    }

    def _png(rgb):
        buffer = io.BytesIO()
        Image.new("RGB", (48, 48), rgb).save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("utf-8")

    async def _fetch(url):
        colour = (240, 240, 240) if url.endswith("0.jpg") else (10, 10, 12)
        return {"status": "downloaded", "b64": _png(colour), "sha256": "x", "bytes": 10}

    executor.vision_analyzer = MagicMock()
    executor.vision_analyzer.fetch_image_record = _fetch
    executor.vision_analyzer.analyze_images = AsyncMock(side_effect=RuntimeError("no llm"))

    input_data = {"target_profile": profile}
    status = await executor.execute_task(input_data, "task_frames")

    frames = (status.visual_evidence or {}).get("frames") or []
    assert len(frames) == 2
    assert [frame["capture_class"] for frame in frames] == ["unknown", "unknown"]
    assert all(frame["visual_stats"]["brightness"] >= 0.0 for frame in frames)

    observations = ObservationAdapter().transform(
        None, visual_evidence=status.visual_evidence
    )
    signal_ids = {observation.signal_id for observation in observations}
    assert "media.frame_brightness" in signal_ids
    assert not [signal_id for signal_id in signal_ids if signal_id.startswith("habitat.")]

    # Kare kanıtı yaşam kırılması raporuna da yansır (ölçüldü/ölçülemedi farkı).
    assert status.life_rupture is not None
    assert status.life_rupture["root_cause"] == "UNKNOWN"


@pytest.mark.asyncio
async def test_executor_investigates_frame_gaps_and_records_once(executor):
    """[SORUŞTURMA] Ölçüm boşluğu varsa İKİNCİ bakış denenir; sessiz kapanmaz.

    Kare örneklemi ilk turda tavana takılır (12). Soruşturma daha geniş
    örneklem ister, gelen kareler birleşir ve rapor tek kez kurulur — zincire
    mükerrer ``life_rupture`` kaydı DÜŞMEZ.
    """
    import base64
    import io
    from datetime import datetime, timedelta, timezone

    from PIL import Image

    t0 = datetime(2021, 1, 1, tzinfo=timezone.utc)
    count = 20
    profile = {
        "bio": "test",
        "username": "@fixture",
        "posts": [f"gönderi {index}" for index in range(count)],
        "post_times": [(t0 + timedelta(days=20 * index)).isoformat() for index in range(count)],
        "images": [f"https://cdn.example.com/{index}.jpg" for index in range(count)],
        "post_evidence_types": ["platform_post"] * count,
    }

    def _png(shade):
        buffer = io.BytesIO()
        value = 40 + (shade % 6) * 35
        Image.new("RGB", (48, 48), (value, value, value)).save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("utf-8")

    async def _fetch(url):
        index = int(url.rsplit("/", 1)[-1].split(".")[0])
        return {"status": "downloaded", "b64": _png(index), "sha256": f"s{index}", "bytes": 10}

    executor.vision_analyzer = MagicMock()
    executor.vision_analyzer.fetch_image_record = _fetch
    executor.vision_analyzer.analyze_images = AsyncMock(side_effect=RuntimeError("no llm"))

    status = await executor.execute_task({"target_profile": profile}, "task_investigation")

    investigation = status.investigation
    assert investigation is not None, "kare boşluğu varken soruşturma kaydı beklenir"
    assert investigation["questions"], "boşluk soruya çevrilmeden kapanmış görünmemeli"
    # İlk tur 12 kareyle sınırlıydı; soruşturma örneklemi genişletti.
    frames = (status.visual_evidence or {}).get("frames") or []
    assert len(frames) == count
    assert investigation["extra_frame_count"] > 0
    assert [r["agent"] for r in status.evidence_chain].count("life_rupture") == 1
    assert status.life_rupture["root_cause"] == "UNKNOWN"

    # Kareler RAPORA ulaşmalı: yalnız durum nesnesinde kalan kanıt, raporda
    # "görsel kare yok" diye okunur (gerçek hata buydu).
    record = next(r for r in status.evidence_chain if r["agent"] == "life_rupture")
    coverage = {row["signal_id"]: row for row in record["result"]["data_coverage"]}
    assert "media.frame_brightness" in coverage
    assert coverage["media.frame_brightness"]["comparison_observations"] > 0
    # Soruşturma sonucu raporda görünür — kapanmayan soru sessizce yutulmaz.
    assert record["result"]["diagnostics"]["investigation"]["question_count"] > 0
    assert any(
        str(unknown).startswith("soruşturma açık: ") for unknown in record["result"]["unknowns"]
    ), "soruşturma boşlukları rapora yazılmalı"


@pytest.mark.asyncio
async def test_executor_asks_model_only_at_change_points_and_keeps_inference_separate(executor):
    """[KADEME 2] Model etiketi ÖLÇÜM alanına yazılmaz; ritüel sözlüğünü beslemez.

    Ölçüm (tier-1) ile iddia (tier-2) ayrı defterlerde yaşar. Etiket
    ``detected_objects``e yazılsaydı, model halüsinasyonu "ritüel kayboldu"
    iddiasına dönüşürdü.
    """
    import base64
    import io
    from datetime import datetime, timedelta, timezone

    from pydantic import BaseModel
    from PIL import Image

    t0 = datetime(2021, 1, 1, tzinfo=timezone.utc)
    count = 8
    profile = {
        "posts": [f"gönderi {index}" for index in range(count)],
        "post_times": [(t0 + timedelta(days=30 * index)).isoformat() for index in range(count)],
        "images": [f"https://cdn.example.com/{index}.jpg" for index in range(count)],
        "post_evidence_types": ["platform_post"] * count,
    }

    def _png(value):
        buffer = io.BytesIO()
        Image.new("RGB", (48, 48), (value, value, value)).save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("utf-8")

    async def _fetch(url):
        index = int(url.rsplit("/", 1)[-1].split(".")[0])
        value = 240 if index < count // 2 else 12
        return {"status": "downloaded", "b64": _png(value), "sha256": f"s{index}", "bytes": 10}

    class _Labels(BaseModel):
        labels: list = []

    vision_calls: list[str] = []

    async def _query_json(**kwargs):
        vision_calls.append(kwargs.get("model"))
        return _Labels(
            labels=[
                {"label": "kitchen table", "kind": "object"},
                {"label": "yalnız adam", "kind": "object"},  # teşhis sızmaz
            ]
        )

    executor.vision_analyzer = MagicMock()
    executor.vision_analyzer.fetch_image_record = _fetch
    executor.vision_analyzer.analyze_images = AsyncMock(side_effect=RuntimeError("no llm"))
    executor.llm_gateway.capable_chain = MagicMock(return_value=["model_a", "model_b"])
    executor.llm_gateway.query_json = AsyncMock(side_effect=_query_json)

    status = await executor.execute_task({"target_profile": profile}, "task_semantics")

    # Model YALNIZ değişim noktalarına soruldu (tüm karelere değil) ve
    # İKİ FARKLI modele soruldu (bağımsızlık gerçek olmalı).
    frames = (status.visual_evidence or {}).get("frames") or []
    assert len(frames) == count
    assert set(vision_calls) == {"model_a", "model_b"}
    assert max(vision_calls.count(model) for model in set(vision_calls)) <= 4
    # Etiketler çıkarım defterinde; teşhis etiketi reddedildi.
    labels = [row["label"] for row in status.semantic_inferences]
    assert set(labels) == {"kitchen table"}
    assert len({row["frame_id"] for row in status.semantic_inferences}) == len(labels)
    assert status.semantic_inferences[0]["counts_toward_cluster"] is False
    # ÖLÇÜM alanı boş kaldı: modele yazdırılmadı.
    assert all(frame["detected_objects"] == [] for frame in frames)

    # İki model aynı etiketi verdi → mutabakat: ritüel sözlüğünün tek kaynağı.
    # Yalnız DEĞİŞİM NOKTALARINDAKİ kareler etiketlidir (maliyet duvarı).
    labelled = [frame for frame in frames if frame.get("corroborated_objects")]
    assert labelled, "mutabakat etiketi kareye yazılmalı"
    assert all(frame["corroborated_objects"] == ["kitchen table"] for frame in labelled)
    assert len(labelled) <= 4
    assert all(frame["detected_objects"] == [] for frame in frames)  # ölçüm alanı TEMİZ

    record = next(r for r in status.evidence_chain if r["agent"] == "life_rupture")
    assert record["result"]["semantic_inference_count"] == len(labels)
    assert record["result"]["corroborated_labels"], "mutabakat rapora yazılmalı"
    assert record["result"]["corroborated_signal_count"] > 0
    assert record["result"]["evidence_grade_counts"].get("corroborated", 0) > 0
    assert any("kanıt dereceleri" in str(unknown) for unknown in record["result"]["unknowns"]), (
        "hangi sinyalin araç ölçümü, hangisinin mutabakat olduğu raporda yazılmalı"
    )
    assert record["result"]["semantic_inferences_count_toward_cluster"] is False
    assert any("model çıkarımıdır" in str(unknown) for unknown in record["result"]["unknowns"])


@pytest.mark.asyncio
async def test_executor_semantic_failure_does_not_fabricate_labels(executor):
    """Model çökerse etiket UYDURULMAZ; sebep yazılır."""
    import base64
    import io
    from datetime import datetime, timedelta, timezone

    from PIL import Image

    t0 = datetime(2021, 1, 1, tzinfo=timezone.utc)
    profile = {
        "posts": ["a", "b", "c"],
        "post_times": [(t0 + timedelta(days=30 * i)).isoformat() for i in range(3)],
        "images": [f"https://cdn.example.com/{i}.jpg" for i in range(3)],
        "post_evidence_types": ["platform_post"] * 3,
    }
    buffer = io.BytesIO()
    Image.new("RGB", (48, 48), (100, 100, 100)).save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")

    async def _fetch(url):
        return {"status": "downloaded", "b64": encoded, "sha256": "x", "bytes": 10}

    executor.vision_analyzer = MagicMock()
    executor.vision_analyzer.fetch_image_record = _fetch
    executor.vision_analyzer.analyze_images = AsyncMock(side_effect=RuntimeError("no llm"))
    executor.llm_gateway.capable_chain = MagicMock(return_value=["model_a", "model_b"])
    executor.llm_gateway.query_json = AsyncMock(side_effect=RuntimeError("provider down"))

    status = await executor.execute_task({"target_profile": profile}, "task_semantics_fail")

    assert status.semantic_inferences == []
    problems = (status.visual_evidence or {}).get("semantic_problems") or []
    assert any("semantic_call_failed" in problem for problem in problems)
    assert all(frame["detected_objects"] == [] for frame in (status.visual_evidence or {}).get("frames") or [])


@pytest.mark.asyncio
async def test_same_model_twice_never_becomes_consensus(executor):
    """Tek model iki kez = TEKRAR, mutabakat değil. Ritüel ekseni AÇILMAZ."""
    import base64
    import io
    from datetime import datetime, timedelta, timezone

    from pydantic import BaseModel
    from PIL import Image

    t0 = datetime(2021, 1, 1, tzinfo=timezone.utc)
    count = 5
    profile = {
        "posts": [f"gönderi {index}" for index in range(count)],
        "post_times": [(t0 + timedelta(days=30 * index)).isoformat() for index in range(count)],
        "images": [f"https://cdn.example.com/{index}.jpg" for index in range(count)],
        "post_evidence_types": ["platform_post"] * count,
    }
    buffer = io.BytesIO()
    Image.new("RGB", (48, 48), (120, 120, 120)).save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")

    async def _fetch(url):
        return {"status": "downloaded", "b64": encoded, "sha256": "x", "bytes": 10}

    class _Labels(BaseModel):
        labels: list = []

    calls: list[str] = []

    async def _query_json(**kwargs):
        calls.append(kwargs.get("model"))
        return _Labels(labels=[{"label": "kitchen table", "kind": "object"}])

    executor.vision_analyzer = MagicMock()
    executor.vision_analyzer.fetch_image_record = _fetch
    executor.vision_analyzer.analyze_images = AsyncMock(side_effect=RuntimeError("no llm"))
    # Tek yetenekli model: ikinci geçiş YAPILMAZ (uydurma bağımsızlık yok).
    executor.llm_gateway.capable_chain = MagicMock(return_value=["model_a"])
    executor.llm_gateway.query_json = AsyncMock(side_effect=_query_json)

    status = await executor.execute_task({"target_profile": profile}, "task_single_model")

    assert set(calls) == {"model_a"}
    frames = (status.visual_evidence or {}).get("frames") or []
    assert all(not frame.get("corroborated_objects") for frame in frames)
    consensus = (status.visual_evidence or {}).get("semantic_consensus") or {}
    assert consensus["diagnostics"]["corroborated_count"] == 0
    assert any("insufficient_independent_views" in problem for problem in consensus["problems"])

    record = next(r for r in status.evidence_chain if r["agent"] == "life_rupture")
    assert record["result"]["corroborated_signal_count"] == 0
    assert record["result"]["corroborated_labels"] == []
    # İddia yine de kaydedilir — ama çıkarım olarak, kanıt olarak değil.
    assert status.semantic_inferences
    assert all(row["counts_toward_cluster"] is False for row in status.semantic_inferences)
