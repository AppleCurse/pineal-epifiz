"""FAZ B · B4 — GERÇEK İLİŞKİ GRAFI (kanıttan).

Bugün `HolographicResonanceMesh.svelte` → `generateNodes()` **rastgele** düğüm
üretiyor: arayüzdeki örgü bir süs, veriyle ilgisi yok. Bu modül o örgüyü
besleyecek GERÇEK grafi kurar.

Kurallar (projenin dürüstlük sözleşmesiyle birebir aynı):
- Düğüm yalnız KANITTAN doğar: hedef, kaynak sunucu (provenance host),
  çıkarıcı motor (source_engine), gözlem günü. Tahmin/örnek düğüm YOKTUR.
- Kenar yalnız birlikte-geçme (co-occurrence) ilişkisidir: aynı kanıt
  kaydında birlikte görünen iki varlık bağlanır. Ağırlık = tekrar sayısı.
- Kanıt yoksa graf BOŞTUR (`available=False` + sebep). Boş graf için arayüz
  uydurma düğüm çizmez.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Iterable, Sequence
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["GraphNode", "GraphEdge", "EvidenceGraph", "build_evidence_graph"]

_MAX_NODES = 60
_MAX_EDGES = 200

_HOST_RE = re.compile(r"^(?:www\.)?(?P<host>[^:/?#]+)")


class GraphNode(BaseModel):
    id: str
    label: str
    kind: str  # target | host | engine | day
    weight: float = 0.0
    evidence_count: int = 0
    model_config = ConfigDict(extra="forbid")


class GraphEdge(BaseModel):
    source: str
    target: str
    weight: float = 1.0
    relation: str = "co_occurrence"
    model_config = ConfigDict(extra="forbid")


class EvidenceGraph(BaseModel):
    available: bool = False
    reason: str | None = None
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    node_count: int = 0
    edge_count: int = 0
    #: En çok kanıt taşıyan düğümler (UI vurgusu için).
    top_nodes: list[str] = Field(default_factory=list)
    machine_note: str = ""
    model_config = ConfigDict(extra="forbid")


_INTERNAL_REF_PREFIXES = (
    "post:",
    "void:",
    "corpus_tokens:",
    "gravity:",
    "strata:",
    "seismos:",
    "pulse:",
    "key:",
    "frequency:",
    "frame:",
    "wave_",
    "post_",
    "fr_",
    "ev_",
)


def _host_of(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    low = raw.lower()
    if low.startswith(_INTERNAL_REF_PREFIXES):
        return ""
    if "://" not in raw:
        # İç referans şemaları (`motor:anahtar`) alan adı DEĞİLDİR
        first_seg = raw.split("/", 1)[0]
        if ":" in first_seg and "." not in first_seg.split(":", 1)[0]:
            return ""
        raw = "https://" + raw
    try:
        host = (urlsplit(raw).hostname or "").lower()
    except ValueError:
        return ""
    host = host[4:] if host.startswith("www.") else host
    if "." not in host and host != "localhost":
        return ""
    return host


def _iter_evidence(evidence: Any) -> Iterable[dict]:
    """Kanıt zinciri düz liste, `{"evidence": [...]}` veya `result.items` zarfı olabilir."""
    if isinstance(evidence, dict):
        if isinstance(evidence.get("items"), list):
            evidence = evidence["items"]
        else:
            evidence = evidence.get("evidence") or evidence.get("evidence_chain") or []
    if not isinstance(evidence, Sequence) or isinstance(evidence, (str, bytes)):
        return []
    out: list[dict] = []
    for entry in evidence:
        if not isinstance(entry, dict):
            continue
        res_obj = entry.get("result")
        if isinstance(res_obj, dict) and isinstance(res_obj.get("items"), list):
            out.extend(x for x in res_obj["items"] if isinstance(x, dict))
        elif isinstance(entry.get("items"), list) and "content" not in entry and "provenance_refs" not in entry:
            out.extend(x for x in entry["items"] if isinstance(x, dict))
        else:
            out.append(entry)
    return out


def build_evidence_graph(
    evidence: Any,
    target_profile: dict | None = None,
    *,
    max_nodes: int = _MAX_NODES,
    max_edges: int = _MAX_EDGES,
) -> EvidenceGraph:
    """Kanıt zincirinden gerçek ilişki grafı kurar.

    Hiçbir düğüm uydurulmaz: graf yalnız kanıtın KENDİ alanlarından
    (provenance_refs, source_engine, observed_at, scope) doğar.
    """
    items = list(_iter_evidence(evidence))
    if not items:
        return EvidenceGraph(
            available=False,
            reason="no_evidence",
            machine_note="GRAF: kanıt yok — düğüm üretilmedi (uydurma örgü yok).",
        )

    profile = target_profile or {}
    target_label = str(profile.get("username") or profile.get("name") or "").strip()
    if not target_label:
        target_label = "target"
    target_id = f"target:{target_label.lstrip('@').lower()}"

    node_hits: Counter[str] = Counter()
    node_meta: dict[str, dict[str, Any]] = {}
    pair_hits: Counter[tuple[str, str]] = Counter()

    def _add(node_id: str, label: str, kind: str) -> None:
        node_hits[node_id] += 1
        node_meta.setdefault(node_id, {"id": node_id, "label": label, "kind": kind})

    _add(target_id, target_label, "target")

    for item in items:
        engine = str(item.get("source_engine") or item.get("agent") or "").strip()
        engine_id = f"engine:{engine.lower()}" if engine else ""

        hosts: list[str] = []
        for ref in (item.get("provenance_refs") or []):
            host = _host_of(str(ref))
            if host:
                hosts.append(host)

        observed = str(item.get("observed_at") or "").strip()
        day_id = ""
        if len(observed) >= 10 and observed[:4].isdigit():
            day_id = f"day:{observed[:10]}"

        members = [target_id]
        if engine_id:
            _add(engine_id, engine, "engine")
            members.append(engine_id)
        for host in dict.fromkeys(hosts):
            host_id = f"host:{host}"
            _add(host_id, host, "host")
            members.append(host_id)
        if day_id:
            _add(day_id, observed[:10], "day")
            members.append(day_id)

        for member in members[1:]:
            pair = (target_id, member) if target_id < member else (member, target_id)
            pair_hits[pair] += 1
        for i in range(1, len(members)):
            for j in range(i + 1, len(members)):
                a, b = sorted((members[i], members[j]))
                pair_hits[(a, b)] += 1

    if not node_hits:
        return EvidenceGraph(
            available=False,
            reason="no_nodes",
            machine_note="GRAF: kanıttan düğüm çıkarılamadı.",
        )

    all_ranked = sorted(node_hits.items(), key=lambda kv: (-kv[1], kv[0]))
    ranked = all_ranked[:max_nodes]
    # [GENESIS G1.3] Merkez `target` düğümü bütçe kırpmasında ASLA düşürülmez.
    if max_nodes >= 1 and target_id in node_hits and all(nid != target_id for nid, _ in ranked):
        ranked = ranked[:-1] + [(target_id, node_hits[target_id])]
    keep = {node_id for node_id, _ in ranked}
    nodes = [
        GraphNode(
            **node_meta[node_id],
            weight=round(float(count), 3),
            evidence_count=int(count),
        )
        for node_id, count in ranked
    ]
    edges = [
        GraphEdge(source=a, target=b, weight=round(float(count), 3))
        for (a, b), count in sorted(pair_hits.items(), key=lambda kv: (-kv[1], kv[0]))
        if a in keep and b in keep
    ][:max_edges]

    top = [n.id for n in sorted(nodes, key=lambda n: -n.weight)[:5]]
    return EvidenceGraph(
        available=True,
        reason=None,
        nodes=nodes,
        edges=edges,
        node_count=len(nodes),
        edge_count=len(edges),
        top_nodes=top,
        machine_note=(
            f"GRAF: {len(nodes)} düğüm / {len(edges)} kenar "
            f"({len(items)} kanıt kaydından)."
        ),
    )


_NON_EVIDENCE_TYPES = frozenset({"terminal_reject"})


def graph_from_task_memory(memory_payload: Any, target_profile: dict | None = None) -> EvidenceGraph:
    """`CanonicalMemory.get_task_memory` çıktısından graf (API köprüsü).

    [SESSİZ RET 2026-11-11] Depoya yazılan TERMİNAL RET kaydı
    (`type="terminal_reject"`) kanıt DEĞİLDİR: "platform desteklenmiyor" gibi
    bir reddi tek "düğüm" gibi çizmek, olmayan bir ilişki örgüsü gösterirdi
    (ölçüldü: 1 düğüm + available=true). Operasyonel kayıt süzülür; graf yine
    yalnız gerçek kanıttan doğar. Ret nedeni API katmanında AYRICA raporlanır.
    """
    evidence: Any = memory_payload
    if isinstance(memory_payload, dict):
        evidence = memory_payload.get("evidence") or memory_payload.get("evidence_chain")
    items = [
        item
        for item in _iter_evidence(evidence)
        if not (isinstance(item, dict) and str(item.get("type") or "") in _NON_EVIDENCE_TYPES)
    ]
    return build_evidence_graph(items, target_profile)
