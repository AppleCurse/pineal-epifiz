#!/usr/bin/env python3
"""MİMARİ KANIT HARİTASI — "hangi parça nerede, kim kimi tetikliyor, nasıl kanıtlı?"

Bu betik sistemin TEK gezilebilir haritasını **koddan** üretir; elle yazılmış
bir düğüm, kenar ya da sayı yoktur. Yeni bir geliştirici (ya da kod ajanı)
haritaya bakarak şu dört soruyu cevaplar:

  1. NEREDE?        — her modül / ajan / yetenek / kapı / arayüz bileşeni hangi dosyada?
  2. KİM TETİKLER?  — onu kim çağırıyor (gelen kenarlar)?
  3. NEYİ TETİKLER? — o kimi çağırıyor (giden kenarlar)?
  4. NASIL KANITLI? — hangi test onun GERÇEKTEN çalıştığını gösteriyor; tek komutla
                      nasıl yeniden doğrulanır?

Doğruluk kaynakları (hiçbiri tahmin değildir):

  * Modüller + "kim kimi çağırır"  → ``agent_core/`` ve ``backend/`` AST import grafiği
                                      (fonksiyon içi yerel importlar dahil).
  * Ajanlar                         → ``PinealExecutor.__init__`` içindeki ``self.agents`` tablosu (AST).
  * Yetenekler + kapıları           → ``capabilities.registry.bootstrap()`` (gerçek defter).
  * Kapılar                         → ``policy.BUILTIN_GATES`` + ``policy.MANAGED_GATE_FLAGS``.
  * HTTP uçları                     → ``backend.api.app.routes`` (FastAPI'nin GERÇEK rota tablosu).
  * Arayüz → uç                     → ``frontend/src`` içindeki ``/api/...`` yolları.
  * Yetenek kimliğiyle çağrı        → kodda geçen kimlik dizesi (``"sensor.x.twscrape"`` gibi).

Kanıt seviyeleri:

  * **S1 · statik**       — bir test modülü import ediyor / yetenek kimliğini ya da uç
                            yolunu çağırıyor / kapı adını kullanıyor.
  * **S2 · çalışma zamanı** — modülün FONKSİYON GÖVDESİ bir testin koşusu sırasında
                            gerçekten yürüdü (``coverage --cov-context=test``; yalnız
                            ``import`` edilmiş olmak sayılmaz).
  * **S3 · uçtan uca**    — S2, uçtan uca (gerçek boru hattı) testlerinin içinde.
  * **Bağlantı kanıtı**   — bir kenarın iki ucu AYNI testin koşusunda birlikte yürüdü.

Not: ``reports/mimari_kanit.json`` türetilmiş veridir; ham ``.coverage.mimari``
dosyası depoya eklenmez ve ``--kanit-kos`` ile yenilenir.

Kullanım::

    python scripts/mimari_harita.py                 # docs/MIMARI_HARITA.md + docs/mimari_harita.json üret
    python scripts/mimari_harita.py --check         # bayat mı + değişmezler (CI)
    python scripts/mimari_harita.py --kanit .coverage [--yaz]
                                                    # çalışma zamanı kanıtını ölç (CI: --cov-context=test)
    python scripts/mimari_harita.py --kanit-kos     # tüm testleri bağlamla koş + raporu yaz (yerel)
    python scripts/mimari_harita.py nerede memory_crystal
    python scripts/mimari_harita.py dogrula sensor.identity.maigret

Çıkış kodları: 0 temiz · 1 değişmez ihlali · 3 bayat çıktı.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

DOC_PATH = REPO / "docs" / "MIMARI_HARITA.md"
JSON_PATH = REPO / "docs" / "mimari_harita.json"
REPORT_PATH = REPO / "reports" / "mimari_kanit.json"

SKIP_DIRS = {"__pycache__", "node_modules", "dist", ".venv", "archive"}
PY_ROOTS = ("agent_core", "backend")

#: Uçtan uca (S3) sayılan test dosyaları: gerçek sınıflar + gerçek FastAPI
#: uçlarıyla boru hattını MOCK'SUZ ya da sahte LLM ile koşturanlar.
E2E_TEST_FILES = (
    "tests/integration/test_pipeline_e2e_wiring.py",
    "tests/integration/test_holistic_e2e.py",
    "tests/integration/test_critical_paths.py",
    "tests/integration/test_task_executor_flow.py",
    "tests/test_six_stamps_integration.py",
)
E2E_TEST_DIRS = ("tests/e2e/",)

#: Haritanın kendi sözleşme testi KANIT SAYILMAZ (döngüsel olurdu: haritayı
#: kurarken her modülü import eder / adlarını anar).
SELF_TESTS = frozenset({"tests/unit/test_mimari_harita.py"})

#: Ana zincirler: sistemin "kim kimi tetikler" omurgası. Her kenar (a) kodda
#: statik olarak var olmalı, (b) çalışma zamanında iki ucu AYNI testte birlikte
#: yürümüş olmalıdır (bağlantı kanıtı). Biri koparsa CI kırmızı yanar.
CHAINS: Dict[str, Dict[str, Any]] = {
    "analiz": {
        "baslik": "Analiz akışı: API → yürütücü → rota → ajanlar → doğrulama kapısı",
        "kenarlar": [
            ("backend.api", "agent_core.task_executor"),
            ("agent_core.task_executor", "agent_core.services.cognitive_router"),
            ("agent_core.task_executor", "ajan:osint_investigator"),
            ("agent_core.task_executor", "ajan:autonomous_verifier"),
            ("ajan:autonomous_verifier", "agent_core.agents.autonomous_verifier"),
            ("agent_core.agents.autonomous_verifier", "agent_core.services.claim_decision_gate"),
            ("agent_core.task_executor", "agent_core.services.search_engine"),
        ],
    },
    "sutunlar": {
        "baslik": "Deterministik 7 sütun: yürütücü → orkestratör → motorlar",
        "kenarlar": [
            ("agent_core.task_executor", "agent_core.engines.pillar_orchestrator"),
            ("agent_core.engines.pillar_orchestrator", "agent_core.engines.strata_engine"),
            ("agent_core.engines.pillar_orchestrator", "agent_core.engines.void_engine"),
            ("agent_core.engines.pillar_orchestrator", "agent_core.engines.key_engine"),
        ],
    },
    "kanit_hukum": {
        "baslik": "Kanıt → iddia birleştirme → hüküm (sentez yalnız kanıt kimliğiyle)",
        "kenarlar": [
            ("agent_core.task_executor", "agent_core.services.upstream_findings"),
            ("agent_core.task_executor", "agent_core.services.claim_aggregator"),
            ("agent_core.task_executor", "agent_core.services.tier2_evidence_adapter"),
            ("agent_core.task_executor", "agent_core.services.verdict_synthesizer"),
        ],
    },
    "hafiza": {
        "baslik": "Hafıza katmanları: kristal + geriye dönük hafıza + değişim izleme",
        "kenarlar": [
            ("agent_core.task_executor", "agent_core.services.memory_crystal"),
            ("agent_core.task_executor", "agent_core.services.hindsight_memory"),
            ("agent_core.task_executor", "agent_core.services.change_tracker"),
            ("agent_core.task_executor", "agent_core.services.memory_injector"),
            ("backend.routes.forensics_and_memory", "agent_core.services.memory_crystal"),
        ],
    },
    "yetenek": {
        "baslik": "Yetenek omurgası: koşucu → defter + politika kapısı → adaptör",
        "kenarlar": [
            ("backend.routes.forensics_and_memory", "agent_core.capabilities.runner"),
            ("agent_core.capabilities.runner", "agent_core.capabilities.registry"),
            ("agent_core.capabilities.runner", "agent_core.capabilities.policy"),
            ("agent_core.capabilities.runner", "agent_core.safety.minor_gate"),
            ("agent_core.capabilities.state", "agent_core.capabilities.policy"),
        ],
    },
    "kapilar": {
        "baslik": "Güvenlik kapıları HTTP girişinde: kasa + çocuk kilidi + rıza",
        "kenarlar": [
            ("backend.api", "agent_core.scraper.vault_gate"),
            ("backend.routes.minor_gate", "agent_core.safety.minor_gate"),
            ("backend.routes.mission_runner", "agent_core.services.consent_ledger"),
        ],
    },
    "aspasia": {
        "baslik": "Aspasia sohbeti (gözlemci; karar vermez)",
        "kenarlar": [
            ("backend.api", "agent_core.aspasia.aspasia_chief"),
            ("agent_core.aspasia.aspasia_chief", "agent_core.services.verdict_synthesizer"),
        ],
    },
}


def chain_nodes(chain: Dict[str, Any]) -> List[str]:
    seen: List[str] = []
    for a, b in chain["kenarlar"]:
        for x in (a, b):
            if x not in seen:
                seen.append(x)
    return seen


#: Hızlı bulucu: sık sorulan kavram → haritadaki düğüm(ler). Yalnız ad eşlemesi;
#: konum/tetikleme/kanıt yine koddan okunur. Düğüm yoksa --check düşer.
CONCEPTS: Dict[str, List[str]] = {
    "Yürütücü (görev orkestrası)": ["agent_core.task_executor"],
    "Rota seçimi (hangi ajan koşar)": ["agent_core.services.cognitive_router"],
    "MemoryCrystal (kristal hafıza)": ["agent_core.services.memory_crystal"],
    "HindsightMemory (geriye dönük hafıza)": ["agent_core.services.hindsight_memory"],
    "ChangeTracker (değişim izleme)": ["agent_core.services.change_tracker"],
    "Kanonik hafıza": ["agent_core.services.canonical_memory"],
    "PolicyKernel (yetenek kapıları)": ["agent_core.capabilities.policy", "kapi:vault", "kapi:consent", "kapi:budget", "kapi:rate"],
    "MinorGate (çocuk kilidi)": ["agent_core.safety.minor_gate", "kapi:minor"],
    "Vault (kasa mandalı)": ["agent_core.scraper.vault_gate", "backend.services.vault_state", "kapi:vault"],
    "Rıza defteri": ["agent_core.services.consent_ledger", "kapi:consent"],
    "Yetenek koşucusu / defteri": ["agent_core.capabilities.runner", "agent_core.capabilities.registry"],
    "İddia kapısı (kanıtsız iddia engeli)": ["agent_core.services.claim_decision_gate"],
    "Hüküm sentezi": ["agent_core.services.verdict_synthesizer"],
    "LLM ağ geçidi": ["agent_core.services.llm_gateway"],
    "Arayüz kökü": ["frontend/src/App.svelte", "frontend/src/components/UnifiedPinealCockpit.svelte"],
}

#: Çalışma zamanı kanıtı (S2) BEKLENMEYEN düğümler — her biri gerekçeli.
#: Bu liste yalnız KÜÇÜLEBİLİR; yeni bir düğüm buraya gerekçesiz eklenemez
#: (``tests/unit/test_mimari_harita.py`` gerekçe uzunluğunu da denetler).
RUNTIME_EXEMPT: Dict[str, str] = {}

#: Katman kuralları — İLK eşleşen kazanır. (önek, katman kimliği)
LAYER_RULES: Tuple[Tuple[str, str], ...] = (
    ("backend/api.py", "api"),
    ("backend/routes/", "api"),
    ("backend/security/", "guvenlik"),
    ("backend/middleware/", "guvenlik"),
    ("backend/services/vault_state.py", "kapi"),
    ("backend/services/", "api_servis"),
    ("backend/", "api_servis"),
    ("agent_core/task_executor.py", "orkestrasyon"),
    ("agent_core/services/cognitive_router.py", "orkestrasyon"),
    ("agent_core/services/task_lifecycle.py", "orkestrasyon"),
    ("agent_core/services/task_routing_resolver.py", "orkestrasyon"),
    ("agent_core/services/decision_engine.py", "orkestrasyon"),
    ("agent_core/services/agent_status_tracker.py", "orkestrasyon"),
    ("agent_core/agents/", "ajan"),
    ("agent_core/shadow/", "ajan"),
    ("agent_core/capabilities/adapters_", "yetenek"),
    ("agent_core/capabilities/policy.py", "kapi"),
    ("agent_core/capabilities/state.py", "kapi"),
    ("agent_core/capabilities/egress.py", "kapi"),
    ("agent_core/capabilities/", "omurga"),
    ("agent_core/safety/", "kapi"),
    ("agent_core/legal/", "kapi"),
    ("agent_core/scraper/vault_gate.py", "kapi"),
    ("agent_core/services/consent_ledger.py", "kapi"),
    ("agent_core/services/quota_governor.py", "kapi"),
    ("agent_core/services/claim_decision_gate.py", "kapi"),
    ("agent_core/services/quote_guard.py", "kapi"),
    ("agent_core/services/net_hygiene.py", "kapi"),
    ("agent_core/services/safe_web_fetch.py", "kapi"),
    ("agent_core/services/memory_crystal.py", "hafiza"),
    ("agent_core/services/hindsight_memory.py", "hafiza"),
    ("agent_core/services/change_tracker.py", "hafiza"),
    ("agent_core/services/canonical_memory.py", "hafiza"),
    ("agent_core/services/memory_injector.py", "hafiza"),
    ("agent_core/services/response_cache.py", "hafiza"),
    ("agent_core/services/graph_builder.py", "hafiza"),
    ("agent_core/services/redis_bus.py", "hafiza"),
    ("agent_core/services/llm_gateway.py", "llm"),
    ("agent_core/services/final_routing_policy.py", "llm"),
    ("agent_core/services/provider_manager.py", "llm"),
    ("agent_core/services/unified_router.py", "llm"),
    ("agent_core/services/routed_chat.py", "llm"),
    ("agent_core/services/token_compressor.py", "llm"),
    ("agent_core/services/token_optimizer.py", "llm"),
    ("agent_core/services/threshold_calibration.py", "llm"),
    ("agent_core/services/", "servis"),
    ("agent_core/engines/", "motor"),
    ("agent_core/lifecycle/", "yasam"),
    ("agent_core/domain/", "sozlesme"),
    ("agent_core/schemas/", "sozlesme"),
    ("agent_core/aspasia/", "aspasia"),
    ("agent_core/chat/", "aspasia"),
    ("agent_core/mcp/", "mcp"),
    ("agent_core/scraper/", "sensor"),
    ("agent_core/workers/", "servis"),
    ("agent_core/nlp/", "servis"),
    ("agent_core/psychology/", "servis"),
    ("agent_core/utils/", "servis"),
    ("agent_core/", "servis"),
)

LAYERS: Dict[str, Dict[str, str]] = {
    "ui": {"ad": "Arayüz (Svelte)", "not": "Kullanıcının dokunduğu yüzey; yalnız HTTP/WebSocket ile konuşur."},
    "api": {"ad": "API (FastAPI uçları)", "not": "Her dış istek buradan girer; kasa/rıza/çocuk kilidi burada da uygulanır."},
    "guvenlik": {"ad": "HTTP güvenliği", "not": "Kimlik, hız sınırı, ara katman."},
    "api_servis": {"ad": "API servisleri", "not": "Uçların kullandığı kazıma/araştırma/durum yardımcıları."},
    "orkestrasyon": {"ad": "Orkestrasyon", "not": "Görev durum makinesi, rota, karar; ajanları sırayla tetikler."},
    "ajan": {"ad": "Ajanlar", "not": "Yürütücüye kayıtlı görev ajanları (LLM'li ya da deterministik)."},
    "motor": {"ad": "Deterministik motorlar", "not": "LLM'siz ölçüm: 7 sütun, anahtar, belirsizlik."},
    "omurga": {"ad": "Yetenek omurgası", "not": "Tek sözleşme + tek defter + tek koşucu (Capability Spine)."},
    "yetenek": {"ad": "Yetenek adaptörleri", "not": "Dış/yerel araçların tek sözleşmeye bağlanmış hâli."},
    "kapi": {"ad": "Kapılar (güvenlik/politika)", "not": "Kasa, rıza, bütçe, hız, çocuk kilidi, ENABLE_* bayrakları."},
    "hafiza": {"ad": "Hafıza katmanları", "not": "Görev hafızası, kristal, değişim izleme, anlamsal hafıza, önbellek."},
    "llm": {"ad": "LLM katmanı", "not": "Ağ geçidi, model rotası, maliyet tavanları."},
    "servis": {"ad": "Servisler", "not": "Alan servisleri (kanıt, kimlik, medya, rapor…)."},
    "yasam": {"ad": "Yaşam kırılması hattı", "not": "Zaman serisi taban çizgisi + sapma tespiti."},
    "aspasia": {"ad": "Aspasia (sohbet)", "not": "Gözlemci persona; telemetri özeti + sohbet, karar verici değildir."},
    "mcp": {"ad": "MCP / araç köprüsü", "not": "Defterdeki yetenekleri MCP araçları olarak sunar."},
    "sensor": {"ad": "Sensörler (kazıyıcı)", "not": "Instagram kazıyıcı ve oturum katmanı."},
    "sozlesme": {"ad": "Sözleşmeler (veri modelleri)", "not": "Pydantic modelleri; herkes kullanır, kimseyi tetiklemez."},
}
LAYER_ORDER = list(LAYERS)

API_PATH_RE = re.compile(r"/api/[A-Za-z0-9_\-./]*")
TS_IMPORT_RE = re.compile(r"""(?:import|export)\s+(?:[^'";]*?\sfrom\s+)?['"](\.{1,2}/[^'"]+)['"]""")
ROUTE_PARAM_RE = re.compile(r"\{[^}]*\}")


# =============================================================== yardımcılar
def rel(p: Path) -> str:
    return p.relative_to(REPO).as_posix()


def read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def module_name(path: Path) -> str:
    parts = list(path.relative_to(REPO).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def layer_of(relpath: str) -> str:
    for prefix, layer in LAYER_RULES:
        if relpath.startswith(prefix):
            return layer
    return "?"


def first_doc_line(tree: ast.AST) -> str:
    doc = ast.get_docstring(tree) if isinstance(tree, (ast.Module, ast.ClassDef, ast.FunctionDef)) else None
    if not doc:
        return ""
    line = doc.strip().splitlines()[0].strip()
    line = re.sub(r"\s+", " ", line)
    return line[:140]


def function_body_ranges(nodes: Iterable[ast.AST], *, skip_init: bool = False) -> List[Tuple[int, int]]:
    """Fonksiyon GÖVDE satır aralıkları (def satırı ve dekoratörler hariç).

    ``skip_init``: kurucu gövdesi sayılmaz — yürütücü her ajanı kurarken
    ``__init__`` zaten yürür; bu "ajan çalıştı" kanıtı DEĞİLDİR.
    """
    out: List[Tuple[int, int]] = []
    for top in nodes:
        for node in ast.walk(top):
            if skip_init and isinstance(node, ast.FunctionDef) and node.name == "__init__":
                continue
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
                start = node.body[0].lineno
                # Yalnız docstring'den ibaret gövde "çalışan kod" değildir.
                body = node.body
                if (
                    isinstance(body[0], ast.Expr)
                    and isinstance(getattr(body[0], "value", None), ast.Constant)
                    and isinstance(body[0].value.value, str)
                ):
                    if len(body) == 1:
                        continue
                    start = body[1].lineno
                out.append((start, node.end_lineno or start))
    return sorted(out)


def resolve_imports(tree: ast.AST, modname: str, is_pkg: bool) -> Set[str]:
    package = modname if is_pkg else (modname.rsplit(".", 1)[0] if "." in modname else "")
    found: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                found.add(a.name)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = package.split(".") if package else []
                drop = node.level - 1
                if drop:
                    parts = parts[:-drop] if drop <= len(parts) else []
                base = ".".join([*parts, base]) if base else ".".join(parts)
            if base:
                found.add(base)
            for a in node.names:
                found.add(f"{base}.{a.name}" if base else a.name)
    return found


def string_constants(tree: ast.AST) -> Set[str]:
    return {
        n.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and len(n.value) < 300
    }


def imported_names(tree: ast.AST) -> Set[str]:
    names: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for a in node.names:
                names.add(a.name)
    return names


def norm_route(path: str) -> str:
    return path.rstrip("/") or "/"


# =============================================================== veri yapısı
@dataclass
class Node:
    id: str
    kind: str                      # modul | ajan | yetenek | kapi | ui
    layer: str
    path: str
    title: str
    purpose: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)
    static_proofs: Set[str] = field(default_factory=set)
    runtime_ranges: List[Tuple[int, int]] = field(default_factory=list)
    runtime_path: str = ""  # gövde başka dosyadaysa (kalıtım); boşsa ``path``

    @property
    def runtime_eligible(self) -> bool:
        return self.kind in {"modul", "ajan", "yetenek"} and bool(self.runtime_ranges)


@dataclass
class Graph:
    nodes: Dict[str, Node] = field(default_factory=dict)
    edges: Set[Tuple[str, str, str]] = field(default_factory=set)  # (kaynak, hedef, tür)
    routes: List[Dict[str, Any]] = field(default_factory=list)

    def add_edge(self, a: str, b: str, kind: str) -> None:
        if a != b and a in self.nodes and b in self.nodes:
            self.edges.add((a, b, kind))

    def incoming(self, nid: str, kinds: Optional[Set[str]] = None) -> List[str]:
        return sorted({a for a, b, k in self.edges if b == nid and (kinds is None or k in kinds)})

    def outgoing(self, nid: str, kinds: Optional[Set[str]] = None) -> List[str]:
        return sorted({b for a, b, k in self.edges if a == nid and (kinds is None or k in kinds)})


# =============================================================== keşif
def discover_python(graph: Graph) -> Dict[str, Tuple[ast.AST, Path]]:
    trees: Dict[str, Tuple[ast.AST, Path]] = {}
    for root in PY_ROOTS:
        for p in sorted((REPO / root).rglob("*.py")):
            if any(part in SKIP_DIRS for part in p.parts):
                continue
            try:
                tree = ast.parse(read(p))
            except SyntaxError:
                continue
            body = [s for s in tree.body if not (isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant))]
            if p.name == "__init__.py" and not body:
                continue  # boş paket işaretçisi düğüm değildir
            mod = module_name(p)
            relpath = rel(p)
            trees[mod] = (tree, p)
            graph.nodes[mod] = Node(
                id=mod,
                kind="modul",
                layer=layer_of(relpath),
                path=relpath,
                title=mod,
                purpose=first_doc_line(tree),
                runtime_ranges=function_body_ranges([tree]),
            )
    # Paket yeniden-ihracı: ``from agent_core.safety import X`` → X'in gerçek modülü.
    for mod, (tree, p) in trees.items():
        if p.name != "__init__.py":
            continue
        reexports: Dict[str, str] = {}
        for node in tree.body:
            if isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    parts = mod.split(".")
                    drop = node.level - 1
                    parts = parts[:-drop] if drop else parts
                    base = ".".join([*parts, base]) if base else ".".join(parts)
                if base in graph.nodes:
                    for a in node.names:
                        reexports[a.asname or a.name] = base
        graph.nodes[mod].extra["_reexports"] = reexports
    for mod, (tree, p) in trees.items():
        for target in resolve_imports(tree, mod, p.name == "__init__.py"):
            cand = target
            while cand:
                if cand in graph.nodes:
                    break
                cand = cand.rsplit(".", 1)[0] if "." in cand else ""
            if cand and cand != mod:
                kind = "sozlesme" if graph.nodes[cand].layer == "sozlesme" else "cagirir"
                graph.add_edge(mod, cand, kind)
                # Paketten alınan ad gerçekte bir alt modülde yaşıyorsa o modül
                # de tetiklenir (``from agent_core.safety import X`` → minor_gate).
                rest = target[len(cand) + 1:] if target != cand else ""
                real = (graph.nodes[cand].extra.get("_reexports") or {}).get(rest.split(".")[0]) if rest else None
                if real and real != mod:
                    graph.add_edge(mod, real, "sozlesme" if graph.nodes[real].layer == "sozlesme" else "cagirir")
    return trees


def _class_ranges(trees: Dict[str, Tuple[ast.AST, Path]], mod: str, cls: str) -> List[Tuple[int, int]]:
    tree = trees.get(mod, (None, None))[0]
    if tree is None:
        return []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == cls:
            # Kurucudan başka yöntem yoksa (yalnız __init__) kurucu kabul edilir.
            return function_body_ranges([node], skip_init=True) or function_body_ranges([node])
    return []


def _run_method_ranges(
    trees: Dict[str, Tuple[ast.AST, Path]], cap_cls: type
) -> Tuple[str, List[Tuple[int, int]], str]:
    """Yeteneğin ``run()`` GÖVDESİ — kalıtımla gelen ortak gövde dahil.

    Döner: (gövdenin bulunduğu modül, satır aralıkları, ortak taban sınıf adı | "").
    Yalnız ``run`` sayılır: ``availability()`` yürümesi "yetenek çalıştı" değildir.
    """
    for klass in cap_cls.__mro__:
        if "run" not in vars(klass):
            continue
        mod = klass.__module__
        tree = trees.get(mod, (None, None))[0]
        if tree is None:
            return "", [], ""
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == klass.__name__:
                for fn in node.body:
                    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name == "run":
                        shared = klass.__name__ if klass is not cap_cls else ""
                        return mod, function_body_ranges([fn]), shared
        return mod, [], ""
    return "", [], ""


def _class_doc(trees: Dict[str, Tuple[ast.AST, Path]], mod: str, cls: str) -> str:
    tree = trees.get(mod, (None, None))[0]
    if tree is None:
        return ""
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == cls:
            return first_doc_line(node)
    return ""


def discover_agents(graph: Graph, trees: Dict[str, Tuple[ast.AST, Path]]) -> None:
    """``PinealExecutor.__init__`` içindeki ``self.agents`` tablosunu AST ile okur."""
    ex_mod = "agent_core.task_executor"
    tree, _ = trees[ex_mod]
    class_module: Dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            for a in node.names:
                class_module[a.asname or a.name] = node.module
    table: Dict[str, str] = {}
    conditional: Set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef) or node.name != "PinealExecutor":
            continue
        for fn in node.body:
            if not isinstance(fn, ast.FunctionDef) or fn.name != "__init__":
                continue
            for st in ast.walk(fn):
                if isinstance(st, ast.Assign) and len(st.targets) == 1:
                    tgt = st.targets[0]
                    if (
                        isinstance(tgt, ast.Attribute) and tgt.attr == "agents"
                        and isinstance(st.value, ast.Dict)
                    ):
                        for k, v in zip(st.value.keys, st.value.values):
                            if isinstance(k, ast.Constant) and isinstance(v, ast.Call) and isinstance(v.func, ast.Name):
                                table[k.value] = v.func.id
                    elif (
                        isinstance(tgt, ast.Subscript)
                        and isinstance(tgt.value, ast.Attribute) and tgt.value.attr == "agents"
                        and isinstance(tgt.slice, ast.Constant)
                        and isinstance(st.value, ast.Call) and isinstance(st.value.func, ast.Name)
                    ):
                        table[tgt.slice.value] = st.value.func.id
                        conditional.add(tgt.slice.value)
    for key, cls in sorted(table.items()):
        mod = class_module.get(cls, "")
        nid = f"ajan:{key}"
        node = Node(
            id=nid,
            kind="ajan",
            layer="ajan",
            path=graph.nodes[mod].path if mod in graph.nodes else "?",
            title=key,
            purpose=_class_doc(trees, mod, cls) or (graph.nodes[mod].purpose if mod in graph.nodes else ""),
            extra={"sinif": cls, "modul": mod, "kosullu": key in conditional},
            runtime_ranges=_class_ranges(trees, mod, cls),
        )
        graph.nodes[nid] = node
        graph.add_edge(ex_mod, nid, "kayitli_ajan")
        if mod in graph.nodes:
            graph.add_edge(nid, mod, "uygular")


def discover_capabilities(graph: Graph, trees: Dict[str, Tuple[ast.AST, Path]]) -> None:
    from agent_core.capabilities.policy import BUILTIN_GATES, MANAGED_GATE_FLAGS
    from agent_core.capabilities.registry import CapabilityRegistry, bootstrap

    for gate in sorted(BUILTIN_GATES):
        graph.nodes[f"kapi:{gate}"] = Node(
            id=f"kapi:{gate}", kind="kapi", layer="kapi", path="agent_core/capabilities/policy.py",
            title=gate, purpose=_GATE_PURPOSE.get(gate, "PolicyKernel yerleşik kapısı."),
            extra={"tur": "yerlesik"},
        )
    for flag in sorted(MANAGED_GATE_FLAGS):
        graph.nodes[f"kapi:{flag}"] = Node(
            id=f"kapi:{flag}", kind="kapi", layer="kapi", path="agent_core/capabilities/state.py",
            title=flag, purpose="Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz).",
            extra={"tur": "bayrak"},
        )
    graph.nodes["kapi:minor"] = Node(
        id="kapi:minor", kind="kapi", layer="kapi", path="agent_core/safety/minor_gate.py",
        title="minor (çocuk kilidi)",
        purpose="18 yaş altı araştırılamaz; koşucu politika kapılarından ÖNCE uygular.",
        extra={"tur": "mutlak"},
    )

    reg = bootstrap(CapabilityRegistry())
    for cap in sorted(reg, key=lambda c: c.id):
        cls = type(cap).__name__
        mod = type(cap).__module__
        run_mod, run_ranges, shared = _run_method_ranges(trees, type(cap))
        nid = f"yetenek:{cap.id}"
        graph.nodes[nid] = Node(
            id=nid,
            kind="yetenek",
            layer="yetenek",
            path=graph.nodes[mod].path if mod in graph.nodes else "?",
            title=cap.id,
            purpose=(getattr(cap, "description", "") or _class_doc(trees, mod, cls))[:140],
            extra={
                "sinif": cls,
                "modul": mod,
                "tur": getattr(cap.kind, "value", str(cap.kind)),
                "kapilar": sorted(cap.gates),
                "lisans": getattr(cap, "license", ""),
                "ortak_run_govdesi": shared,
            },
            runtime_ranges=run_ranges,
            runtime_path=graph.nodes[run_mod].path if run_mod in graph.nodes else "",
        )
        if mod in graph.nodes:
            graph.add_edge(nid, mod, "uygular")
        graph.add_edge("agent_core.capabilities.runner", nid, "kosar")
        graph.add_edge("kapi:minor", nid, "korur")
        for gate in sorted(cap.gates):
            graph.add_edge(f"kapi:{gate}", nid, "korur")

    # Kimlik dizesiyle çağrı: "sensor.x.twscrape" geçen modül → yetenek.
    cap_ids = {n.title: n.id for n in graph.nodes.values() if n.kind == "yetenek"}
    defining = {n.extra["modul"] for n in graph.nodes.values() if n.kind == "yetenek"}
    for mod, (tree, _p) in trees.items():
        if mod in defining or mod == "agent_core.capabilities.registry":
            continue
        for s in string_constants(tree):
            if s in cap_ids:
                graph.add_edge(mod, cap_ids[s], "id_ile_cagirir")

    # Kapı kodu: yerleşik kapılar PolicyKernel'de, bayraklar state'te.
    for gid, n in graph.nodes.items():
        if n.kind != "kapi":
            continue
        code_mod = {
            "agent_core/capabilities/policy.py": "agent_core.capabilities.policy",
            "agent_core/capabilities/state.py": "agent_core.capabilities.state",
            "agent_core/safety/minor_gate.py": "agent_core.safety.minor_gate",
        }[n.path]
        graph.add_edge(gid, code_mod, "uygular")


_GATE_PURPOSE = {
    "vault": "Kasa mandalı: kilitliyken hiçbir dış ağ/tarayıcı hareketi olamaz.",
    "consent": "Bireysel hedefte subject_consent beyanı (fail-closed).",
    "budget": "Harcama tavanı: bütçe yoksa ücretli yetenek koşmaz.",
    "rate": "Hız sınırı: kota aşımında koşu reddedilir.",
}


def discover_routes(graph: Graph) -> None:
    import logging

    logging.disable(logging.CRITICAL)
    try:
        from backend.api import app
    finally:
        logging.disable(logging.NOTSET)
    seen: Set[Tuple[str, str, str]] = set()
    for r in app.routes:
        endpoint = getattr(r, "endpoint", None)
        path = getattr(r, "path", "")
        if endpoint is None or not (path.startswith("/api") or path.startswith("/ws")):
            continue
        mod = getattr(endpoint, "__module__", "") or ""
        methods = sorted(getattr(r, "methods", None) or {"WS"})
        for m in methods:
            if m in {"HEAD", "OPTIONS"}:
                continue
            key = (m, path, mod)
            if key in seen:
                continue
            seen.add(key)
            graph.routes.append({"yontem": m, "yol": path, "modul": mod, "isleyici": getattr(endpoint, "__name__", "")})
    graph.routes.sort(key=lambda r: (r["yol"], r["yontem"]))


def _route_modules_for(path_fragment: str, routes: List[Dict[str, Any]]) -> Set[str]:
    frag = norm_route(path_fragment)
    hits: Set[str] = set()
    for r in routes:
        full = norm_route(r["yol"])
        static = norm_route(ROUTE_PARAM_RE.split(r["yol"])[0])
        if frag == full or frag == static or (len(frag) > 5 and full.startswith(frag + "/")):
            hits.add(r["modul"])
    return hits


def discover_ui(graph: Graph) -> None:
    base = REPO / "frontend" / "src"
    files = [
        p for p in sorted(base.rglob("*"))
        if p.suffix in {".svelte", ".ts"} and "__tests__" not in p.parts
        and not p.name.endswith(".d.ts") and p.name != "test-setup.ts"
    ]
    ids = {rel(p): p for p in files}
    for relpath, p in ids.items():
        text = read(p)
        purpose = ""
        m = re.search(r"<!--\s*(.+?)\s*-->", text) if p.suffix == ".svelte" else re.search(r"^\s*/\*\*?\s*(.+?)(?:\*/|$)|^\s*//\s*(.+)$", text, re.M)
        if m:
            purpose = re.sub(r"\s+", " ", next(g for g in m.groups() if g))[:140]
        graph.nodes[relpath] = Node(id=relpath, kind="ui", layer="ui", path=relpath, title=p.name, purpose=purpose)
    for relpath, p in ids.items():
        text = read(p)
        for imp in TS_IMPORT_RE.findall(text):
            target = (p.parent / imp).resolve()
            cands = [target, target.with_suffix(".ts"), Path(str(target) + ".ts"), target / "index.ts"]
            for c in cands:
                if c.is_file():
                    try:
                        crel = rel(c)
                    except ValueError:
                        break
                    graph.add_edge(relpath, crel, "icerir")
                    break
        for frag in sorted(set(API_PATH_RE.findall(text))):
            for mod in sorted(_route_modules_for(frag, graph.routes)):
                graph.add_edge(relpath, mod, "http")


# =============================================================== kanıt (S1)
def discover_static_proofs(graph: Graph) -> None:
    mod_ids = {n.id for n in graph.nodes.values() if n.kind == "modul"}
    cap_by_id = {n.title: n for n in graph.nodes.values() if n.kind == "yetenek"}
    cap_by_cls = {n.extra["sinif"]: n for n in graph.nodes.values() if n.kind == "yetenek"}
    agent_by_cls = {n.extra["sinif"]: n for n in graph.nodes.values() if n.kind == "ajan"}
    agent_by_mod: Dict[str, List[Node]] = defaultdict(list)
    for n in graph.nodes.values():
        if n.kind == "ajan":
            agent_by_mod[n.extra["modul"]].append(n)
    flag_nodes = {n.title: n for n in graph.nodes.values() if n.kind == "kapi" and n.extra.get("tur") == "bayrak"}
    builtin = {n.title: n for n in graph.nodes.values() if n.kind == "kapi" and n.extra.get("tur") == "yerlesik"}

    ui_by_base: Dict[str, List[Node]] = defaultdict(list)
    for n in graph.nodes.values():
        if n.kind == "ui":
            ui_by_base[n.title].append(n)
    for p in sorted((REPO / "tests").rglob("test_*.py")):
        if any(part in SKIP_DIRS for part in p.parts) or rel(p) in SELF_TESTS:
            continue
        text = read(p)
        # Kaynak sözleşmesi: pytest, arayüz dosyasını adıyla okuyup denetliyor.
        if "frontend" in text:
            for base, ui_nodes in ui_by_base.items():
                if len(ui_nodes) == 1 and re.search(rf"""["'/]{re.escape(base)}["']""", text):
                    ui_nodes[0].static_proofs.add(rel(p))
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        trel = rel(p)
        refs: Set[str] = set()
        for target in resolve_imports(tree, module_name(p), False):
            cand = target
            while cand and cand not in mod_ids:
                cand = cand.rsplit(".", 1)[0] if "." in cand else ""
            if cand:
                refs.add(cand)
        consts = string_constants(tree)
        for s in consts:
            if s.startswith(("agent_core.", "backend.")) and "-m" in consts and f"{s}.__main__" in mod_ids:
                refs.add(f"{s}.__main__")  # `python -m paket` giriş noktası
            if s.startswith(("agent_core.", "backend.")):
                cand = s
                while cand and cand not in mod_ids:
                    cand = cand.rsplit(".", 1)[0] if "." in cand else ""
                if cand:
                    refs.add(cand)
            if s.startswith("/api/") or s.startswith("/ws"):
                refs |= _route_modules_for(s.split("?")[0], graph.routes)
        # Alt modülü import etmek üst paketlerin __init__'ini de yürütür.
        for mod in list(refs):
            parent = mod
            while "." in parent:
                parent = parent.rsplit(".", 1)[0]
                if parent in mod_ids:
                    refs.add(parent)
        names = imported_names(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module in mod_ids:
                rx = graph.nodes[node.module].extra.get("_reexports") or {}
                for a in node.names:
                    if a.name in rx:
                        refs.add(rx[a.name])
        for mod in refs:
            graph.nodes[mod].static_proofs.add(trel)
            for agent in agent_by_mod.get(mod, []):
                if agent.extra["sinif"] in names or agent.title in consts:
                    agent.static_proofs.add(trel)
        for cls in names:
            if cls in cap_by_cls:
                cap_by_cls[cls].static_proofs.add(trel)
            if cls in agent_by_cls:
                agent_by_cls[cls].static_proofs.add(trel)
        for s in consts:
            if s in cap_by_id:
                cap_by_id[s].static_proofs.add(trel)
            if s in flag_nodes:
                flag_nodes[s].static_proofs.add(trel)
        if "agent_core.capabilities.policy" in refs:
            for g, n in builtin.items():
                if g in consts:
                    n.static_proofs.add(trel)
        if "agent_core.safety.minor_gate" in refs:
            graph.nodes["kapi:minor"].static_proofs.add(trel)

    # Arayüz: vitest dosyasının doğrudan render ettiği bileşen (S1), onun
    # içerdiği alt bileşenler "dolaylı" kanıt alır (üst bileşen testinde render).
    tests_dir = REPO / "frontend" / "src" / "__tests__"
    direct: Dict[str, Set[str]] = defaultdict(set)
    for p in sorted(tests_dir.glob("*.test.ts")):
        text = read(p)
        for imp in TS_IMPORT_RE.findall(text):
            target = (p.parent / imp).resolve()
            for c in (target, target.with_suffix(".ts"), Path(str(target) + ".ts")):
                if c.is_file():
                    direct[rel(c)].add(rel(p))
                    break
    for uid, tfiles in direct.items():
        if uid in graph.nodes:
            graph.nodes[uid].static_proofs |= tfiles
    # dolaylı: içerme kenarları boyunca aşağı yay
    frontier = [u for u in direct if u in graph.nodes]
    via: Dict[str, Set[str]] = defaultdict(set)
    seen = set(frontier)
    while frontier:
        nxt = []
        for u in frontier:
            for child in graph.outgoing(u, {"icerir"}):
                via[child] |= graph.nodes[u].static_proofs | via[u]
                if child not in seen:
                    seen.add(child)
                    nxt.append(child)
        frontier = nxt
    for child, tfiles in via.items():
        if not graph.nodes[child].static_proofs:
            graph.nodes[child].extra["dolayli_kanit"] = sorted(tfiles)


# =============================================================== kurulum
def build_graph() -> Graph:
    graph = Graph()
    trees = discover_python(graph)
    discover_agents(graph, trees)
    discover_capabilities(graph, trees)
    discover_routes(graph)
    discover_ui(graph)
    discover_static_proofs(graph)
    for nid, n in graph.nodes.items():
        if n.kind == "modul":
            n.extra["uclar"] = sorted({f"{r['yontem']} {r['yol']}" for r in graph.routes if r["modul"] == nid})
    return graph


def load_report() -> Dict[str, Any]:
    if REPORT_PATH.is_file():
        try:
            return json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        except ValueError:
            return {}
    return {}


# =============================================================== kanıt (S2/S3)
def _is_e2e(test_id: str) -> bool:
    f = test_id.split("::", 1)[0]
    return f in E2E_TEST_FILES or f.startswith(E2E_TEST_DIRS)


def measure_runtime(graph: Graph, coverage_file: str) -> Dict[str, Any]:
    from coverage import CoverageData

    data = CoverageData(basename=coverage_file)
    data.read()
    if not any(c for c in data.measured_contexts() if c):
        raise SystemExit(
            f"{coverage_file}: test bağlamı yok — pytest'i `--cov-context=test` ile koşun."
        )
    by_rel: Dict[str, str] = {}
    for f in data.measured_files():
        try:
            by_rel[Path(f).resolve().relative_to(REPO).as_posix()] = f
        except ValueError:
            continue
    ctx_cache: Dict[str, Dict[int, List[str]]] = {}

    def contexts_for(n: Node) -> Set[str]:
        f = by_rel.get(n.runtime_path or n.path)
        if not f or not n.runtime_ranges:
            return set()
        if f not in ctx_cache:
            ctx_cache[f] = data.contexts_by_lineno(f)
        out: Set[str] = set()
        for line, ctxs in ctx_cache[f].items():
            if any(a <= line <= b for a, b in n.runtime_ranges):
                for c in ctxs:
                    if c.endswith("|run") and c.split("::", 1)[0] not in SELF_TESTS:
                        out.add(c[: -len("|run")])
        return out

    per_node: Dict[str, Set[str]] = {}
    for nid, n in graph.nodes.items():
        if n.runtime_eligible:
            per_node[nid] = contexts_for(n)

    nodes_out: Dict[str, Any] = {}
    for nid in sorted(per_node):
        ctxs = per_node[nid]
        files = rank_tests(graph.nodes[nid], {c.split("::", 1)[0] for c in ctxs})
        e2e = [f for f in files if _is_e2e(f)]
        if e2e and e2e[0] not in files[:3]:
            files = [*files[:2], e2e[0]]
        nodes_out[nid] = {
            "calisma_zamani": bool(ctxs),
            "uctan_uca": any(_is_e2e(c) for c in ctxs),
            "kanit_dosyalari": files[:3],
        }
    proven_edges = []
    for a, b, k in sorted(graph.edges):
        if a in per_node and b in per_node and per_node[a] & per_node[b]:
            proven_edges.append(f"{a} -> {b}")
    eligible_edges = sum(1 for a, b, _ in graph.edges if a in per_node and b in per_node)
    return {
        "_meta": {
            "uretici": "scripts/mimari_harita.py --kanit",
            "olcum": "coverage --cov-context=test · yalnız fonksiyon GÖVDESİ satırları · yalnız '|run' bağlamı",
            "uctan_uca_testler": list(E2E_TEST_FILES) + [d + "*" for d in E2E_TEST_DIRS],
        },
        "ozet": {
            "olculen_dugum": len(nodes_out),
            "calisma_zamani_kanitli": sum(1 for v in nodes_out.values() if v["calisma_zamani"]),
            "uctan_uca_kanitli": sum(1 for v in nodes_out.values() if v["uctan_uca"]),
            "olculen_kenar": eligible_edges,
            "baglanti_kanitli_kenar": len(proven_edges),
        },
        "dugumler": nodes_out,
        "baglanti_kanitli_kenarlar": proven_edges,
    }


# =============================================================== değişmezler
def invariants(graph: Graph, report: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    rnodes = report.get("dugumler", {}) if report else {}
    proven_edges = set(report.get("baglanti_kanitli_kenarlar", [])) if report else set()
    for nid, n in sorted(graph.nodes.items()):
        if n.layer not in LAYERS:
            errors.append(f"[katman] {nid}: katman atanamadı ({n.path}) — LAYER_RULES'a kural ekleyin")
        if n.kind in {"ajan", "yetenek"} and not n.static_proofs:
            errors.append(f"[kanıt] {nid}: hiçbir test bu {n.kind} için statik kanıt üretmiyor")
        if n.kind == "kapi" and not n.static_proofs:
            errors.append(f"[kanıt] {nid}: kapıyı kullanan test yok")
        if n.kind == "ui" and not n.static_proofs and not n.extra.get("dolayli_kanit"):
            errors.append(f"[kanıt] {nid}: arayüz bileşeni hiçbir vitest testinde (doğrudan/dolaylı) render edilmiyor")
        if n.kind == "modul" and n.layer != "sozlesme":
            runtime_ok = bool(rnodes.get(nid, {}).get("calisma_zamani"))
            if not n.static_proofs and not runtime_ok and nid not in RUNTIME_EXEMPT:
                errors.append(f"[kanıt] {nid}: ne statik ne çalışma zamanı kanıtı var")
        if report and n.runtime_eligible and nid not in rnodes:
            errors.append(f"[rapor] {nid}: çalışma zamanı raporunda yok — `--kanit-kos` ile raporu yenileyin")
        if report and n.runtime_eligible and nid in rnodes and not rnodes[nid]["calisma_zamani"] and nid not in RUNTIME_EXEMPT:
            errors.append(f"[S2] {nid}: fonksiyon gövdesi hiçbir testte yürümüyor")
        if report and nid in rnodes:
            for f in rnodes[nid].get("kanit_dosyalari", []):
                if not (REPO / f).is_file():
                    errors.append(f"[rapor] {nid}: kanıt dosyası artık yok: {f}")
    for p in sorted((REPO / "tests").rglob("test_*.py")):
        if not any(part in SKIP_DIRS for part in p.parts) and p.stat().st_size == 0:
            errors.append(f"[test] {rel(p)}: test dosyası BOŞ (içerik kaybı?) — geri yükleyin ya da silin")
    for concept, nids in CONCEPTS.items():
        for nid in nids:
            if nid not in graph.nodes:
                errors.append(f"[bulucu] {concept}: {nid} düğümü yok")
    for nid in RUNTIME_EXEMPT:
        if nid not in graph.nodes:
            errors.append(f"[muafiyet] {nid}: muafiyet listesinde ama düğüm yok (listeden silin)")
    for cid, chain in CHAINS.items():
        for nid in chain_nodes(chain):
            if nid not in graph.nodes:
                errors.append(f"[zincir:{cid}] {nid}: düğüm yok")
        for a, b in chain["kenarlar"]:
            if a in graph.nodes and b in graph.nodes and b not in graph.outgoing(a):
                errors.append(f"[zincir:{cid}] {a} → {b}: kodda kenar yok (zincir koptu)")
            elif report and f"{a} -> {b}" not in proven_edges:
                errors.append(f"[zincir:{cid}] {a} → {b}: çalışma zamanında birlikte yürüdükleri hiçbir test yok")
    if report:
        stale = sorted(set(rnodes) - {nid for nid, n in graph.nodes.items() if n.runtime_eligible})
        for nid in stale:
            errors.append(f"[rapor] {nid}: raporda var ama artık ölçülebilir düğüm değil — raporu yenileyin")
    return errors


# =============================================================== çıktı: JSON
def short_names(graph: Graph) -> Dict[str, str]:
    out: Dict[str, str] = {}
    counts: Dict[str, int] = defaultdict(int)
    for nid, n in graph.nodes.items():
        if n.kind == "modul":
            counts[nid.rsplit(".", 1)[-1]] += 1
    for nid, n in graph.nodes.items():
        if n.kind == "modul":
            last = nid.rsplit(".", 1)[-1]
            out[nid] = last if counts[last] == 1 else ".".join(nid.split(".")[-2:])
        elif n.kind == "ui":
            out[nid] = n.title
        else:
            out[nid] = nid
    return out


def _stem_key(n: Node) -> str:
    if n.kind == "yetenek":
        return n.title.rsplit(".", 1)[-1]
    if n.kind in {"ajan", "kapi"}:
        return n.title.split(" ")[0]
    return Path(n.path).stem


def rank_tests(n: Node, files: Iterable[str]) -> List[str]:
    """Parçayı en doğrudan hedefleyen testler önce: adında parçanın adı geçen,
    sonra birim testleri, sonra kısa yol."""
    key = _stem_key(n).lower().replace("_", "")

    def score(f: str) -> Tuple[int, int, int, str]:
        name = Path(f).stem.lower().replace("_", "")
        return (0 if key and key in name else 1, 0 if "/unit/" in f else 1, len(f), f)

    return sorted(set(files), key=score)


def verify_command(n: Node, report: Dict[str, Any]) -> str:
    files = rank_tests(n, n.static_proofs)[:2]
    for f in (report.get("dugumler", {}).get(n.id, {}).get("kanit_dosyalari", []) if report else []):
        if f not in files and len(files) < 3:
            files.append(f)
    if n.kind == "ui":
        tfiles = rank_tests(n, n.static_proofs) or n.extra.get("dolayli_kanit", [])
        vitest = [Path(t).name for t in tfiles if t.endswith(".ts")]
        pyt = [t for t in tfiles if t.endswith(".py")]
        if vitest:
            return "cd frontend && npx vitest run " + " ".join(vitest[:2])
        if pyt:
            return "pytest -q " + " ".join(pyt[:2])
        return ""
    if not files:
        return ""
    return "pytest -q " + " ".join(files[:3])


def to_json(graph: Graph, report: Dict[str, Any]) -> Dict[str, Any]:
    rnodes = report.get("dugumler", {}) if report else {}
    proven = set(report.get("baglanti_kanitli_kenarlar", [])) if report else set()
    nodes = []
    for nid in sorted(graph.nodes):
        n = graph.nodes[nid]
        r = rnodes.get(nid, {})
        nodes.append({
            "id": nid,
            "tur": n.kind,
            "katman": n.layer,
            "dosya": n.path,
            "amac": n.purpose,
            "ek": {k: v for k, v in sorted(n.extra.items()) if not k.startswith("_")},
            "tetikleyenler": graph.incoming(nid, _TRIGGER_KINDS),
            "tetikledikleri": graph.outgoing(nid, _TRIGGER_KINDS),
            "kanit": {
                "S1_statik": sorted(n.static_proofs),
                "S2_calisma_zamani": r.get("calisma_zamani") if n.runtime_eligible else None,
                "S3_uctan_uca": r.get("uctan_uca") if n.runtime_eligible else None,
                "dogrula": verify_command(n, report),
            },
        })
    return {
        "_meta": {
            "uretici": "scripts/mimari_harita.py",
            "aciklama": "Koddan üretilen mimari kanıt haritası. ELLE DÜZENLEMEYİN; yeniden üretin.",
            "katmanlar": LAYERS,
            "kenar_turleri": _EDGE_KINDS,
        },
        "dugumler": nodes,
        "kenarlar": [
            {"kaynak": a, "hedef": b, "tur": k, "baglanti_kanitli": f"{a} -> {b}" in proven}
            for a, b, k in sorted(graph.edges)
        ],
        "uclar": graph.routes,
        "zincirler": {k: {"baslik": v["baslik"], "kenarlar": [list(e) for e in v["kenarlar"]]} for k, v in CHAINS.items()},
    }


_TRIGGER_KINDS = {"cagirir", "kayitli_ajan", "id_ile_cagirir", "kosar", "http", "icerir", "korur", "uygular"}
_EDGE_KINDS = {
    "cagirir": "kaynak modül hedef modülü import edip çağırır (yerel importlar dahil)",
    "sozlesme": "kaynak yalnız hedefteki veri modelini kullanır (tetikleme değildir)",
    "kayitli_ajan": "yürütücünün ajan tablosunda kayıtlı",
    "uygular": "ajan/yetenek/kapı bu modülde uygulanır",
    "id_ile_cagirir": "kaynak modül yeteneği kimlik dizesiyle (koşucu üzerinden) çağırır",
    "kosar": "yetenek koşucusu her yeteneği tek yoldan koşar",
    "korur": "kapı yeteneği korur (kapalıysa koşmaz)",
    "http": "arayüz dosyası bu modüldeki HTTP ucunu çağırır",
    "icerir": "arayüz dosyası bu bileşeni/modülü içerir (import)",
}


# =============================================================== çıktı: Markdown
def _md_list(items: List[str], names: Dict[str, str], limit: int = 4) -> str:
    if not items:
        return "—"
    shown = [f"`{names.get(i, i)}`" for i in items[:limit]]
    if len(items) > limit:
        shown.append(f"+{len(items) - limit}")
    return ", ".join(shown)


def _proof_cell(n: Node, report: Dict[str, Any]) -> str:
    r = report.get("dugumler", {}).get(n.id, {}) if report else {}
    s1 = len(n.static_proofs)
    parts = [f"S1:{s1}" if s1 else ("S1:dolaylı" if n.extra.get("dolayli_kanit") else "S1:—")]
    if n.runtime_eligible:
        if not report or n.id not in report.get("dugumler", {}):
            parts.append("S2:ölçülmedi")
        else:
            parts.append("S2:✅" if r.get("calisma_zamani") else "S2:❌")
            parts.append("S3:✅" if r.get("uctan_uca") else "S3:—")
    return " ".join(parts)


def _verify_cell(n: Node, report: Dict[str, Any]) -> str:
    cmd = verify_command(n, report)
    return f"`{cmd}`" if cmd else "—"


def _esc(s: str) -> str:
    return (s or "—").replace("|", "\\|").replace("\n", " ")


def _mid(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", s)


def _present_layers(graph: Graph) -> List[str]:
    return sorted(
        {n.layer for n in graph.nodes.values()},
        key=lambda x: LAYER_ORDER.index(x) if x in LAYER_ORDER else 99,
    )


def _counts_rows(graph: Graph, report: Dict[str, Any]) -> List[str]:
    """'Sayılarla sistem' tablosu (harita ve README bloğu AYNI satırları kullanır)."""
    rnodes = report.get("dugumler", {}) if report else {}
    by_kind: Dict[str, List[Node]] = defaultdict(list)
    for n in graph.nodes.values():
        by_kind[n.kind].append(n)

    def counts(nodes: List[Node]) -> Tuple[int, int, str, str]:
        s1 = sum(1 for n in nodes if n.static_proofs or n.extra.get("dolayli_kanit"))
        el = [n for n in nodes if n.runtime_eligible]
        if not el:
            return len(nodes), s1, "—", "—"
        s2 = sum(1 for n in el if rnodes.get(n.id, {}).get("calisma_zamani"))
        s3 = sum(1 for n in el if rnodes.get(n.id, {}).get("uctan_uca"))
        return len(nodes), s1, f"{s2}/{len(el)}" if report else "ölçülmedi", f"{s3}/{len(el)}" if report else "ölçülmedi"

    out = [
        "| Parça | Adet | S1 kanıtlı | S2 kanıtlı | S3 kanıtlı |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for label, nodes in (
        ("Python modülü (agent_core + backend)", by_kind["modul"]),
        (
            f"Ajan (yürütücüye kayıtlı: {sum(1 for n in by_kind['ajan'] if not n.extra.get('kosullu'))}"
            f" + {sum(1 for n in by_kind['ajan'] if n.extra.get('kosullu'))} koşullu)",
            by_kind["ajan"],
        ),
        ("Yetenek (defterde)", by_kind["yetenek"]),
        ("Kapı (yerleşik + bayrak + çocuk kilidi)", by_kind["kapi"]),
        ("Arayüz dosyası (Svelte/TS)", by_kind["ui"]),
    ):
        c = counts(nodes)
        out.append(f"| {label} | {c[0]} | {c[1]} | {c[2]} | {c[3]} |")
    out.append(f"| HTTP/WebSocket ucu (FastAPI rota tablosu) | {len(graph.routes)} | — | — | — |")
    trig = [e for e in graph.edges if e[2] != "sozlesme"]
    out.append(f"| Tetikleme kenarı | {len(trig)} | — | — | — |")
    return out


def _layer_mermaid(graph: Graph) -> List[str]:
    """Katman diyagramı (mermaid) — harita ve README bloğu AYNI çizimi kullanır."""
    layer_edges: Dict[Tuple[str, str], int] = defaultdict(int)
    for a, b, k in graph.edges:
        if k == "sozlesme" or graph.nodes[a].kind not in {"modul", "ui"} or graph.nodes[b].kind not in {"modul", "ui"}:
            continue
        la, lb = graph.nodes[a].layer, graph.nodes[b].layer
        if la != lb:
            layer_edges[(la, lb)] += 1
    out = ["```mermaid", "flowchart LR"]
    for lay in _present_layers(graph):
        cnt = sum(1 for n in graph.nodes.values() if n.layer == lay and n.kind in {"modul", "ui"})
        out.append(f'  {lay}["{LAYERS.get(lay, {}).get("ad", lay)} · {cnt}"]')
    for (la, lb), c in sorted(layer_edges.items(), key=lambda kv: (LAYER_ORDER.index(kv[0][0]) if kv[0][0] in LAYER_ORDER else 99, kv[0][1])):
        if c >= 3:
            out.append(f"  {la} -->|{c}| {lb}")
    out.append("```")
    return out


README_PATH = REPO / "README.md"
README_START = "<!-- MIMARI_HARITA:BASLA — bu blok `python scripts/mimari_harita.py` ile üretilir; elle düzenlemeyin -->"
README_END = "<!-- MIMARI_HARITA:BITIR -->"


def to_readme_block(graph: Graph, report: Dict[str, Any]) -> str:
    """README'deki otomatik harita özeti: sayılar + katman diyagramı + hızlı bulucu."""
    summ = report.get("ozet", {}) if report else {}
    L: List[str] = [README_START, ""]
    w = L.append
    w("### Sistemin haritası (otomatik özet)")
    w("")
    w("Yeni gelen biri için tek giriş noktası: **[docs/MIMARI_HARITA.md](docs/MIMARI_HARITA.md)** —")
    w("her modül, ajan, yetenek, kapı ve arayüz dosyası için *nerede · kim tetikler · neyi tetikler ·")
    w("hangi testle kanıtlı · tek doğrulama komutu*. Bu özet ve tam harita **koddan üretilir**; bir parça")
    w("eklenip testsiz kalırsa ya da harita bayatlarsa otomatik kontrol (CI) kırmızı yanar.")
    w("")
    L.extend(_counts_rows(graph, report))
    w("")
    w("*S1* = bir test bu parçayı hedefliyor · *S2* = parçanın kodu bir testte **gerçekten çalıştı** ·")
    w("*S3* = gerçek boru hattı (uçtan uca) testinin içinde çalıştı.")
    if summ:
        w(f"Bağlantı kanıtı: ölçülen {summ.get('olculen_kenar', 0)} bağlantının {summ.get('baglanti_kanitli_kenar', 0)} tanesinde iki parça aynı testte birlikte çalıştı.")
    w("")
    w("**Katmanlar ve kim kimi tetikliyor** (oklar tetikleme yönünde, sayı = bağlantı adedi):")
    w("")
    L.extend(_layer_mermaid(graph))
    w("")
    proven = set(report.get("baglanti_kanitli_kenarlar", [])) if report else set()
    w(f"**Ana zincirler (omurga · {len(CHAINS)})** — her halka kodda gerçek bir çağrı; ✅ = iki ucu aynı testte birlikte çalıştı:")
    w("")
    w("| Zincir | Halka | Durum |")
    w("| --- | ---: | --- |")
    for chain in CHAINS.values():
        edges = chain["kenarlar"]
        ok = sum(1 for a, b in edges if f"{a} -> {b}" in proven)
        mark = ("✅" if ok == len(edges) else "❌") if report else "ölçülmedi"
        w(f"| {chain['baslik']} | {len(edges)} | {mark} {ok}/{len(edges)} |")
    w("")
    w("**Hızlı bulucu** — sık sorulan parçalar nerede, nasıl kanıtlı:")
    w("")
    w("| Parça | Nerede | Kanıt |")
    w("| --- | --- | --- |")
    for concept, nids in CONCEPTS.items():
        n = graph.nodes.get(nids[0])
        if n is None:
            continue
        w(f"| {concept} | `{n.path}` | {_proof_cell(n, report)} |")
    w("")
    w("Tek parça sorgusu: `python scripts/mimari_harita.py nerede <ad>` · testiyle yeniden doğrula:")
    w("`python scripts/mimari_harita.py dogrula <ad>` (ör. `nerede memory_crystal`).")
    w("")
    w(README_END)
    return "\n".join(L)


def _app_http_route_counts() -> Tuple[int, int]:
    from backend.api import app

    pairs = []
    for route in app.routes:
        path = getattr(route, "path", "")
        if path.startswith("/api") or path.startswith("/v1") or path == "/health":
            pairs.append((path, tuple(sorted(getattr(route, "methods", ())))))
    return len(pairs), len({p for p, _ in pairs})


def readme_with_block(text: str, block: str) -> str:
    if README_START not in text or README_END not in text:
        raise SystemExit(f"README.md'de harita işaretleri yok: {README_START} … {README_END}")
    head, rest = text.split(README_START, 1)
    _old, tail = rest.split(README_END, 1)
    updated = head + block + tail
    try:
        pairs_count, unique_count = _app_http_route_counts()
        updated = re.sub(
            r"(## 11 · API yüzeyi \()\d+( HTTP ucu \+ 1 WebSocket\))",
            rf"\g<1>{pairs_count}\g<2>",
            updated,
        )
        updated = re.sub(
            r"(> Teknik referans sayımı: `backend\.api\.app\.routes` içinde \*\*)\d+(\*\* yol\+metot çifti \(\*\*)\d+(\*\* benzersiz yol\))",
            rf"\g<1>{pairs_count}\g<2>{unique_count}\g<3>",
            updated,
        )
    except Exception:
        pass
    return updated


def to_markdown(graph: Graph, report: Dict[str, Any]) -> str:
    names = short_names(graph)
    rnodes = report.get("dugumler", {}) if report else {}
    proven = set(report.get("baglanti_kanitli_kenarlar", [])) if report else set()
    by_kind: Dict[str, List[Node]] = defaultdict(list)
    for n in graph.nodes.values():
        by_kind[n.kind].append(n)
    for v in by_kind.values():
        v.sort(key=lambda n: n.id)
    L: List[str] = []
    w = L.append

    w("# MİMARİ KANIT HARİTASI")
    w("")
    w("> **Bu dosya `scripts/mimari_harita.py` tarafından ÜRETİLİR — elle düzenlemeyin.**")
    w("> Düğümler, kenarlar ve sayılar koddan okunur (AST import grafiği, yürütücünün ajan tablosu,")
    w("> yetenek defteri, FastAPI rota tablosu, arayüz dosyaları). Çalışma zamanı sütunları")
    w("> `reports/mimari_kanit.json`'dan gelir (`python scripts/mimari_harita.py --kanit-kos`).")
    w("> Makine-okunur hâli: [`docs/mimari_harita.json`](mimari_harita.json).")
    w("")
    # ---------------------------------------------------------------- 0
    w("## 0 · Nasıl okunur (60 saniye)")
    w("")
    w("Her satır dört soruyu cevaplar: **Nerede?** (dosya) · **Kim tetikler?** (gelen kenar) ·")
    w("**Neyi tetikler?** (giden kenar) · **Nasıl kanıtlı?** (kanıt seviyesi + tek doğrulama komutu).")
    w("")
    w("| Seviye | Anlamı | Nasıl ölçülür |")
    w("| --- | --- | --- |")
    w("| **S1 · statik** | Bir test bu parçayı doğrudan hedefliyor | Test modülü import ediyor / yetenek kimliğini, uç yolunu ya da kapı adını kullanıyor (AST) |")
    w("| **S2 · çalışma zamanı** | Parçanın **fonksiyon gövdesi** bir testte gerçekten yürüdü | `pytest --cov-context=test`; import edilmek sayılmaz. Ajan: kurucu (`__init__`) hariç yöntem gövdesi · Yetenek: yalnız `run()` gövdesi (`availability()` sayılmaz) · Modül: herhangi bir fonksiyon gövdesi |")
    w("| **S3 · uçtan uca** | S2, gerçek boru hattı testinin içinde | Uçtan uca test listesi: " + ", ".join(f"`{Path(f).name}`" for f in E2E_TEST_FILES) + ", `tests/e2e/*` |")
    w("| **Bağlantı** | Bir kenarın iki ucu **aynı testte** birlikte yürüdü | Kenar başına bağlam kesişimi |")
    w("")
    w("Bir parçayı **tek komutla yeniden doğrulamak** için:")
    w("`python scripts/mimari_harita.py dogrula <ad>` (ör. `dogrula memory_crystal`, `dogrula sensor.identity.maigret`).")
    w("Kartını görmek için: `python scripts/mimari_harita.py nerede <ad>`.")
    w("")
    summ = report.get("ozet", {}) if report else {}
    w("### Sayılarla sistem")
    w("")
    L.extend(_counts_rows(graph, report))
    if summ:
        w("")
        w(f"Bağlantı kanıtı: ölçülebilen **{summ.get('olculen_kenar', 0)}** kenarın **{summ.get('baglanti_kanitli_kenar', 0)}** tanesinin iki ucu aynı testte birlikte yürüdü.")
    w("")
    w("### Hızlı bulucu")
    w("")
    w("| Kavram | Nerede | Kim tetikler | Kanıt | Doğrula |")
    w("| --- | --- | --- | --- | --- |")
    for concept, nids in CONCEPTS.items():
        for i, nid in enumerate(nids):
            n = graph.nodes.get(nid)
            if n is None:
                continue
            label = concept if i == 0 else "↳"
            where = f"`{n.path}`" if n.kind != "kapi" else f"`{n.title}` kapısı · `{n.path}`"
            ins = graph.incoming(nid, _TRIGGER_KINDS)
            w(f"| {label} | {where} | {_md_list(ins, names, 3)} | {_proof_cell(n, report)} | {_verify_cell(n, report)} |")
    w("")
    # ---------------------------------------------------------------- 1
    w("## 1 · Katman haritası")
    w("")
    w("Oklar \"tetikler\" yönündedir; sayı, katmanlar arası benzersiz dosya kenarı adedidir (≥3 olanlar çizilir).")
    w("Sözleşme (veri modeli) kullanımı tetikleme sayılmadığı için çizilmez.")
    w("")
    L.extend(_layer_mermaid(graph))
    present = _present_layers(graph)
    w("")
    w("| Katman | Ne yapar | Dosya | S2 kanıtlı |")
    w("| --- | --- | ---: | ---: |")
    for lay in present:
        nodes = [n for n in graph.nodes.values() if n.layer == lay and n.kind in {"modul", "ui"}]
        el = [n for n in nodes if n.runtime_eligible]
        s2 = sum(1 for n in el if rnodes.get(n.id, {}).get("calisma_zamani"))
        w(f"| {LAYERS[lay]['ad']} | {LAYERS[lay]['not']} | {len(nodes)} | {f'{s2}/{len(el)}' if el and report else '—'} |")
    w("")
    # ---------------------------------------------------------------- 2
    w("## 2 · Ana zincirler (omurga)")
    w("")
    w("Her ok kodda gerçek bir çağrıdır **ve** iki ucun aynı testte birlikte yürüdüğü çalışma zamanında")
    w("ölçülmüştür. Biri koparsa `--check` / CI kırmızı yanar.")
    w("")
    for cid, chain in CHAINS.items():
        w(f"### {chain['baslik']}")
        w("")
        w("```mermaid")
        w("flowchart LR")
        for nid in chain_nodes(chain):
            w(f'  {_mid(nid)}["{names.get(nid, nid)}"]')
        for a, b in chain["kenarlar"]:
            mark = "✅" if f"{a} -> {b}" in proven else ("ölçülmedi" if not report else "❌")
            w(f"  {_mid(a)} -->|{mark}| {_mid(b)}")
        w("```")
        w("")
    # ---------------------------------------------------------------- 3
    w(f"## 3 · Ajanlar ({len(by_kind['ajan'])})")
    w("")
    w("Yürütücü (`agent_core/task_executor.py`) bu tabloyu `self.agents` sözlüğünden kurar; rota")
    w("`cognitive_router` tarafından seçilir. *Koşullu* ajan yalnız bayrağı açıkken kayıtlıdır.")
    w("")
    w("| Ajan | Sınıf · dosya | Ne yapar | Kullandığı servisler | Kanıt | Doğrula |")
    w("| --- | --- | --- | --- | --- | --- |")
    for n in by_kind["ajan"]:
        mod = n.extra["modul"]
        outs = [o for o in graph.outgoing(mod, {"cagirir", "id_ile_cagirir"})]
        tag = " *(koşullu)*" if n.extra.get("kosullu") else ""
        w(f"| `{n.title}`{tag} | `{n.extra['sinif']}` · `{n.path}` | {_esc(n.purpose)} | {_md_list(outs, names)} | {_proof_cell(n, report)} | {_verify_cell(n, report)} |")
    w("")
    # ---------------------------------------------------------------- 4
    w(f"## 4 · Yetenekler ({len(by_kind['yetenek'])})")
    w("")
    w("Tek giriş: `CapabilityRunner.run(id)` → çocuk kilidi → `PolicyKernel` kapıları → adaptörün `run()`'ı.")
    w("Kanıtsız çıktı yoktur: yetenek `EvidenceItem` üretemiyorsa sonucu rapora giremez.")
    w("")
    w("| Yetenek | Tür | Kapılar | Dosya | Kimlikle çağıran | Kanıt | Doğrula |")
    w("| --- | --- | --- | --- | --- | --- | --- |")
    for n in by_kind["yetenek"]:
        callers = graph.incoming(n.id, {"id_ile_cagirir"})
        gates = ", ".join(f"`{g}`" for g in n.extra["kapilar"]) or "—"
        w(f"| `{n.title}` | {n.extra['tur']} | {gates} | `{n.path}` | {_md_list(callers, names, 3)} | {_proof_cell(n, report)} | {_verify_cell(n, report)} |")
    w("")
    # ---------------------------------------------------------------- 5
    w(f"## 5 · Kapılar ({len(by_kind['kapi'])})")
    w("")
    w("Sıra sabittir: **çocuk kilidi** (mutlak, istisnasız) → `vault` → `consent` → `budget` → `rate` → `ENABLE_*`.")
    w("HTTP katmanında aynı kapılar uç girişinde de uygulanır (`backend/api.py`: `_require_vault_open`, `_require_minor_clearance`).")
    w("")
    w("| Kapı | Ne yapar | Koruduğu yetenekler | Kod | Kanıt (test) |")
    w("| --- | --- | --- | --- | --- |")
    for n in sorted(by_kind["kapi"], key=lambda n: ({"mutlak": 0, "yerlesik": 1, "bayrak": 2}[n.extra["tur"]], n.title)):
        guarded = graph.outgoing(n.id, {"korur"})
        g = "tümü" if n.id == "kapi:minor" else _md_list(guarded, {k: k.split(":", 1)[1] for k in guarded}, 3)
        w(f"| `{n.title}` | {_esc(n.purpose)} | {g} | `{n.path}` | S1:{len(n.static_proofs)} |")
    w("")
    # ---------------------------------------------------------------- 6
    w("## 6 · Katman katman tüm modüller")
    w("")
    w("Tetikleyen/tetiklediği sütunları sözleşme (veri modeli) kullanımını içermez.")
    w("")
    for lay in present:
        if lay == "ui":
            continue
        nodes = sorted((n for n in by_kind["modul"] if n.layer == lay), key=lambda n: n.id)
        if not nodes:
            continue
        w(f"### {LAYERS[lay]['ad']} ({len(nodes)})")
        w("")
        w(f"_{LAYERS[lay]['not']}_")
        w("")
        w("| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |")
        w("| --- | --- | --- | --- | --- | --- |")
        for n in nodes:
            ins = graph.incoming(n.id, _TRIGGER_KINDS)
            outs = graph.outgoing(n.id, _TRIGGER_KINDS)
            if lay == "sozlesme":
                users = graph.incoming(n.id, {"sozlesme"})
                ins_cell = f"{len(users)} modül kullanır"
            else:
                ins_cell = _md_list(ins, names)
            ep = n.extra.get("uclar") or []
            purpose = _esc(n.purpose)
            if ep:
                purpose += f" · **{len(ep)} uç**"
            w(f"| `{names[n.id]}`<br>`{n.path}` | {purpose} | {ins_cell} | {_md_list(outs, names)} | {_proof_cell(n, report)} | {_verify_cell(n, report)} |")
        w("")
    # ---------------------------------------------------------------- 7
    w(f"## 7 · Arayüz ({len(by_kind['ui'])} dosya)")
    w("")
    w("`http` kenarları arayüz dosyasında geçen `/api/...` yollarının FastAPI rota tablosuyla eşleşmesidir.")
    w("")
    w("| Dosya | Kim içerir | Çağırdığı API modülleri | İçerdikleri | Kanıt | Doğrula |")
    w("| --- | --- | --- | --- | --- | --- |")
    for n in by_kind["ui"]:
        ins = graph.incoming(n.id, {"icerir"})
        api = graph.outgoing(n.id, {"http"})
        inc = graph.outgoing(n.id, {"icerir"})
        w(f"| `{n.path}` | {_md_list(ins, names, 3)} | {_md_list(api, names, 4)} | {_md_list(inc, names, 4)} | {_proof_cell(n, report)} | {_verify_cell(n, report)} |")
    w("")
    # ---------------------------------------------------------------- 8
    w("## 8 · Kurallar (yeni bir parça eklerken)")
    w("")
    w("1. **Yeni modül** → otomatik haritaya girer; katmanı `LAYER_RULES`'tan gelir. Eşleşmezse `--check` düşer.")
    w("2. **Kanıtsız parça giremez:** ajan/yetenek/kapı için en az bir test (S1) zorunlu; her modülün")
    w("   fonksiyon gövdesi en az bir testte yürümeli (S2). Muafiyet yalnız gerekçeyle (`RUNTIME_EXEMPT`).")
    w("3. **Ana zincir kopamaz:** `CHAINS` içindeki her ok kodda var olmalı ve çalışma zamanında kanıtlı olmalı.")
    w("4. Değişiklikten sonra: `python scripts/mimari_harita.py` (harita) ve gerekirse")
    w("   `python scripts/mimari_harita.py --kanit-kos` (çalışma zamanı raporu). CI ikisini de denetler.")
    w("")
    return "\n".join(L) + "\n"


# =============================================================== CLI: nerede / doğrula
def find_nodes(graph: Graph, query: str) -> List[Node]:
    q = query.strip().lower()
    exact = [n for n in graph.nodes.values() if q in {n.id.lower(), n.title.lower(), n.id.lower().rsplit(".", 1)[-1], n.path.lower()}]
    if exact:
        return sorted(exact, key=lambda n: n.id)
    return sorted((n for n in graph.nodes.values() if q in n.id.lower() or q in n.path.lower()), key=lambda n: n.id)


def card(graph: Graph, n: Node, report: Dict[str, Any]) -> str:
    names = short_names(graph)
    r = report.get("dugumler", {}).get(n.id, {}) if report else {}
    lines = [
        f"■ {n.id}  [{n.kind} · {LAYERS.get(n.layer, {}).get('ad', n.layer)}]",
        f"  Nerede      : {n.path}",
        f"  Ne yapar    : {n.purpose or '—'}",
    ]
    for k, v in sorted(n.extra.items()):
        if v not in (None, "", [], False, {}) and not k.startswith("_"):
            lines.append(f"  {k:<12}: {v}")
    ins = graph.incoming(n.id, _TRIGGER_KINDS)
    outs = graph.outgoing(n.id, _TRIGGER_KINDS)
    lines.append(f"  Kim tetikler: {', '.join(names.get(i, i) for i in ins) or '—'}")
    lines.append(f"  Neyi tetikler: {', '.join(names.get(o, o) for o in outs) or '—'}")
    lines.append(f"  Kanıt S1    : {len(n.static_proofs)} test dosyası" + (f" (ör. {', '.join(sorted(n.static_proofs)[:3])})" if n.static_proofs else ""))
    if n.runtime_eligible:
        if r:
            lines.append(f"  Kanıt S2/S3 : çalışma zamanı={'EVET' if r.get('calisma_zamani') else 'HAYIR'} · uçtan uca={'EVET' if r.get('uctan_uca') else 'hayır'}")
        else:
            lines.append("  Kanıt S2/S3 : ölçülmedi (--kanit-kos)")
    cmd = verify_command(n, report)
    lines.append(f"  Doğrula     : {cmd or '—'}")
    return "\n".join(lines)


# =============================================================== ana
def render(graph: Graph, report: Dict[str, Any]) -> Tuple[str, str]:
    md = to_markdown(graph, report)
    js = json.dumps(to_json(graph, report), ensure_ascii=False, indent=1, sort_keys=False) + "\n"
    return md, js


def run_full_suite_with_contexts(cov_file: str) -> int:
    env = dict(os.environ, COVERAGE_FILE=cov_file, PYTHONPATH=str(REPO))
    cmd = [
        sys.executable, "-m", "pytest", "-n", "auto", "-q", "-p", "no:cacheprovider", "--timeout=300",
        "--cov=agent_core", "--cov=backend", "--cov-context=test", "--cov-report=",
    ]
    print("koşuluyor:", " ".join(cmd), file=sys.stderr)
    return subprocess.call(cmd, cwd=REPO, env=env)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("komut", nargs="?", choices=["nerede", "dogrula"], help="tek parça sorgusu")
    ap.add_argument("sorgu", nargs="?", help="modül/ajan/yetenek/kapı adı")
    ap.add_argument("--check", action="store_true", help="bayatlık + değişmez denetimi (yazmaz)")
    ap.add_argument("--kanit", metavar="COVERAGE", help="coverage (bağlamlı) dosyasından S2/S3 ölç")
    ap.add_argument("--yaz", action="store_true", help="--kanit sonucunu reports/mimari_kanit.json'a yaz")
    ap.add_argument("--kanit-kos", action="store_true", help="tüm testleri bağlamla koş, raporu ve haritayı yaz")
    args = ap.parse_args(argv)

    graph = build_graph()

    if args.komut:
        if not args.sorgu:
            ap.error("sorgu gerekli (ör. nerede memory_crystal)")
        report = load_report()
        hits = find_nodes(graph, args.sorgu)
        if not hits:
            print(f"bulunamadı: {args.sorgu}")
            return 1
        if args.komut == "nerede":
            for n in hits[:8]:
                print(card(graph, n, report))
                print()
            if len(hits) > 8:
                print(f"… {len(hits) - 8} eşleşme daha (sorguyu daraltın)")
            return 0
        n = hits[0]
        cmd = verify_command(n, report)
        print(card(graph, n, report))
        if not cmd:
            print("doğrulama komutu yok (kanıt eksik)")
            return 1
        print("\n$ " + cmd)
        if cmd.startswith("cd frontend && "):
            return subprocess.call(cmd[len("cd frontend && "):].split(), cwd=REPO / "frontend")
        return subprocess.call([sys.executable, "-m", *cmd.split()], cwd=REPO, env=dict(os.environ, PYTHONPATH=str(REPO)))

    if args.kanit_kos:
        cov = str(REPO / ".coverage.mimari")
        rc = run_full_suite_with_contexts(cov)
        if rc not in (0, 1):
            print(f"pytest çıkış kodu {rc}; ölçüm yine de yapılıyor", file=sys.stderr)
        args.kanit, args.yaz = cov, True

    if args.kanit:
        measured = measure_runtime(graph, args.kanit)
        committed = load_report()
        o = measured["ozet"]
        print(
            f"S2 çalışma zamanı: {o['calisma_zamani_kanitli']}/{o['olculen_dugum']} · "
            f"S3 uçtan uca: {o['uctan_uca_kanitli']}/{o['olculen_dugum']} · "
            f"bağlantı: {o['baglanti_kanitli_kenar']}/{o['olculen_kenar']} kenar"
        )
        errs = invariants(graph, measured)
        if args.yaz:
            REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
            REPORT_PATH.write_text(json.dumps(measured, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            md, js = render(graph, measured)
            DOC_PATH.write_text(md, encoding="utf-8")
            JSON_PATH.write_text(js, encoding="utf-8")
            readme = README_PATH.read_text(encoding="utf-8")
            README_PATH.write_text(readme_with_block(readme, to_readme_block(graph, measured)), encoding="utf-8")
            print(f"yazıldı: {rel(REPORT_PATH)}, {rel(DOC_PATH)}, {rel(JSON_PATH)}, README.md")
        else:
            # CI: ölçülen düğüm başına ikili sonuç commit'lenen raporla aynı olmalı.
            def flags(rep: Dict[str, Any]) -> Dict[str, Tuple[bool, bool]]:
                return {k: (v["calisma_zamani"], v["uctan_uca"]) for k, v in rep.get("dugumler", {}).items()}

            # Ortam farkı (ör. CI'da olmayan isteğe bağlı araç) yüzünden küçük
            # sapmalar olabilir: sapma UYARI'dır; mutlak değişmezler HATA'dır.
            a, b = flags(committed), flags(measured)
            drift = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
            for k in drift:
                print(f"UYARI [rapor-sapma] {k}: commit'lenen={a.get(k)} ölçülen={b.get(k)}")
        for e in errs:
            print("HATA", e)
        return 1 if errs else 0

    report = load_report()
    md, js = render(graph, report)
    if args.check:
        stale = []
        if not DOC_PATH.is_file() or DOC_PATH.read_text(encoding="utf-8") != md:
            stale.append(rel(DOC_PATH))
        if not JSON_PATH.is_file() or JSON_PATH.read_text(encoding="utf-8") != js:
            stale.append(rel(JSON_PATH))
        readme = README_PATH.read_text(encoding="utf-8")
        if readme_with_block(readme, to_readme_block(graph, report)) != readme:
            stale.append("README.md (harita özeti bloğu)")
        errs = invariants(graph, report)
        for e in errs:
            print("HATA", e)
        if stale:
            print("BAYAT: " + ", ".join(stale) + " — yeniden üretin: python scripts/mimari_harita.py")
            return 3
        if errs:
            return 1
        print(f"GÜNCEL: harita kaynakla uyumlu · {len(graph.nodes)} düğüm · {len(graph.edges)} kenar · değişmezler temiz")
        return 0
    DOC_PATH.write_text(md, encoding="utf-8")
    JSON_PATH.write_text(js, encoding="utf-8")
    readme = README_PATH.read_text(encoding="utf-8")
    README_PATH.write_text(readme_with_block(readme, to_readme_block(graph, report)), encoding="utf-8")
    errs = invariants(graph, report)
    print(f"yazıldı: {rel(DOC_PATH)}, {rel(JSON_PATH)}, README.md · {len(graph.nodes)} düğüm · {len(graph.edges)} kenar")
    for e in errs:
        print("UYARI", e)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
