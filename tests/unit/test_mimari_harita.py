"""MİMARİ KANIT HARİTASI sözleşmesi — harita koddan sapamaz, kanıtsız parça giremez.

``docs/MIMARI_HARITA.md`` yeni geliştiricinin/ajanın "hangi parça nerede, kim
kimi tetikliyor, nasıl kanıtlı?" sorusuna tek cevabıdır. Bu testler:

  * haritanın kaynak koddan yeniden üretildiğinde AYNI çıktığını (bayat değil),
  * defterdeki HER yeteneğin, yürütücüdeki HER ajanın, HER kapının ve HER arayüz
    dosyasının haritada olduğunu ve en az bir testle kanıtlandığını,
  * ana tetikleme zincirlerinin kodda kopmadığını,
  * kullanıcının adını koyduğu parçaların (MemoryCrystal, HindsightMemory,
    ChangeTracker, PolicyKernel, MinorGate, Vault) bulunabilir olduğunu

denetler. Elle yazılmış sayı yoktur: beklenen kümeler canlı kaynaktan okunur.
"""

from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "mimari_harita.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("mimari_harita", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("mimari_harita", module)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def mh():
    return _load_module()


@pytest.fixture(scope="module")
def graph(mh):
    return mh.build_graph()


@pytest.fixture(scope="module")
def report(mh):
    return mh.load_report()


def test_committed_map_is_fresh(mh, graph, report):
    md, js = mh.render(graph, report)
    assert mh.DOC_PATH.read_text(encoding="utf-8") == md, (
        "docs/MIMARI_HARITA.md bayat — yeniden üretin: python scripts/mimari_harita.py"
    )
    assert mh.JSON_PATH.read_text(encoding="utf-8") == js, (
        "docs/mimari_harita.json bayat — yeniden üretin: python scripts/mimari_harita.py"
    )


def test_readme_map_summary_is_fresh_and_visible(mh, graph, report):
    """README, haritanın canlı özetini (sayılar + katman diyagramı + hızlı bulucu)
    taşır; bir parça eklenince özet bayatlarsa bu test kırmızı yanar."""
    readme = mh.README_PATH.read_text(encoding="utf-8")
    block = mh.to_readme_block(graph, report)
    assert mh.README_START in readme and mh.README_END in readme
    assert mh.readme_with_block(readme, block) == readme, (
        "README.md harita özeti bayat — yeniden üretin: python scripts/mimari_harita.py"
    )
    # Özet tam haritayla AYNI sayıları taşır (tek kaynak, iki görünüm).
    md, _ = mh.render(graph, report)
    for row in mh._counts_rows(graph, report):
        assert row in block and row in md
    assert "```mermaid" in block
    assert "docs/MIMARI_HARITA.md" in block
    assert "mimari_harita.py nerede" in block and "mimari_harita.py dogrula" in block
    for concept in mh.CONCEPTS:
        assert f"| {concept} |" in block
    for chain in mh.CHAINS.values():
        assert f"| {chain['baslik']} |" in block


def test_invariants_hold(mh, graph, report):
    errors = mh.invariants(graph, report)
    assert errors == [], "\n".join(errors)


def test_every_registered_capability_is_mapped_and_proven(graph):
    from agent_core.capabilities.registry import CapabilityRegistry, bootstrap

    live = {cap.id for cap in bootstrap(CapabilityRegistry())}
    mapped = {n.title for n in graph.nodes.values() if n.kind == "yetenek"}
    assert live and mapped == live
    for cap_id in sorted(live):
        node = graph.nodes[f"yetenek:{cap_id}"]
        assert node.static_proofs, f"{cap_id}: hiçbir test bu yeteneği hedeflemiyor"
        assert all((ROOT / f).is_file() for f in node.static_proofs)
        # Koşucu her yeteneği tek yoldan koşar; çocuk kilidi her yeteneği korur.
        assert node.id in graph.outgoing("agent_core.capabilities.runner")
        assert node.id in graph.outgoing("kapi:minor")


def test_every_executor_agent_is_mapped_and_proven(graph):
    """Ajan kümesi yürütücünün GERÇEK ``self.agents`` tablosundan; rafla çapraz denetim."""
    import importlib

    from agent_core.task_executor import PinealExecutor

    mapped = {n.title: n for n in graph.nodes.values() if n.kind == "ajan"}
    rack = PinealExecutor._AGENT_RACK_MAP
    # Rafta kendi slotu olan her anahtar haritada bir ajandır…
    assert {key for key, slot in rack.items() if slot} <= set(mapped)
    # …ve koşulsuz her ajanın raf kaydı vardır (slotlu ya da açıkça None).
    assert {k for k, n in mapped.items() if not n.extra["kosullu"]} <= set(rack)
    for key, node in sorted(mapped.items()):
        assert node.static_proofs, f"ajan {key}: hiçbir test sınıfını hedeflemiyor"
        assert node.id in graph.outgoing("agent_core.task_executor")
        module = importlib.import_module(node.extra["modul"])
        assert hasattr(module, node.extra["sinif"]), f"ajan {key}: sınıf modülde yok"


def test_every_policy_gate_is_mapped_and_proven(graph):
    from agent_core.capabilities.policy import BUILTIN_GATES, MANAGED_GATE_FLAGS

    for gate in sorted(set(BUILTIN_GATES) | set(MANAGED_GATE_FLAGS) | {"minor"}):
        node = graph.nodes.get(f"kapi:{gate}")
        assert node is not None, f"kapı {gate} haritada yok"
        assert node.static_proofs, f"kapı {gate}: kullanan test yok"


@pytest.mark.parametrize(
    "query, expected_module",
    [
        ("memory_crystal", "agent_core.services.memory_crystal"),
        ("hindsight_memory", "agent_core.services.hindsight_memory"),
        ("change_tracker", "agent_core.services.change_tracker"),
        ("policy", "agent_core.capabilities.policy"),
        ("minor_gate", "agent_core.safety.minor_gate"),
        ("vault_gate", "agent_core.scraper.vault_gate"),
    ],
)
def test_named_components_are_findable_and_proven(mh, graph, query, expected_module):
    hits = mh.find_nodes(graph, query)
    assert hits and hits[0].id == expected_module
    node = hits[0]
    assert node.layer in {"hafiza", "kapi"}
    assert node.static_proofs
    assert mh.verify_command(node, {}).startswith("pytest -q tests/")


def test_svelte_surface_is_fully_mapped(graph):
    src = ROOT / "frontend" / "src"
    svelte = {
        p.relative_to(ROOT).as_posix()
        for p in src.rglob("*.svelte")
        if "__tests__" not in p.parts
    }
    mapped = {n.id for n in graph.nodes.values() if n.kind == "ui"}
    assert svelte <= mapped
    for uid in sorted(svelte):
        node = graph.nodes[uid]
        assert node.static_proofs or node.extra.get("dolayli_kanit"), f"{uid}: render/kaynak kanıtı yok"


def test_routes_come_from_the_live_fastapi_table(graph):
    from backend.api import app

    live = {
        (method, route.path)
        for route in app.routes
        if getattr(route, "endpoint", None) is not None and route.path.startswith(("/api", "/ws"))
        for method in (getattr(route, "methods", None) or {"WS"})
        if method not in {"HEAD", "OPTIONS"}
    }
    mapped = {(r["yontem"], r["yol"]) for r in graph.routes}
    assert mapped == live


def test_chains_are_real_code_edges(mh, graph):
    for cid, chain in mh.CHAINS.items():
        for a, b in chain["kenarlar"]:
            assert b in graph.outgoing(a), f"zincir {cid}: {a} → {b} kodda yok"


def test_runtime_exemptions_are_justified(mh):
    for nid, reason in mh.RUNTIME_EXEMPT.items():
        assert len(reason.strip()) >= 30, f"{nid}: muafiyet gerekçesi yetersiz"


def test_no_hand_written_counts_in_generator():
    """Üretici sayı sabitlemez: '14 ajan', '28 yetenek' gibi ifadeler kaynakta yok."""
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = node.value.lower()
            for word in ("ajan", "yetenek", "uç", "modül", "kapı"):
                for number in ("14 ", "15 ", "28 ", "84 ", "89 "):
                    assert number + word not in text, f"elle sayı: {node.value!r}"


def test_cli_lookup_prints_card(mh, capsys):
    assert mh.main(["nerede", "memory_crystal"]) == 0
    out = capsys.readouterr().out
    assert "agent_core/services/memory_crystal.py" in out
    assert "Kim tetikler" in out and "Doğrula" in out
