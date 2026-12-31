"""GENESIS G2.1 — Pineal Deterministic Intelligence çekirdeği (0 LLM, 0 dış ağ).

Sözleşme:
    * ZeroLLMGatewayGuard: deterministik hatta hiçbir LLM çağrısına izin vermez.
    * ZeroEgressGuard: analiz sırasında dış ağ bağlantısını (socket/HTTP) engeller.
    * Yedi dalga motoru + TimingForensics + FollowerAudit + ThemeCluster +
      PsychodynamicDepth + LifeRupture + EvidenceGraph + kanonik EvidenceItem
      mühürlemesi (deterministik ``ev_<20hex>`` kimlikler) tek akışta koşar.
    * 0 doğrulanabilir gözlem varsa ``status="halted_evidence"`` döner; sahte
      başarı üretilmez. ``full_llm`` hattının ``halted_evidence`` davranışına
      dokunulmaz.
"""

from __future__ import annotations

import hashlib
import json
import socket
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from agent_core.domain.evidence_models import EvidenceItem
from agent_core.engines.pillar_orchestrator import PillarOrchestrator
from agent_core.lifecycle.pipeline import analyze_life_rupture
from agent_core.services.change_tracker import build_snapshot, diff_snapshots
from agent_core.services.follower_audit import audit_followers
from agent_core.services.graph_builder import build_evidence_graph
from agent_core.services.psychodynamic_depth import analyze_depth
from agent_core.services.theme_cluster import cluster_texts
from agent_core.services.timing_forensics import analyze_timing
from agent_core.utils.post_normalize import extract_post_texts

__all__ = [
    "COMPLETION_POLICY_DETERMINISTIC",
    "DeterministicModeViolationError",
    "ZeroEgressGuard",
    "ZeroLLMGatewayGuard",
    "run_deterministic_intelligence",
]

COMPLETION_POLICY_DETERMINISTIC = "deterministic_intelligence_v1"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})


class DeterministicModeViolationError(RuntimeError):
    """Deterministik hatta LLM çağrısı veya dış ağ çıkışı denendiğinde fırlar."""


class ZeroLLMGatewayGuard:
    """Deterministik modda tüm LLM geçidi çağrılarını sert biçimde reddeder."""

    def __init__(self) -> None:
        self.call_count = 0

    def _deny(self, method: str) -> None:
        self.call_count += 1
        raise DeterministicModeViolationError(
            f"LLM_FORBIDDEN_IN_DETERMINISTIC_MODE:{method}"
        )

    async def query(self, *args: Any, **kwargs: Any) -> Any:
        self._deny("query")

    async def query_json(self, *args: Any, **kwargs: Any) -> Any:
        self._deny("query_json")

    async def query_json_chain(self, *args: Any, **kwargs: Any) -> Any:
        self._deny("query_json_chain")

    async def chat(self, *args: Any, **kwargs: Any) -> Any:
        self._deny("chat")

    def capable_chain(self, *args: Any, **kwargs: Any) -> list[str]:
        return []


@contextmanager
def ZeroEgressGuard(*, allow_loopback: bool = False) -> Iterator[dict[str, int]]:
    """Analiz süresince tüm dış ağ (socket.connect / create_connection) çıkışlarını engeller."""
    stats = {"blocked_attempts": 0}
    orig_create_connection = socket.create_connection
    orig_connect = socket.socket.connect

    def _is_loopback(addr: Any) -> bool:
        if not allow_loopback:
            return False
        host = addr[0] if isinstance(addr, tuple) and addr else ""
        return str(host) in _LOOPBACK_HOSTS

    def _guarded_create_connection(address: Any, *args: Any, **kwargs: Any) -> Any:
        if _is_loopback(address):
            return orig_create_connection(address, *args, **kwargs)
        stats["blocked_attempts"] += 1
        raise DeterministicModeViolationError(
            f"EGRESS_FORBIDDEN_IN_DETERMINISTIC_MODE:{address}"
        )

    def _guarded_connect(self_sock: socket.socket, address: Any) -> Any:
        if _is_loopback(address):
            return orig_connect(self_sock, address)
        stats["blocked_attempts"] += 1
        raise DeterministicModeViolationError(
            f"EGRESS_FORBIDDEN_IN_DETERMINISTIC_MODE:{address}"
        )

    socket.create_connection = _guarded_create_connection  # type: ignore[assignment]
    socket.socket.connect = _guarded_connect  # type: ignore[method-assign]
    try:
        yield stats
    finally:
        socket.create_connection = orig_create_connection  # type: ignore[assignment]
        socket.socket.connect = orig_connect  # type: ignore[method-assign]


def _deterministic_evidence_id(
    source_engine: str,
    epistemic_type: str,
    content: str,
    provenance_refs: list[str],
) -> str:
    raw = json.dumps(
        {
            "engine": source_engine,
            "type": epistemic_type,
            "content": content,
            "refs": sorted(provenance_refs),
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return "ev_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def _canonical_sha256(payload: Any) -> str:
    raw = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _make_item(
    *,
    source_engine: str,
    epistemic_type: str,
    content: str,
    provenance_refs: list[str],
    epistemic_note: str,
    observed_at: datetime,
    scope: dict[str, Any] | None = None,
    source_metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ev_id = _deterministic_evidence_id(source_engine, epistemic_type, content, provenance_refs)
    item = EvidenceItem(
        evidence_id=ev_id,
        source_engine=source_engine,
        epistemic_type=epistemic_type,  # type: ignore[arg-type]
        content=content,
        provenance_refs=provenance_refs,
        observed_at=observed_at,
        scope={**(scope or {}), "note": epistemic_note},
        source_metrics=source_metrics or {},
    )
    return item.model_dump(mode="json")


async def run_deterministic_intelligence(
    target_profile: dict[str, Any] | None,
    *,
    visual_evidence: dict[str, Any] | None = None,
    previous_snapshot: dict[str, Any] | None = None,
    subject_id: str = "deterministic_target",
    now: datetime | None = None,
) -> dict[str, Any]:
    """LLM'siz, dış ağsız, bit-düzeyinde tekrarlanabilir deterministik analiz koşar."""
    profile = dict(target_profile or {}) if isinstance(target_profile, dict) else {}
    moment = (now or datetime(2026, 1, 1, tzinfo=timezone.utc)).astimezone(timezone.utc)
    llm_guard = ZeroLLMGatewayGuard()

    posts_raw = profile.get("posts") or []
    texts = extract_post_texts(posts_raw)
    bio = str(profile.get("bio") or "").strip()
    post_times = [str(t) for t in (profile.get("post_times") or []) if t]
    posts_meta = [m for m in (profile.get("posts_meta") or []) if isinstance(m, dict)]
    frames = (
        list(visual_evidence.get("frames") or [])
        if isinstance(visual_evidence, dict)
        else []
    )
    followers = profile.get("followers_count", profile.get("followers"))
    following = profile.get("following_count", profile.get("following"))

    has_any_input = bool(texts or bio or post_times or frames or followers is not None)
    if not has_any_input:
        return {
            "status": "halted_evidence",
            "halted_reason": "NO_GROUNDED_OBSERVATIONS",
            "execution_mode": "deterministic",
            "epistemic_scope": "deterministic_observation_only",
            "completion_policy": COMPLETION_POLICY_DETERMINISTIC,
            "llm_calls": llm_guard.call_count,
            "egress_blocked_attempts": 0,
            "wave_engines": {},
            "life_rupture": None,
            "timing_forensics": None,
            "follower_audit": None,
            "theme_cluster": None,
            "psychodynamic_depth": None,
            "evidence_graph": None,
            "change_report": None,
            "evidence_chain": [],
            "canonical_chain_sha256": _canonical_sha256([]),
        }

    with ZeroEgressGuard() as egress_stats:
        # 1) 7 Dalga Motoru
        orchestrator = PillarOrchestrator()
        wave_bundle = await orchestrator.run({"target_profile": profile})

        # 2) Zaman forensiği, takipçi denetimi, tema kümeleme, psikodinamik derinlik
        timing_res = analyze_timing(post_times) if post_times else None
        follower_res = (
            audit_followers(followers, following, posts_meta).model_dump(mode="json")
            if followers is not None
            else None
        )
        theme_res = cluster_texts(([bio] if bio else []) + texts)
        depth_res = analyze_depth({
            "target_profile": profile,
            "visual_evidence": visual_evidence or {},
            "timing_forensics": timing_res or {},
            "follower_audit": follower_res or {},
        })

        # 3) Yaşam Kırılması
        rupture_report = analyze_life_rupture(
            profile,
            visual_evidence=visual_evidence,
            frequency_map=wave_bundle.get("frequency_map"),
            strata_map=wave_bundle.get("strata_map"),
            subject_id=subject_id,
            now=moment,
        ).model_dump(mode="json")

        moment_iso = moment.isoformat().replace("+00:00", "Z")
        if isinstance(rupture_report, dict) and "computed_at" in rupture_report:
            rupture_report["computed_at"] = moment_iso

        # 4) Kanonik Kanıt Zinciri (ev_<20hex>)
        evidence_chain: list[dict[str, Any]] = []
        base_ref = f"profile:{subject_id}"

        if texts:
            evidence_chain.append(
                _make_item(
                    source_engine="corpus_ingest",
                    epistemic_type="observation",
                    content=f"{len(texts)} gönderi metni doğrulandı ve normalize edildi.",
                    provenance_refs=[f"{base_ref}:posts:{len(texts)}"],
                    epistemic_note="Doğrudan girdi korpusundan okundu.",
                    observed_at=moment,
                    scope={"kind": "corpus", "count": len(texts)},
                )
            )
        if bio:
            evidence_chain.append(
                _make_item(
                    source_engine="profile_bio",
                    epistemic_type="observation",
                    content=f"Profil biyografisi mevcut ({len(bio)} karakter).",
                    provenance_refs=[f"{base_ref}:bio"],
                    epistemic_note="Özne profil beyanı (bio).",
                    observed_at=moment,
                    scope={"kind": "bio"},
                )
            )

        wave_map = {
            "frequency": wave_bundle.get("frequency_map") or {},
            "seismos": wave_bundle.get("seismos_map") or {},
            "void": wave_bundle.get("void_map") or {},
            "strata": wave_bundle.get("strata_map") or {},
            "gravity": wave_bundle.get("gravity_map") or {},
            "pulse": wave_bundle.get("pulse_map") or {},
            "key": wave_bundle.get("key_synthesis") or {},
        }
        for payload in wave_map.values():
            if isinstance(payload, dict) and "computed_at" in payload:
                payload["computed_at"] = moment_iso
        for eng_name, payload in wave_map.items():
            if not isinstance(payload, dict):
                continue
            status_val = str(payload.get("status") or "INSUFFICIENT_DATA")
            note = str(payload.get("machine_note") or f"{eng_name}: {status_val}")
            ep_type = "absence" if status_val == "INSUFFICIENT_DATA" else "observation"
            evidence_chain.append(
                _make_item(
                    source_engine=eng_name,
                    epistemic_type=ep_type,
                    content=note,
                    provenance_refs=[f"wave:{eng_name}:{status_val}"],
                    epistemic_note=f"7-Dalga deterministik motor ölçümü ({status_val}).",
                    observed_at=moment,
                    scope={"kind": "wave_engine", "status": status_val},
                )
            )

        if timing_res:
            evidence_chain.append(
                _make_item(
                    source_engine="timing_forensics",
                    epistemic_type="observation",
                    content=str(timing_res.get("machine_note") or f"Zaman örneklemi: {timing_res.get('samples', 0)}"),
                    provenance_refs=[f"timing:samples:{timing_res.get('samples', 0)}"],
                    epistemic_note="Deterministik zaman forensiği hesabı.",
                    observed_at=moment,
                    scope={"kind": "timing_forensics"},
                )
            )

        if follower_res and follower_res.get("verdict_code") != "insufficient":
            evidence_chain.append(
                _make_item(
                    source_engine="follower_audit",
                    epistemic_type="observation",
                    content=f"Takipçi denetimi: {follower_res.get('verdict')} (ER={follower_res.get('engagement_rate')})",
                    provenance_refs=[f"follower_audit:{follower_res.get('verdict_code')}"],
                    epistemic_note="Deterministik etkileşim oranı hesabı.",
                    observed_at=moment,
                    scope={"kind": "follower_audit"},
                )
            )

        lr_status = str(rupture_report.get("status") or "INSUFFICIENT_BASELINE")
        evidence_chain.append(
            _make_item(
                source_engine="life_rupture",
                epistemic_type="absence" if lr_status in ("INSUFFICIENT_BASELINE", "NO_TARGET_WINDOW") else "observation",
                content=f"Yaşam Kırılması: {lr_status} · {rupture_report.get('decision_summary', '')}",
                provenance_refs=[f"life_rupture:{lr_status}:families={rupture_report.get('family_count', 0)}"],
                epistemic_note="Boylamsal çok-eksenli sapma ölçümü (kök neden UNKNOWN).",
                observed_at=moment,
                scope={"kind": "life_rupture", "status": lr_status},
            )
        )

        graph_res = build_evidence_graph(
            evidence_chain,
            {"username": subject_id},
        ).model_dump(mode="json")

        change_res = None
        if isinstance(previous_snapshot, dict):
            prev_snap = build_snapshot(
                previous_snapshot.get("evidence_chain") or [],
                task_id=str(previous_snapshot.get("task_id") or "prev"),
            )
            cur_snap = build_snapshot(evidence_chain, task_id=subject_id)
            change_res = diff_snapshots(prev_snap, cur_snap).model_dump(mode="json")

    grounded_obs = sum(1 for item in evidence_chain if item.get("epistemic_type") == "observation")
    final_status = "completed" if grounded_obs > 0 else "halted_evidence"

    return {
        "status": final_status,
        "halted_reason": None if final_status == "completed" else "NO_GROUNDED_OBSERVATIONS",
        "execution_mode": "deterministic",
        "epistemic_scope": "deterministic_observation_only",
        "completion_policy": COMPLETION_POLICY_DETERMINISTIC,
        "llm_calls": llm_guard.call_count,
        "egress_blocked_attempts": egress_stats["blocked_attempts"],
        "wave_engines": wave_map,
        "life_rupture": rupture_report,
        "timing_forensics": timing_res,
        "follower_audit": follower_res,
        "theme_cluster": theme_res,
        "psychodynamic_depth": depth_res,
        "evidence_graph": graph_res,
        "change_report": change_res,
        "evidence_chain": evidence_chain,
        "canonical_chain_sha256": _canonical_sha256(evidence_chain),
    }
