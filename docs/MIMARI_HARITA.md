# MİMARİ KANIT HARİTASI

> **Bu dosya `scripts/mimari_harita.py` tarafından ÜRETİLİR — elle düzenlemeyin.**
> Düğümler, kenarlar ve sayılar koddan okunur (AST import grafiği, yürütücünün ajan tablosu,
> yetenek defteri, FastAPI rota tablosu, arayüz dosyaları). Çalışma zamanı sütunları
> `reports/mimari_kanit.json`'dan gelir (`python scripts/mimari_harita.py --kanit-kos`).
> Makine-okunur hâli: [`docs/mimari_harita.json`](mimari_harita.json).

## 0 · Nasıl okunur (60 saniye)

Her satır dört soruyu cevaplar: **Nerede?** (dosya) · **Kim tetikler?** (gelen kenar) ·
**Neyi tetikler?** (giden kenar) · **Nasıl kanıtlı?** (kanıt seviyesi + tek doğrulama komutu).

| Seviye | Anlamı | Nasıl ölçülür |
| --- | --- | --- |
| **S1 · statik** | Bir test bu parçayı doğrudan hedefliyor | Test modülü import ediyor / yetenek kimliğini, uç yolunu ya da kapı adını kullanıyor (AST) |
| **S2 · çalışma zamanı** | Parçanın **fonksiyon gövdesi** bir testte gerçekten yürüdü | `pytest --cov-context=test`; import edilmek sayılmaz. Ajan: kurucu (`__init__`) hariç yöntem gövdesi · Yetenek: yalnız `run()` gövdesi (`availability()` sayılmaz) · Modül: herhangi bir fonksiyon gövdesi |
| **S3 · uçtan uca** | S2, gerçek boru hattı testinin içinde | Uçtan uca test listesi: `test_pipeline_e2e_wiring.py`, `test_holistic_e2e.py`, `test_critical_paths.py`, `test_task_executor_flow.py`, `test_six_stamps_integration.py`, `tests/e2e/*` |
| **Bağlantı** | Bir kenarın iki ucu **aynı testte** birlikte yürüdü | Kenar başına bağlam kesişimi |

Bir parçayı **tek komutla yeniden doğrulamak** için:
`python scripts/mimari_harita.py dogrula <ad>` (ör. `dogrula memory_crystal`, `dogrula sensor.identity.maigret`).
Kartını görmek için: `python scripts/mimari_harita.py nerede <ad>`.

### Sayılarla sistem

| Parça | Adet | S1 kanıtlı | S2 kanıtlı | S3 kanıtlı |
| --- | ---: | ---: | ---: | ---: |
| Python modülü (agent_core + backend) | 224 | 207 | 216/216 | 182/216 |
| Ajan (yürütücüye kayıtlı: 14 + 1 koşullu) | 15 | 15 | 15/15 | 13/15 |
| Yetenek (defterde) | 28 | 28 | 28/28 | 28/28 |
| Kapı (yerleşik + bayrak + çocuk kilidi) | 22 | 22 | — | — |
| Arayüz dosyası (Svelte/TS) | 42 | 42 | — | — |
| HTTP/WebSocket ucu (FastAPI rota tablosu) | 86 | — | — | — |
| Tetikleme kenarı | 1045 | — | — | — |

Bağlantı kanıtı: ölçülebilen **804** kenarın **772** tanesinin iki ucu aynı testte birlikte yürüdü.

### Hızlı bulucu

| Kavram | Nerede | Kim tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- |
| Yürütücü (görev orkestrası) | `agent_core/task_executor.py` | `api`, `support`, `osint_dossier`, +2 | S1:40 S2:✅ S3:✅ | `pytest -q tests/integration/test_task_executor_flow.py tests/unit/test_p0_repairs.py tests/unit/test_wiring_api.py` |
| Rota seçimi (hangi ajan koşar) | `agent_core/services/cognitive_router.py` | `interface`, `task_executor` | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_router_readiness.py tests/unit/test_osint_execution_ownership.py tests/unit/test_wiring_api.py` |
| MemoryCrystal (kristal hafıza) | `agent_core/services/memory_crystal.py` | `task_executor`, `brain_hub`, `forensics_and_memory`, +2 | S1:6 S2:✅ S3:✅ | `pytest -q tests/unit/test_memory_crystal_faz_b.py tests/integration/test_memory_crystal_api_faz_b.py tests/integration/test_holistic_e2e.py` |
| HindsightMemory (geriye dönük hafıza) | `agent_core/services/hindsight_memory.py` | `task_executor`, `tasks` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_hindsight_memory.py tests/unit/test_dependency_health.py tests/unit/test_p0_repairs.py` |
| ChangeTracker (değişim izleme) | `agent_core/services/change_tracker.py` | `deterministic_core`, `task_executor`, `forensics_and_memory`, +2 | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_change_tracker_faz_b.py tests/unit/test_deterministic_math_genesis.py tests/unit/test_p0_repairs.py` |
| Kanonik hafıza | `agent_core/services/canonical_memory.py` | `hindsight_memory`, `task_executor` | S1:19 S2:✅ S3:✅ | `pytest -q tests/unit/test_canonical_memory_recovery.py tests/unit/test_canonical_memory_conflicts.py tests/e2e/test_smoke.py` |
| PolicyKernel (yetenek kapıları) | `agent_core/capabilities/policy.py` | `capabilities`, `registry`, `runner`, +14 | S1:13 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_wiring_guard.py tests/unit/test_mcp_server.py` |
| ↳ | `vault` kapısı · `agent_core/capabilities/policy.py` | — | S1:8 | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_company_capabilities.py` |
| ↳ | `consent` kapısı · `agent_core/capabilities/policy.py` | — | S1:2 | `pytest -q tests/unit/test_consent_and_architecture_contract.py tests/unit/test_capability_spine_faz0.py` |
| ↳ | `budget` kapısı · `agent_core/capabilities/policy.py` | — | S1:2 | `pytest -q tests/unit/test_capability_spine_faz0.py tests/unit/test_consent_and_architecture_contract.py` |
| ↳ | `rate` kapısı · `agent_core/capabilities/policy.py` | — | S1:4 | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_company_capabilities.py` |
| MinorGate (çocuk kilidi) | `agent_core/safety/minor_gate.py` | `osint_investigator`, `runner`, `state_bridge`, +5 | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_minor_gate_api.py tests/unit/test_minor_gate_faz0.py tests/e2e/test_smoke.py` |
| ↳ | `minor (çocuk kilidi)` kapısı · `agent_core/safety/minor_gate.py` | — | S1:5 | `pytest -q tests/unit/test_minor_gate_api.py tests/unit/test_minor_gate_faz0.py` |
| Vault (kasa mandalı) | `agent_core/scraper/vault_gate.py` | `osint_investigator`, `adapters_web`, `egress`, +6 | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_egress_single_spine.py tests/unit/test_phone_probe_security.py tests/unit/test_wiring_api.py` |
| ↳ | `backend/services/vault_state.py` | `api` | S1:— S2:✅ S3:✅ | `pytest -q tests/unit/test_wiring_api.py tests/unit/test_stage2_routes.py tests/e2e/test_smoke.py` |
| ↳ | `vault` kapısı · `agent_core/capabilities/policy.py` | — | S1:8 | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_company_capabilities.py` |
| Rıza defteri | `agent_core/services/consent_ledger.py` | `experimental_routes`, `mission_runner`, `scanner_consent` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_consent_ledger_fail_closed.py tests/unit/test_security_genesis_p0.py tests/unit/test_wiring_api.py` |
| ↳ | `consent` kapısı · `agent_core/capabilities/policy.py` | — | S1:2 | `pytest -q tests/unit/test_consent_and_architecture_contract.py tests/unit/test_capability_spine_faz0.py` |
| Yetenek koşucusu / defteri | `agent_core/capabilities/runner.py` | `osint_investigator`, `capabilities`, `adapters_web`, +12 | S1:12 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_minor_gate_faz0.py tests/unit/test_mcp_server.py` |
| ↳ | `agent_core/capabilities/registry.py` | `osint_investigator`, `capabilities`, `runner`, +18 | S1:19 S2:✅ S3:✅ | `pytest -q tests/unit/test_mcp_tools.py tests/unit/test_mcp_server.py tests/unit/test_uyandir.py` |
| İddia kapısı (kanıtsız iddia engeli) | `agent_core/services/claim_decision_gate.py` | `autonomous_verifier`, `task_executor` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_claim_decision_gate.py tests/unit/test_epistemic_architecture_p0_p1_p2.py tests/unit/test_wiring_timing.py` |
| Hüküm sentezi | `agent_core/services/verdict_synthesizer.py` | `aspasia_chief`, `task_executor` | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_verdict_synthesizer_epistemic.py tests/unit/test_goose_faz1_5_deep_hardening.py tests/unit/test_p0_repairs.py` |
| LLM ağ geçidi | `agent_core/services/llm_gateway.py` | `authenticity_auditor`, `autonomous_verifier`, `lilith_growth`, +13 | S1:68 S2:✅ S3:✅ | `pytest -q tests/unit/test_llm_gateway.py tests/unit/test_llm_gateway_rtk_integration.py tests/e2e/test_smoke.py` |
| Arayüz kökü | `frontend/src/App.svelte` | `main.ts` | S1:6 | `pytest -q tests/unit/test_edge_ws_auth_proxy.py tests/unit/test_status_source_honesty.py` |
| ↳ | `frontend/src/components/UnifiedPinealCockpit.svelte` | `App.svelte` | S1:7 | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |

## 1 · Katman haritası

Oklar "tetikler" yönündedir; sayı, katmanlar arası benzersiz dosya kenarı adedidir (≥3 olanlar çizilir).
Sözleşme (veri modeli) kullanımı tetikleme sayılmadığı için çizilmez.

```mermaid
flowchart LR
  ui["Arayüz (Svelte) · 42"]
  api["API (FastAPI uçları) · 26"]
  guvenlik["HTTP güvenliği · 5"]
  api_servis["API servisleri · 13"]
  orkestrasyon["Orkestrasyon · 6"]
  ajan["Ajanlar · 16"]
  motor["Deterministik motorlar · 9"]
  omurga["Yetenek omurgası · 5"]
  yetenek["Yetenek adaptörleri · 11"]
  kapi["Kapılar (güvenlik/politika) · 14"]
  hafiza["Hafıza katmanları · 8"]
  llm["LLM katmanı · 8"]
  servis["Servisler · 61"]
  yasam["Yaşam kırılması hattı · 17"]
  aspasia["Aspasia (sohbet) · 4"]
  mcp["MCP / araç köprüsü · 8"]
  sensor["Sensörler (kazıyıcı) · 2"]
  sozlesme["Sözleşmeler (veri modelleri) · 11"]
  ui -->|54| api
  api -->|3| ajan
  api -->|14| api_servis
  api -->|4| aspasia
  api -->|16| guvenlik
  api -->|11| hafiza
  api -->|20| kapi
  api -->|7| llm
  api -->|5| mcp
  api -->|28| omurga
  api -->|4| orkestrasyon
  api -->|42| servis
  guvenlik -->|3| kapi
  api_servis -->|3| orkestrasyon
  api_servis -->|3| sensor
  api_servis -->|8| servis
  orkestrasyon -->|15| ajan
  orkestrasyon -->|6| hafiza
  orkestrasyon -->|5| kapi
  orkestrasyon -->|27| servis
  orkestrasyon -->|4| yasam
  ajan -->|10| kapi
  ajan -->|8| llm
  ajan -->|5| omurga
  ajan -->|25| servis
  motor -->|3| servis
  omurga -->|5| kapi
  omurga -->|12| yetenek
  yetenek -->|7| kapi
  yetenek -->|12| omurga
  yetenek -->|17| servis
  kapi -->|3| llm
  kapi -->|4| servis
  hafiza -->|6| servis
  llm -->|3| kapi
  servis -->|3| hafiza
  servis -->|30| kapi
  servis -->|3| motor
  servis -->|19| omurga
  servis -->|3| yasam
  aspasia -->|3| llm
  aspasia -->|4| servis
  mcp -->|5| kapi
  mcp -->|8| omurga
```

| Katman | Ne yapar | Dosya | S2 kanıtlı |
| --- | --- | ---: | ---: |
| Arayüz (Svelte) | Kullanıcının dokunduğu yüzey; yalnız HTTP/WebSocket ile konuşur. | 42 | — |
| API (FastAPI uçları) | Her dış istek buradan girer; kasa/rıza/çocuk kilidi burada da uygulanır. | 26 | 26/26 |
| HTTP güvenliği | Kimlik, hız sınırı, ara katman. | 5 | 5/5 |
| API servisleri | Uçların kullandığı kazıma/araştırma/durum yardımcıları. | 13 | 13/13 |
| Orkestrasyon | Görev durum makinesi, rota, karar; ajanları sırayla tetikler. | 6 | 6/6 |
| Ajanlar | Yürütücüye kayıtlı görev ajanları (LLM'li ya da deterministik). | 16 | 16/16 |
| Deterministik motorlar | LLM'siz ölçüm: 7 sütun, anahtar, belirsizlik. | 9 | 9/9 |
| Yetenek omurgası | Tek sözleşme + tek defter + tek koşucu (Capability Spine). | 5 | 4/4 |
| Yetenek adaptörleri | Dış/yerel araçların tek sözleşmeye bağlanmış hâli. | 11 | 11/11 |
| Kapılar (güvenlik/politika) | Kasa, rıza, bütçe, hız, çocuk kilidi, ENABLE_* bayrakları. | 14 | 13/13 |
| Hafıza katmanları | Görev hafızası, kristal, değişim izleme, anlamsal hafıza, önbellek. | 8 | 8/8 |
| LLM katmanı | Ağ geçidi, model rotası, maliyet tavanları. | 8 | 8/8 |
| Servisler | Alan servisleri (kanıt, kimlik, medya, rapor…). | 61 | 61/61 |
| Yaşam kırılması hattı | Zaman serisi taban çizgisi + sapma tespiti. | 17 | 16/16 |
| Aspasia (sohbet) | Gözlemci persona; telemetri özeti + sohbet, karar verici değildir. | 4 | 4/4 |
| MCP / araç köprüsü | Defterdeki yetenekleri MCP araçları olarak sunar. | 8 | 6/6 |
| Sensörler (kazıyıcı) | Instagram kazıyıcı ve oturum katmanı. | 2 | 2/2 |
| Sözleşmeler (veri modelleri) | Pydantic modelleri; herkes kullanır, kimseyi tetiklemez. | 11 | 8/8 |

## 2 · Ana zincirler (omurga)

Her ok kodda gerçek bir çağrıdır **ve** iki ucun aynı testte birlikte yürüdüğü çalışma zamanında
ölçülmüştür. Biri koparsa `--check` / CI kırmızı yanar.

### Analiz akışı: API → yürütücü → rota → ajanlar → doğrulama kapısı

```mermaid
flowchart LR
  backend_api["api"]
  agent_core_task_executor["task_executor"]
  agent_core_services_cognitive_router["cognitive_router"]
  ajan_osint_investigator["ajan:osint_investigator"]
  ajan_autonomous_verifier["ajan:autonomous_verifier"]
  agent_core_agents_autonomous_verifier["autonomous_verifier"]
  agent_core_services_claim_decision_gate["claim_decision_gate"]
  agent_core_services_search_engine["search_engine"]
  backend_api -->|✅| agent_core_task_executor
  agent_core_task_executor -->|✅| agent_core_services_cognitive_router
  agent_core_task_executor -->|✅| ajan_osint_investigator
  agent_core_task_executor -->|✅| ajan_autonomous_verifier
  ajan_autonomous_verifier -->|✅| agent_core_agents_autonomous_verifier
  agent_core_agents_autonomous_verifier -->|✅| agent_core_services_claim_decision_gate
  agent_core_task_executor -->|✅| agent_core_services_search_engine
```

### Deterministik 7 sütun: yürütücü → orkestratör → motorlar

```mermaid
flowchart LR
  agent_core_task_executor["task_executor"]
  agent_core_engines_pillar_orchestrator["pillar_orchestrator"]
  agent_core_engines_strata_engine["strata_engine"]
  agent_core_engines_void_engine["void_engine"]
  agent_core_engines_key_engine["key_engine"]
  agent_core_task_executor -->|✅| agent_core_engines_pillar_orchestrator
  agent_core_engines_pillar_orchestrator -->|✅| agent_core_engines_strata_engine
  agent_core_engines_pillar_orchestrator -->|✅| agent_core_engines_void_engine
  agent_core_engines_pillar_orchestrator -->|✅| agent_core_engines_key_engine
```

### Kanıt → iddia birleştirme → hüküm (sentez yalnız kanıt kimliğiyle)

```mermaid
flowchart LR
  agent_core_task_executor["task_executor"]
  agent_core_services_upstream_findings["upstream_findings"]
  agent_core_services_claim_aggregator["claim_aggregator"]
  agent_core_services_tier2_evidence_adapter["tier2_evidence_adapter"]
  agent_core_services_verdict_synthesizer["verdict_synthesizer"]
  agent_core_task_executor -->|✅| agent_core_services_upstream_findings
  agent_core_task_executor -->|✅| agent_core_services_claim_aggregator
  agent_core_task_executor -->|✅| agent_core_services_tier2_evidence_adapter
  agent_core_task_executor -->|✅| agent_core_services_verdict_synthesizer
```

### Hafıza katmanları: kristal + geriye dönük hafıza + değişim izleme

```mermaid
flowchart LR
  agent_core_task_executor["task_executor"]
  agent_core_services_memory_crystal["memory_crystal"]
  agent_core_services_hindsight_memory["hindsight_memory"]
  agent_core_services_change_tracker["change_tracker"]
  agent_core_services_memory_injector["memory_injector"]
  backend_routes_forensics_and_memory["forensics_and_memory"]
  agent_core_task_executor -->|✅| agent_core_services_memory_crystal
  agent_core_task_executor -->|✅| agent_core_services_hindsight_memory
  agent_core_task_executor -->|✅| agent_core_services_change_tracker
  agent_core_task_executor -->|✅| agent_core_services_memory_injector
  backend_routes_forensics_and_memory -->|✅| agent_core_services_memory_crystal
```

### Yetenek omurgası: koşucu → defter + politika kapısı → adaptör

```mermaid
flowchart LR
  backend_routes_forensics_and_memory["forensics_and_memory"]
  agent_core_capabilities_runner["runner"]
  agent_core_capabilities_registry["registry"]
  agent_core_capabilities_policy["policy"]
  agent_core_safety_minor_gate["safety.minor_gate"]
  agent_core_capabilities_state["state"]
  backend_routes_forensics_and_memory -->|✅| agent_core_capabilities_runner
  agent_core_capabilities_runner -->|✅| agent_core_capabilities_registry
  agent_core_capabilities_runner -->|✅| agent_core_capabilities_policy
  agent_core_capabilities_runner -->|✅| agent_core_safety_minor_gate
  agent_core_capabilities_state -->|✅| agent_core_capabilities_policy
```

### Güvenlik kapıları HTTP girişinde: kasa + çocuk kilidi + rıza

```mermaid
flowchart LR
  backend_api["api"]
  agent_core_scraper_vault_gate["vault_gate"]
  backend_routes_minor_gate["routes.minor_gate"]
  agent_core_safety_minor_gate["safety.minor_gate"]
  backend_routes_mission_runner["mission_runner"]
  agent_core_services_consent_ledger["consent_ledger"]
  backend_api -->|✅| agent_core_scraper_vault_gate
  backend_routes_minor_gate -->|✅| agent_core_safety_minor_gate
  backend_routes_mission_runner -->|✅| agent_core_services_consent_ledger
```

### Aspasia sohbeti (gözlemci; karar vermez)

```mermaid
flowchart LR
  backend_api["api"]
  agent_core_aspasia_aspasia_chief["aspasia_chief"]
  agent_core_services_verdict_synthesizer["verdict_synthesizer"]
  backend_api -->|✅| agent_core_aspasia_aspasia_chief
  agent_core_aspasia_aspasia_chief -->|✅| agent_core_services_verdict_synthesizer
```

## 3 · Ajanlar (15)

Yürütücü (`agent_core/task_executor.py`) bu tabloyu `self.agents` sözlüğünden kurar; rota
`cognitive_router` tarafından seçilir. *Koşullu* ajan yalnız bayrağı açıkken kayıtlıdır.

| Ajan | Sınıf · dosya | Ne yapar | Kullandığı servisler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `authenticity_auditor` | `AuthenticityAuditorAgent` · `agent_core/agents/authenticity_auditor.py` | Kullanıcının beyanları (bio/post) ile görsel kanıtlar (fotoğraflardaki nesneler, | `confidence`, `llm_gateway`, `upstream_findings` | S1:4 S2:✅ S3:— | `pytest -q tests/unit/test_authenticity_auditor.py tests/unit/test_final_spec_compliance.py tests/unit/test_p1_1_unavailable_contract.py` |
| `autonomous_verifier` | `AutonomousVerifier` · `agent_core/agents/autonomous_verifier.py` | Hedef profilindeki doğrulanabilir iddiaları dış kaynaklarla teyit eder. | `claim_decision_gate`, `jury_consensus`, `llm_gateway`, `pillar_evidence_adapter`, +2 | S1:19 S2:✅ S3:✅ | `pytest -q tests/unit/test_p0_repairs.py tests/unit/test_model_chains.py tests/integration/test_holistic_e2e.py` |
| `cognitive_profiler` | `CognitiveProfilerAgent` · `agent_core/agents/cognitive_profiler.py` | Hedefin dilbilimsel tonunu, iletişim üslubunu, karmaşıklık düzeyini | `target_psyche_profiler` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_cognitive_profiler.py tests/unit/test_p1_1_unavailable_contract.py tests/unit/test_wiring_timing.py` |
| `depth_analyst` | `DepthAnalyst` · `agent_core/agents/depth_analyst.py` | P1 + P7 + P8 Derinlik ve Gerçeklik Analisti. | `quote_guard`, `upstream_findings` | S1:12 S2:✅ S3:✅ | `pytest -q tests/unit/test_depth_analyst_verification_context.py tests/unit/test_model_chains.py tests/unit/test_p0_repairs.py` |
| `friction_detector` | `FrictionDetectorAgent` · `agent_core/agents/friction_detector.py` | Hedefin sınırlarını, hassasiyetlerini, yorulma/şikayet noktalarını | `target_psyche_profiler` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_friction_detector.py tests/unit/test_p1_1_unavailable_contract.py tests/unit/test_wiring_timing.py` |
| `human_behavior` | `HumanBehaviorAnalyzer` · `agent_core/agents/human_behavior.py` | Dijital Cold Reading & Mikro-Analiz Ajanı | `egress`, `confidence`, `upstream_findings`, `security` | S1:10 S2:✅ S3:✅ | `pytest -q tests/unit/test_human_behavior.py tests/unit/test_human_behavior_evidence_contract.py tests/integration/test_holistic_e2e.py` |
| `interpreter` *(koşullu)* | `InterpreterAgent` · `agent_core/agents/interpreter_agent.py` | Pineal-Heretic Tactical Code Interpreter Agent. | — | S1:3 S2:✅ S3:— | `pytest -q tests/unit/test_p1_6_interpreter_registry.py tests/test_interpreter_agent.py` |
| `lilith_growth` | `LilithGrowthAgent` · `agent_core/agents/lilith_growth.py` | Aspasia'nın 360° insan analizini viral sosyal medya içeriklerine dönüştüren ajan. | `egress`, `confidence`, `llm_gateway` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_lilith_growth.py tests/unit/test_p3_lilith_cli.py tests/unit/test_p0_repairs.py` |
| `mirror_truth` | `MirrorOfTruth` · `agent_core/agents/mirror_truth.py` | Ayna (Mirror of Truth) — kullanıcının çekirdek frekansı ile yüzey personası. | `confidence`, `llm_gateway`, `upstream_findings` | S1:7 S2:✅ S3:✅ | `pytest -q tests/unit/test_config_contract.py tests/unit/test_confidence_honesty.py tests/unit/test_wiring_api.py` |
| `osint_investigator` | `OsintInvestigatorAgent` · `agent_core/agents/osint_investigator.py` | SOTA (State of the Art) OSINT katmanı. | `capabilities`, `base`, `egress`, `registry`, +12 | S1:9 S2:✅ S3:✅ | `pytest -q tests/unit/test_osint_investigator.py tests/unit/test_holehe_scanner.py tests/unit/test_wiring_api.py` |
| `passion_mapper` | `PassionMapperAgent` · `agent_core/agents/passion_mapper.py` | Hedefin neşe, yaratıcılık, tutku ve entelektüel ilgi alanlarını | `target_psyche_profiler` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_passion_mapper.py tests/integration/test_live_fixes_2026_09.py tests/unit/test_wiring_timing.py` |
| `pattern_interrupt` | `PatternInterrupt` · `agent_core/agents/pattern_interrupt.py` | Beklenti kırma ve mesaj üretimi. | `confidence`, `timing_forensics`, `upstream_findings` | S1:9 S2:✅ S3:✅ | `pytest -q tests/unit/test_pattern_interrupt_grounding.py tests/unit/test_final_sweep_honesty.py tests/unit/test_wiring_timing.py` |
| `resonance_calc` | `ResonanceCalculator` · `agent_core/agents/resonance_calculator.py` | İki profil arasındaki rezonansı, gerçek kanıt alanlarını karşılaştırarak | — | S1:8 S2:✅ S3:✅ | `pytest -q tests/unit/test_resonance.py tests/unit/test_p0_repairs.py tests/integration/test_holistic_e2e.py` |
| `resonance_synthesizer` | `ResonanceSynthesizerAgent` · `agent_core/agents/resonance_synthesizer.py` | Kullanıcının profili/değerleri ile hedefin tutkularını, hassasiyetlerini | `confidence`, `llm_gateway`, `upstream_findings` | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_resonance_synthesizer.py tests/unit/test_model_chains.py tests/integration/test_holistic_e2e.py` |
| `shadow_executor` | `ShadowExecutor` · `agent_core/shadow/shadow_executor.py` | Gölge yürütücü — NLP katmanlarını temel mesajın ÜZERİNE bindirir. | `mirror_truth`, `pattern_interrupt`, `dark_nlp`, `dark_triad`, +2 | S1:9 S2:✅ S3:✅ | `pytest -q tests/unit/test_config_contract.py tests/unit/test_gorev2_artiklar.py tests/unit/test_p0_repairs.py` |

## 4 · Yetenekler (28)

Tek giriş: `CapabilityRunner.run(id)` → çocuk kilidi → `PolicyKernel` kapıları → adaptörün `run()`'ı.
Kanıtsız çıktı yoktur: yetenek `EvidenceItem` üretemiyorsa sonucu rapora giremez.

| Yetenek | Tür | Kapılar | Dosya | Kimlikle çağıran | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- | --- |
| `analyzer.media.frames` | analyzer | `ENABLE_MEDIA_FORENSICS`, `vault` | `agent_core/capabilities/adapters_media.py` | `report_factory`, `forensics_and_memory` | S1:2 S2:✅ S3:✅ | `pytest -q tests/integration/test_media_api_faz_d.py tests/e2e/test_capability_reachability_e2e.py` |
| `analyzer.media.similarity` | analyzer | `ENABLE_MEDIA_FORENSICS`, `vault` | `agent_core/capabilities/adapters_media.py` | `report_factory`, `forensics_and_memory` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_media_forensics.py tests/e2e/test_capability_reachability_e2e.py` |
| `extractor.identity.socid` | extractor | `vault` | `agent_core/capabilities/adapters_osint.py` | `profile_deep_scan`, `profile_router` | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_minor_gate_faz0.py tests/unit/test_capability_spine_faz0.py` |
| `extractor.media.transcript` | extractor | `ENABLE_MEDIA_FORENSICS`, `vault` | `agent_core/capabilities/adapters_media.py` | `forensics_and_memory` | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_media_forensics.py tests/integration/test_media_api_faz_d.py tests/e2e/test_capability_reachability_e2e.py` |
| `extractor.text.language` | extractor | `vault` | `agent_core/capabilities/adapters_language.py` | `routes.language` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_language_capabilities.py tests/unit/test_mcp_tools.py tests/integration/test_language_api_faz_d.py` |
| `extractor.text.translate_local` | extractor | `ENABLE_LOCAL_TRANSLATE`, `vault` | `agent_core/capabilities/adapters_language.py` | `routes.language` | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_mcp_tools.py tests/unit/test_language_capabilities.py tests/integration/test_language_api_faz_d.py` |
| `extractor.web.crawl4ai` | extractor | `ENABLE_CRAWL4AI`, `vault` | `agent_core/capabilities/adapters_web.py` | — | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_crawl_enricher.py tests/e2e/test_capability_reachability_e2e.py` |
| `extractor.web.scrapling` | extractor | `ENABLE_SCRAPLING`, `vault` | `agent_core/capabilities/adapters_web.py` | — | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_retina_faz_a_wiring.py tests/unit/test_language_capabilities.py` |
| `extractor.web.trafilatura` | extractor | `vault` | `agent_core/capabilities/adapters_web.py` | — | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_language_capabilities.py tests/e2e/test_capability_reachability_e2e.py` |
| `renderer.report.diagram` | renderer | `ENABLE_REPORT_FACTORY`, `vault` | `agent_core/capabilities/adapters_report_factory.py` | `reports` | S1:2 S2:✅ S3:✅ | `pytest -q tests/e2e/test_capability_reachability_e2e.py tests/integration/test_report_capabilities.py` |
| `renderer.report.pdf` | renderer | `ENABLE_REPORT_FACTORY`, `vault` | `agent_core/capabilities/adapters_report_factory.py` | `reports` | S1:3 S2:✅ S3:✅ | `pytest -q tests/e2e/test_capability_reachability_e2e.py tests/integration/test_report_capabilities.py` |
| `renderer.report.video` | renderer | `ENABLE_REPORT_FACTORY`, `vault` | `agent_core/capabilities/adapters_report_factory.py` | `reports` | S1:2 S2:✅ S3:✅ | `pytest -q tests/e2e/test_capability_reachability_e2e.py tests/integration/test_report_capabilities.py` |
| `sensor.company.harvester` | sensor | `ENABLE_COMPANY_TARGETING`, `rate`, `vault` | `agent_core/capabilities/adapters_company.py` | `brain_hub`, `company` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_company_capabilities.py tests/e2e/test_capability_reachability_e2e.py` |
| `sensor.company.people` | sensor | `ENABLE_COMPANY_TARGETING`, `vault` | `agent_core/capabilities/adapters_company.py` | `company` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_company_capabilities.py tests/e2e/test_capability_reachability_e2e.py` |
| `sensor.company.seo` | sensor | `ENABLE_COMPANY_TARGETING`, `vault` | `agent_core/capabilities/adapters_company.py` | `company` | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_company_capabilities.py tests/e2e/test_capability_reachability_e2e.py tests/integration/test_company_api_faz_d.py` |
| `sensor.identity.handle_probe` | sensor | `ENABLE_CROSS_PLATFORM`, `vault` | `agent_core/capabilities/adapters_identity.py` | `osint_investigator` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_handle_probe_cross_platform.py tests/e2e/test_capability_reachability_e2e.py` |
| `sensor.identity.holehe` | sensor | `ENABLE_HOLEHE`, `vault` | `agent_core/capabilities/adapters_osint.py` | `osint_investigator`, `task_executor` | S1:6 S2:✅ S3:✅ | `pytest -q tests/unit/test_holehe_evidence_honesty.py tests/unit/test_minor_gate_faz0.py tests/unit/test_holehe_scanner.py` |
| `sensor.identity.maigret` | sensor | `ENABLE_MAIGRET`, `vault` | `agent_core/capabilities/adapters_osint.py` | `osint_investigator`, `task_executor` | S1:9 S2:✅ S3:✅ | `pytest -q tests/unit/test_maigret_db_env.py tests/unit/test_mcp_tools.py tests/unit/test_maigret_scanner.py` |
| `sensor.identity.phone_probe` | sensor | `consent`, `vault` | `agent_core/capabilities/adapters_identity.py` | `brain_hub`, `commander` | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_phone_probe_security.py tests/unit/test_capability_spine_faz0.py tests/e2e/test_capability_reachability_e2e.py` |
| `sensor.ig.instagrapi` | sensor | `ENABLE_IG_SECONDARY`, `rate`, `vault` | `agent_core/capabilities/adapters_sensors.py` | `profile_deep_scan`, `profile_router` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_consent_gate_wiring.py tests/e2e/test_capability_reachability_e2e.py` |
| `sensor.media.fetch` | sensor | `ENABLE_MEDIA_FORENSICS`, `rate`, `vault` | `agent_core/capabilities/adapters_media.py` | `forensics_and_memory` | S1:2 S2:✅ S3:✅ | `pytest -q tests/integration/test_media_api_faz_d.py tests/e2e/test_capability_reachability_e2e.py` |
| `sensor.search.searxng` | sensor | `ENABLE_SEARXNG`, `vault` | `agent_core/capabilities/adapters_sensors.py` | `search_engine` | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_retina_faz_a_wiring.py tests/e2e/test_capability_reachability_e2e.py` |
| `sensor.web.agent_reach` | extractor | `ENABLE_AGENT_REACH`, `vault` | `agent_core/capabilities/adapters_sensors.py` | `platform_registry` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_agent_reach_contract.py tests/unit/test_retina_faz_a.py tests/e2e/test_capability_reachability_e2e.py` |
| `sensor.x.twscrape` | sensor | `ENABLE_X_SENSOR`, `rate`, `vault` | `agent_core/capabilities/adapters_sensors.py` | `platform_registry`, `profile_deep_scan`, `profile_router`, +3 | S1:6 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_deep_url_cables.py tests/e2e/test_capability_reachability_e2e.py` |
| `verifier.jury.local` | verifier | `ENABLE_LOCAL_JURY`, `vault` | `agent_core/capabilities/adapters_jury.py` | `forensics_and_memory` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_local_jury_capability.py tests/e2e/test_capability_reachability_e2e.py tests/integration/test_jury_api_faz_d.py` |
| `voice.report.script` | renderer | `vault` | `agent_core/capabilities/adapters_report.py` | `services.speech` | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_speech_report_faz_c.py tests/integration/test_speech_api_faz_c.py tests/e2e/test_capability_reachability_e2e.py` |
| `voice.stt.local` | extractor | `ENABLE_LOCAL_STT`, `vault` | `agent_core/capabilities/adapters_voice.py` | `services.speech` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_speech_faz_c.py tests/unit/test_stt_multipart_engine.py tests/e2e/test_capability_reachability_e2e.py` |
| `voice.tts.local` | renderer | `ENABLE_LOCAL_TTS`, `vault` | `agent_core/capabilities/adapters_voice.py` | `services.speech` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_mcp_tools.py tests/unit/test_speech_faz_c.py tests/integration/test_speech_api_faz_c.py` |

## 5 · Kapılar (22)

Sıra sabittir: **çocuk kilidi** (mutlak, istisnasız) → `vault` → `consent` → `budget` → `rate` → `ENABLE_*`.
HTTP katmanında aynı kapılar uç girişinde de uygulanır (`backend/api.py`: `_require_vault_open`, `_require_minor_clearance`).

| Kapı | Ne yapar | Koruduğu yetenekler | Kod | Kanıt (test) |
| --- | --- | --- | --- | --- |
| `minor (çocuk kilidi)` | 18 yaş altı araştırılamaz; koşucu politika kapılarından ÖNCE uygular. | tümü | `agent_core/safety/minor_gate.py` | S1:5 |
| `budget` | Harcama tavanı: bütçe yoksa ücretli yetenek koşmaz. | — | `agent_core/capabilities/policy.py` | S1:2 |
| `consent` | Bireysel hedefte subject_consent beyanı (fail-closed). | `sensor.identity.phone_probe` | `agent_core/capabilities/policy.py` | S1:2 |
| `rate` | Hız sınırı: kota aşımında koşu reddedilir. | `sensor.company.harvester`, `sensor.ig.instagrapi`, `sensor.media.fetch`, +1 | `agent_core/capabilities/policy.py` | S1:4 |
| `vault` | Kasa mandalı: kilitliyken hiçbir dış ağ/tarayıcı hareketi olamaz. | `analyzer.media.frames`, `analyzer.media.similarity`, `extractor.identity.socid`, +25 | `agent_core/capabilities/policy.py` | S1:8 |
| `ENABLE_AGENT_REACH` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `sensor.web.agent_reach` | `agent_core/capabilities/state.py` | S1:1 |
| `ENABLE_COMPANY_TARGETING` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `sensor.company.harvester`, `sensor.company.people`, `sensor.company.seo` | `agent_core/capabilities/state.py` | S1:5 |
| `ENABLE_CRAWL4AI` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `extractor.web.crawl4ai` | `agent_core/capabilities/state.py` | S1:7 |
| `ENABLE_CROSS_PLATFORM` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `sensor.identity.handle_probe` | `agent_core/capabilities/state.py` | S1:8 |
| `ENABLE_HOLEHE` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `sensor.identity.holehe` | `agent_core/capabilities/state.py` | S1:10 |
| `ENABLE_IG_SECONDARY` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `sensor.ig.instagrapi` | `agent_core/capabilities/state.py` | S1:3 |
| `ENABLE_INTERPRETER` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | — | `agent_core/capabilities/state.py` | S1:7 |
| `ENABLE_LOCAL_JURY` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `verifier.jury.local` | `agent_core/capabilities/state.py` | S1:3 |
| `ENABLE_LOCAL_STT` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `voice.stt.local` | `agent_core/capabilities/state.py` | S1:3 |
| `ENABLE_LOCAL_TRANSLATE` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `extractor.text.translate_local` | `agent_core/capabilities/state.py` | S1:7 |
| `ENABLE_LOCAL_TTS` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `voice.tts.local` | `agent_core/capabilities/state.py` | S1:5 |
| `ENABLE_MAIGRET` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `sensor.identity.maigret` | `agent_core/capabilities/state.py` | S1:17 |
| `ENABLE_MEDIA_FORENSICS` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `analyzer.media.frames`, `analyzer.media.similarity`, `extractor.media.transcript`, +1 | `agent_core/capabilities/state.py` | S1:3 |
| `ENABLE_REPORT_FACTORY` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `renderer.report.diagram`, `renderer.report.pdf`, `renderer.report.video` | `agent_core/capabilities/state.py` | S1:4 |
| `ENABLE_SCRAPLING` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `extractor.web.scrapling` | `agent_core/capabilities/state.py` | S1:2 |
| `ENABLE_SEARXNG` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `sensor.search.searxng` | `agent_core/capabilities/state.py` | S1:4 |
| `ENABLE_X_SENSOR` | Yönetilen ENABLE_* bayrağı (kapalıysa korunan yetenek koşmaz). | `sensor.x.twscrape` | `agent_core/capabilities/state.py` | S1:5 |

## 6 · Katman katman tüm modüller

Tetikleyen/tetiklediği sütunları sözleşme (veri modeli) kullanımını içermez.

### API (FastAPI uçları) (26)

_Her dış istek buradan girer; kasa/rıza/çocuk kilidi burada da uygulanır._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `api`<br>`backend/api.py` | FastAPI yüzeyi — HTTP, WS ve OpenAI-uyumlu uçların TEK montaj noktası. · **4 uç** | `browser_routes`, `experimental_routes`, `forensics_and_memory`, `routes.minor_gate`, +11 | `aspasia_chief`, `interface`, `capabilities`, `registry`, +58 | S1:95 S2:✅ S3:✅ | `pytest -q tests/unit/test_wiring_api.py tests/unit/test_minor_gate_api.py tests/e2e/test_smoke.py` |
| `brain_hub`<br>`backend/routes/brain_hub.py` | Birleşik Beyin Yönlendirici & 2-Profil Yetenek Merkezi — ``/api/brain/*``. · **2 uç** | `api`, `UnifiedPinealCockpit.svelte`, `CrossScanTab.svelte`, `SystemToolsTab.svelte` | `capabilities`, `base`, `registry`, `runner`, +10 | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_brain_hub_gates.py tests/unit/test_wiring_guard.py tests/unit/test_live_gate_repairs.py` |
| `browser_routes`<br>`backend/routes/browser_routes.py` | Extracted route module: browser_routes (GENESIS G4 monolith split). · **9 uç** | `api`, `BrowserControlTab.svelte` | `browser_session`, `api`, `routes.minor_gate` | S1:4 S2:✅ S3:— | `pytest -q tests/unit/test_minor_gate_api.py tests/unit/test_vault_egress_lock.py tests/unit/test_vault_manual_lock.py` |
| `commander`<br>`backend/routes/commander.py` | Komutan & Ajan Konseyi Modülü — POST /api/commander/dispatch & POST /api/commander/inject · **3 uç** | `hook_studio`, `vault_and_agents`, `UnifiedPinealCockpit.svelte`, `CrossScanTab.svelte`, +1 | `capabilities`, `base`, `registry`, `runner`, +3 | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_commander_evidence_store.py tests/unit/test_hook_studio.py tests/e2e/test_capability_reachability_e2e.py` |
| `company`<br>`backend/routes/company.py` | Kurum hedefi uçları — ``/api/company/*`` (status · scan). · **2 uç** | `api`, `forensics_and_memory`, `CompanyTab.svelte` | `capabilities`, `base`, `policy`, `registry`, +5 | S1:5 S2:✅ S3:✅ | `pytest -q tests/integration/test_company_api_faz_d.py tests/unit/test_wiring_guard.py tests/unit/test_live_gate_repairs.py` |
| `deterministic`<br>`backend/routes/deterministic.py` | GENESIS G2.2 — Pineal Deterministic Intelligence API rotası. · **1 uç** | `api`, `WelcomeLanding.svelte`, `DeterministicWorkbench.svelte` | `deterministic_core`, `archive_ingestion`, `report_factory`, `task_access` | S1:1 S2:✅ S3:— | `pytest -q tests/unit/test_deterministic_intelligence_contract.py` |
| `experimental_routes`<br>`backend/routes/experimental_routes.py` | Extracted route module: experimental_routes (GENESIS G4 monolith split). · **13 uç** | `api`, `forensics_and_memory`, `UnifiedPinealCockpit.svelte`, `AspasiaChatTab.svelte`, +2 | `state`, `dark_triad`, `consent_ledger`, `crawl_enricher`, +8 | S1:23 S2:✅ S3:✅ | `pytest -q tests/unit/test_wiring_guard.py tests/unit/test_crawl_enricher.py tests/unit/test_holehe_scanner.py` |
| `forensics_and_memory`<br>`backend/routes/forensics_and_memory.py` | Extracted route module: forensics_and_memory (GENESIS G4 monolith split). · **14 uç** | `api`, `SupportPanel.svelte`, `UnifiedPinealCockpit.svelte`, `MediaVoiceTab.svelte`, +4 | `capabilities`, `base`, `policy`, `registry`, +24 | S1:30 S2:✅ S3:✅ | `pytest -q tests/unit/test_wiring_api.py tests/unit/test_wiring_guard.py tests/unit/test_graph_faz_b.py` |
| `hook_studio`<br>`backend/routes/hook_studio.py` | İlk Temas & Etkileme Kancası Stüdyosu — ``POST /api/hook/generate``. · **2 uç** | `api`, `lilith`, `LilithStudioTab.svelte` | `confidence`, `epistemic`, `llm_gateway`, `uncertainty_engine`, +1 | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_hook_studio.py tests/unit/test_wiring_guard.py tests/unit/test_brain_hub_gates.py` |
| `routes.language`<br>`backend/routes/language.py` | Dil hattı uçları — ``/api/language/*`` (status · detect · translate). · **3 uç** | `api`, `SystemToolsTab.svelte` | `base`, `policy`, `registry`, `runner`, +4 | S1:4 S2:✅ S3:✅ | `pytest -q tests/integration/test_language_api_faz_d.py tests/integration/test_language_transport_contract.py tests/e2e/test_capability_reachability_e2e.py` |
| `lilith`<br>`backend/routes/lilith.py` | Birleşik LILITH Strateji & Karşı-Hamle Hattı — ``POST /api/lilith/strategy``. · **1 uç** | `api`, `brain_hub`, `UnifiedPinealCockpit.svelte`, `LilithStudioTab.svelte` | `lilith_growth`, `llm_gateway`, `neuro_signals`, `shadow_executor`, +1 | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_wiring_guard.py tests/integration/test_pipeline_e2e_wiring.py` |
| `routes.minor_gate`<br>`backend/routes/minor_gate.py` | Extracted route module: minor_gate (GENESIS G4 monolith split). · **4 uç** | `api`, `browser_routes`, `experimental_routes`, `forensics_and_memory`, +3 | `safety`, `safety.minor_gate`, `api` | S1:7 S2:✅ S3:✅ | `pytest -q tests/unit/test_minor_gate_api.py tests/unit/test_task_ownership.py tests/unit/test_wiring_api.py` |
| `mission_runner`<br>`backend/routes/mission_runner.py` | Extracted route module: mission_runner (GENESIS G4 monolith split). · **1 uç** | `api`, `experimental_routes`, `openai_compat`, `UnifiedPinealCockpit.svelte` | `capabilities`, `policy`, `registry`, `state`, +9 | S1:16 S2:✅ S3:✅ | `pytest -q tests/unit/test_wiring_api.py tests/unit/test_wiring_guard.py tests/unit/test_holehe_scanner.py` |
| `routes.mobile_coach`<br>`backend/routes/mobile_coach.py` | Mobil danışman (koç) köprüsü — ``POST /api/mobile/coach``. · **1 uç** | `api`, `AspasiaChatTab.svelte` | `aspasia.mobile_coach` | S1:3 S2:✅ S3:— | `pytest -q tests/unit/test_mobile_coach_bridge.py tests/unit/test_security_genesis_p0.py` |
| `openai_compat`<br>`backend/routes/openai_compat.py` | Extracted route module: openai_compat (GENESIS G4 monolith split). | `api` | `llm_gateway`, `api`, `mission_runner` | S1:— S2:✅ S3:✅ | `pytest -q tests/e2e/test_openai_compatibility.py` |
| `preflight`<br>`backend/routes/preflight.py` | Hedef ön-kontrol (preflight) uç noktası: ``POST /api/target/preflight``. · **2 uç** | `api`, `UnifiedPinealCockpit.svelte` | `state`, `platform_registry`, `alternative_authorization` | S1:7 S2:✅ S3:✅ | `pytest -q tests/unit/test_stage2_routes.py tests/unit/test_minor_gate_api.py tests/e2e/test_capability_reachability_e2e.py` |
| `public_demo`<br>`backend/routes/public_demo.py` | Herkese açık (token'sız) salt-okunur uçlar: 2 örnek analiz raporu + yasal uyarı. · **3 uç** | `api`, `UnifiedPinealCockpit.svelte`, `ReportsMemoryTab.svelte` | `legal` | S1:1 S2:✅ S3:— | `pytest -q tests/unit/test_public_showcase.py` |
| `reports`<br>`backend/routes/reports.py` | Rapor fabrikası uç noktaları: durum, üretim, geçmiş ve dosya indirme. · **5 uç** | `api`, `UnifiedPinealCockpit.svelte`, `DeterministicWorkbench.svelte`, `HistoryReportModal.svelte`, +1 | `base`, `policy`, `registry`, `runner`, +7 | S1:8 S2:✅ S3:✅ | `pytest -q tests/unit/test_stage2_routes.py tests/unit/test_public_showcase.py tests/unit/test_live_gate_repairs.py` |
| `routes.speech`<br>`backend/routes/speech.py` | Authenticated speech API routes; speech generation remains local-first. | `api` | `services.speech` | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_stt_multipart_engine.py tests/integration/test_speech_api_faz_c.py tests/unit/test_security_genesis_p0.py` |
| `speech_audio`<br>`backend/routes/speech_audio.py` | Private, time-bounded playback endpoint for generated TTS WAV files. | `api` | `adapters_voice`, `security` | S1:— S2:✅ S3:— | `pytest -q tests/unit/test_speech_operator_isolation.py tests/integration/test_speech_api_faz_c.py` |
| `speech_state`<br>`backend/routes/speech_state.py` | Small route helper for identity-bound speech playback state transitions. | `api` | `adapters_voice`, `services.speech`, `api` | S1:1 S2:✅ S3:✅ | `pytest -q tests/integration/test_speech_api_faz_c.py tests/unit/test_wiring_api.py tests/unit/test_graph_faz_b.py` |
| `support`<br>`backend/routes/support.py` | Destek & güvenli devam (resume) uçları — ``backend/routes`` fabrika düzeni. · **3 uç** | `api`, `SupportPanel.svelte`, `UnifiedPinealCockpit.svelte`, `ReportsMemoryTab.svelte`, +1 | `task_executor`, `security`, `checkpoint_store`, `task_access`, +1 | S1:10 S2:✅ S3:✅ | `pytest -q tests/unit/test_support_resolution_honesty.py tests/integration/test_support_cockpit.py tests/e2e/test_smoke.py` |
| `tasks`<br>`backend/routes/tasks.py` | Görev geçmişi uç noktaları — ``GET /api/tasks`` ve ``DELETE /api/tasks/{id}``. · **3 uç** | `api`, `SupportPanel.svelte`, `UnifiedPinealCockpit.svelte`, `ReportsMemoryTab.svelte`, +1 | `change_tracker`, `hindsight_memory`, `media_forensics`, `memory_crystal`, +5 | S1:10 S2:✅ S3:— | `pytest -q tests/unit/test_stage2_routes.py tests/unit/test_task_ownership.py tests/unit/test_room_ownership_idor.py` |
| `routes.telemetry`<br>`backend/routes/telemetry.py` | Telemetri ucu — ``GET /api/telemetry``. · **1 uç** | `api`, `SystemToolsTab.svelte`, `telemetry.ts` | `capabilities`, `registry`, `state`, `yetenek:sensor.x.twscrape` | S1:18 S2:✅ S3:✅ | `pytest -q tests/unit/test_wiring_api.py tests/unit/test_public_showcase.py tests/unit/test_task_lifecycle.py` |
| `vault_and_agents`<br>`backend/routes/vault_and_agents.py` | Extracted route module: vault_and_agents (GENESIS G4 monolith split). · **9 uç** | `api`, `forensics_and_memory`, `mission_runner`, `App.svelte`, +1 | `state`, `api`, `commander` | S1:19 S2:✅ S3:✅ | `pytest -q tests/unit/test_no_secret_leak.py tests/unit/test_public_showcase.py tests/unit/test_wiring_api.py` |
| `websocket`<br>`backend/routes/websocket.py` | `/ws/{client_id}` — canlı telemetri soketi OTURUM MANTIĞI. | `api` | `security`, `principal` | S1:— S2:✅ S3:✅ | `pytest -q tests/unit/test_wiring_api.py tests/unit/test_live_gate_repairs.py tests/e2e/test_smoke.py` |

### HTTP güvenliği (5)

_Kimlik, hız sınırı, ara katman._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `body_size_limit`<br>`backend/middleware/body_size_limit.py` | İstek gövdesi tavanı (body size limit) middleware'i. | `api` | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_api_monolith_ratchet.py tests/unit/test_body_size_limit.py tests/unit/test_wiring_api.py` |
| `principal`<br>`backend/security/principal.py` | Operatör kimliği (principal) ve oda sahipliği mührü. | `canonical_memory`, `operator_scope`, `api`, `brain_hub`, +1 | — | S1:6 S2:✅ S3:✅ | `pytest -q tests/unit/test_brain_hub_gates.py tests/unit/test_room_ownership_idor.py tests/unit/test_uyandir.py` |
| `scanner_consent`<br>`backend/security/scanner_consent.py` | Fail-closed consent recording before personal-data scanner egress. | `experimental_routes` | `consent_ledger` | S1:1 S2:✅ S3:— | `pytest -q tests/unit/test_scanner_consent_phase_one.py tests/unit/test_holehe_scanner.py tests/unit/test_maigret_scanner.py` |
| `task_access`<br>`backend/security/task_access.py` | Görev sahipliği UYGULAMA yardımcıları. | `api`, `deterministic`, `forensics_and_memory`, `reports`, +2 | `task_ownership` | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_stage2_routes.py tests/unit/test_task_ownership.py tests/e2e/test_capability_reachability_e2e.py` |
| `task_ownership`<br>`backend/security/task_ownership.py` | GÖREV SAHİPLİĞİ — kanıt deposu oda başına ayrışmıyordu; bu modül kapatır. | `canonical_memory`, `task_executor`, `api`, `brain_hub`, +4 | `safety`, `safety.minor_gate` | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_task_ownership.py tests/unit/test_security_genesis_p0.py tests/unit/test_wiring_api.py` |

### API servisleri (13)

_Uçların kullandığı kazıma/araştırma/durum yardımcıları._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `agent_rack`<br>`backend/agent_rack.py` | Agent Rack canlılık yüzeyi — ``/api/agents/status`` için işaretçi (beacon) filosu. | `api` | `agent_worker` | S1:— S2:✅ S3:— | `pytest -q tests/unit/test_beacon_liveness.py tests/unit/test_status_source_honesty.py tests/unit/test_alleged_zombies_are_alive.py` |
| `checkpoint_store`<br>`backend/checkpoint_store.py` | Görev checkpoint deposu — destek + devam akışının KALICI tek kaynağı. | `support` | `security` | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_support_resolution_honesty.py tests/lifecycle/test_investigation.py tests/unit/test_wiring_api.py` |
| `email_dossier_service`<br>`backend/email_dossier_service.py` | E-posta (dossier) hattı — IMAP dinle, görevi çalıştır, PDF'li yanıt gönder. | `api` | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/integration/test_email_dossier.py tests/unit/test_wiring_api.py tests/unit/test_graph_faz_b.py` |
| `alternative_authorization`<br>`backend/services/alternative_authorization.py` | One-shot, task-originated authorization for cross-platform research. | `api`, `preflight` | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_alternative_authorization_scope.py tests/unit/test_wiring_api.py tests/e2e/test_smoke.py` |
| `aspasia_state`<br>`backend/services/aspasia_state.py` | Aspasia denetim görünümü (`GET /api/aspasia/state`) — gövde modülü. | `api` | `interface` | S1:1 S2:✅ S3:— | `pytest -q tests/unit/test_aspasia_state_consistency.py` |
| `browser_capability`<br>`backend/services/browser_capability.py` | Tarayıcı ikilisi (Chromium) ölçümü — tek kaynak. | `browser_session`, `api`, `scrape_dispatch` | — | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_dependency_health.py tests/unit/test_browser_infrastructure_gate.py tests/unit/test_wiring_api.py` |
| `osint_dossier`<br>`backend/services/osint_dossier.py` | Açık kaynak (OSINT) dosyası — ``api.run_mission`` içinden çıkarıldı. | `api` | `instagram_ghost`, `identity_context`, `profile_router`, `task_executor`, +1 | S1:1 S2:✅ S3:— | `pytest -q tests/unit/test_identity_context.py tests/unit/test_wiring_api.py tests/unit/test_search_engine_contract.py` |
| `run_entries`<br>`backend/services/run_entries.py` | Koşu kaydı (AgentRun) serileştirici — tek SoT. | `api` | `security` | S1:— S2:✅ S3:✅ | `pytest -q tests/unit/test_wiring_api.py tests/unit/test_run_display_contract.py tests/e2e/test_smoke.py` |
| `scrape_dispatch`<br>`backend/services/scrape_dispatch.py` | Kazıma deneme döngüsü — altyapı farkındalığıyla. | `api` | `instagram_ghost`, `browser_session`, `task_executor`, `browser_capability` | S1:2 S2:✅ S3:— | `pytest -q tests/unit/test_browser_infrastructure_gate.py tests/integration/test_live_fixes_2026_09.py` |
| `task_rejection`<br>`backend/services/task_rejection.py` | Terminal görev retlerinin KALICI kaydı. | `api` | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_terminal_reject_visibility.py tests/e2e/test_cross_stack_runtime.py tests/audit/test_boss2_ghost_task_lock.py` |
| `web_dossier`<br>`backend/services/web_dossier.py` | Web dosyası (open-source dossier) — hedef profili ve kanal durumu. | `api`, `osint_dossier`, `x_dispatch` | `yetenek:sensor.x.twscrape` | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_honest_pipeline_integration.py tests/unit/test_wiring_api.py tests/unit/test_identity_context.py` |
| `web_research`<br>`backend/services/web_research.py` | Yetki verilmiş alternatif: kanıt kaynaklı public-web araması. | `api` | `capabilities`, `adapters_web`, `registry`, `state`, +3 | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_api_monolith_ratchet.py tests/unit/test_alternative_web_research.py tests/unit/test_crawl_enricher.py` |
| `x_dispatch`<br>`backend/services/x_dispatch.py` | X (Twitter) sensör akışı — ``api.run_mission`` içinden çıkarıldı. | `api` | `instagram_ghost`, `task_executor`, `web_dossier` | S1:— S2:✅ S3:✅ | `pytest -q tests/unit/test_wiring_api.py tests/unit/test_glue_forensics_wiring.py tests/e2e/test_capability_reachability_e2e.py` |

### Orkestrasyon (6)

_Görev durum makinesi, rota, karar; ajanları sırayla tetikler._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `agent_status_tracker`<br>`agent_core/services/agent_status_tracker.py` | PINEAL-HERETIC v5.0 - Agent Status Tracker | `task_executor`, `api` | `redis_bus` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_agent_worker.py tests/unit/test_beacon_liveness.py tests/unit/test_p0_repairs.py` |
| `cognitive_router`<br>`agent_core/services/cognitive_router.py` | Bilişsel yönlendirici — hangi ajanların koşacağına karar veren beyin. | `interface`, `task_executor` | `state` | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_router_readiness.py tests/unit/test_osint_execution_ownership.py tests/unit/test_wiring_api.py` |
| `decision_engine`<br>`agent_core/services/decision_engine.py` | Karar motoru — kanıt taşımayan ajanı "başarılı" saymayan tam durum makinesi. | `task_executor` | `config_loader`, `uncertainty_engine` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_decision_engine.py tests/unit/test_decision_engine_degraded.py tests/e2e/test_smoke.py` |
| `task_lifecycle`<br>`agent_core/services/task_lifecycle.py` | Deterministic task event sequencing and terminal-state protection. | `api` | — | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_task_lifecycle.py tests/audit/test_auditor_round2_findings.py tests/unit/test_wiring_api.py` |
| `task_routing_resolver`<br>`agent_core/services/task_routing_resolver.py` | task_routing_resolver.py — Step 1 task routing resolver (PURE). | `llm_gateway` | — | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_task_routing_step1.py tests/unit/test_frontend_agent_model_contract.py tests/unit/test_p0_repairs.py` |
| `task_executor`<br>`agent_core/task_executor.py` | PINEAL yürütücüsü — 360° boru hattının orkestra şefi (sistemin kalbi). | `api`, `support`, `osint_dossier`, `scrape_dispatch`, +1 | `authenticity_auditor`, `autonomous_verifier`, `cognitive_profiler`, `depth_analyst`, +73 | S1:40 S2:✅ S3:✅ | `pytest -q tests/integration/test_task_executor_flow.py tests/unit/test_p0_repairs.py tests/unit/test_wiring_api.py` |

### Ajanlar (16)

_Yürütücüye kayıtlı görev ajanları (LLM'li ya da deterministik)._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `authenticity_auditor`<br>`agent_core/agents/authenticity_auditor.py` | Gerçeklik (özgünlük) denetçisi — beyan ile görsel kanıt arasındaki tutarlılık. | `task_executor`, `ajan:authenticity_auditor` | `confidence`, `llm_gateway`, `upstream_findings` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_authenticity_auditor.py tests/unit/test_final_spec_compliance.py tests/unit/test_p0_repairs.py` |
| `autonomous_verifier`<br>`agent_core/agents/autonomous_verifier.py` | Otonom teyit ajanı — iddia → kanıt → çapraz jüri → hüküm zinciri. | `task_executor`, `ajan:autonomous_verifier` | `claim_decision_gate`, `jury_consensus`, `llm_gateway`, `pillar_evidence_adapter`, +2 | S1:21 S2:✅ S3:✅ | `pytest -q tests/unit/test_p0_repairs.py tests/unit/test_model_chains.py tests/unit/test_wiring_api.py` |
| `cognitive_profiler`<br>`agent_core/agents/cognitive_profiler.py` | Bilişsel lens — hedefin düşünce kalıbı, tonu ve iletişim üslubu. | `task_executor`, `ajan:cognitive_profiler` | `target_psyche_profiler` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_cognitive_profiler.py tests/unit/test_p1_1_unavailable_contract.py tests/unit/test_wiring_timing.py` |
| `depth_analyst`<br>`agent_core/agents/depth_analyst.py` | P1 + P7 + P8 derinlik ve gerçeklik analisti. | `task_executor`, `ajan:depth_analyst` | `quote_guard`, `upstream_findings` | S1:12 S2:✅ S3:✅ | `pytest -q tests/unit/test_depth_analyst_verification_context.py tests/unit/test_model_chains.py tests/unit/test_p0_repairs.py` |
| `friction_detector`<br>`agent_core/agents/friction_detector.py` | Sürtünme lensi — hedefin sınırları, hassasiyetleri ve tükenme noktaları. | `task_executor`, `ajan:friction_detector` | `target_psyche_profiler` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_friction_detector.py tests/unit/test_p1_1_unavailable_contract.py tests/unit/test_wiring_timing.py` |
| `human_behavior`<br>`agent_core/agents/human_behavior.py` | Deterministic evidence collection for the human-behaviour analysis agent. | `task_executor`, `ajan:human_behavior` | `egress`, `confidence`, `upstream_findings`, `security` | S1:11 S2:✅ S3:✅ | `pytest -q tests/unit/test_human_behavior.py tests/unit/test_human_behavior_evidence_contract.py tests/integration/test_holistic_e2e.py` |
| `interpreter_agent`<br>`agent_core/agents/interpreter_agent.py` | Taktik kod yorumlayıcısı (Open Interpreter köprüsü) — VARSAYILAN OLARAK KAPALI. | `task_executor`, `ajan:interpreter` | — | S1:3 S2:✅ S3:— | `pytest -q tests/test_interpreter_agent.py tests/unit/test_depth_failure_wiring.py tests/unit/test_p1_6_interpreter_registry.py` |
| `lilith_growth`<br>`agent_core/agents/lilith_growth.py` | LILITH — 360° insan analizini viral içeriğe çeviren büyüme ajanı. | `task_executor`, `ajan:lilith_growth`, `lilith` | `egress`, `confidence`, `llm_gateway` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_lilith_growth.py tests/unit/test_p3_lilith_cli.py tests/unit/test_p0_repairs.py` |
| `mirror_truth`<br>`agent_core/agents/mirror_truth.py` | Ayna (Mirror of Truth) — kullanıcının çekirdek frekansı ile yüzey personası. | `shadow_executor`, `task_executor`, `ajan:mirror_truth` | `confidence`, `llm_gateway`, `upstream_findings` | S1:8 S2:✅ S3:✅ | `pytest -q tests/unit/test_config_contract.py tests/unit/test_confidence_honesty.py tests/unit/test_p0_repairs.py` |
| `osint_investigator`<br>`agent_core/agents/osint_investigator.py` | SOTA OSINT katmanı — kullanıcı adı, e-posta ve açık kaynak izleri. | `task_executor`, `ajan:osint_investigator` | `capabilities`, `base`, `egress`, `registry`, +12 | S1:9 S2:✅ S3:✅ | `pytest -q tests/unit/test_osint_investigator.py tests/unit/test_holehe_scanner.py tests/unit/test_p0_repairs.py` |
| `passion_mapper`<br>`agent_core/agents/passion_mapper.py` | Tutku lensi — hedefin neşe, yaratıcılık ve entelektüel ilgi alanları. | `task_executor`, `ajan:passion_mapper` | `target_psyche_profiler` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_passion_mapper.py tests/integration/test_live_fixes_2026_09.py tests/unit/test_wiring_timing.py` |
| `pattern_interrupt`<br>`agent_core/agents/pattern_interrupt.py` | Kalıp kırma ve mesaj üretimi — kanıta bağlı, uydurmasız. | `shadow_executor`, `task_executor`, `ajan:pattern_interrupt` | `confidence`, `timing_forensics`, `upstream_findings` | S1:10 S2:✅ S3:✅ | `pytest -q tests/unit/test_pattern_interrupt_grounding.py tests/unit/test_final_sweep_honesty.py tests/unit/test_wiring_timing.py` |
| `resonance_calculator`<br>`agent_core/agents/resonance_calculator.py` | Rezonans Hesaplayıcı — Epistemik Onarım (2026-09-18) | `task_executor`, `ajan:resonance_calc` | — | S1:9 S2:✅ S3:✅ | `pytest -q tests/unit/test_resonance.py tests/unit/test_p0_repairs.py tests/integration/test_holistic_e2e.py` |
| `resonance_synthesizer`<br>`agent_core/agents/resonance_synthesizer.py` | Rezonans sentezleyici — kullanıcı ile hedef arasındaki sahici köprü. | `task_executor`, `ajan:resonance_synthesizer` | `confidence`, `llm_gateway`, `upstream_findings` | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_resonance_synthesizer.py tests/unit/test_model_chains.py tests/unit/test_p0_repairs.py` |
| `target_psyche_profiler`<br>`agent_core/agents/target_psyche_profiler.py` | Hedef ruh hâli profiler'ı — üç lensin ortak omurgası (tek gerçek kaynak). | `cognitive_profiler`, `friction_detector`, `passion_mapper` | `confidence`, `llm_gateway`, `post_units`, `upstream_findings` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_post_units.py tests/unit/test_confidence_honesty.py tests/unit/test_p0_repairs.py` |
| `shadow_executor`<br>`agent_core/shadow/shadow_executor.py` | Gölge yürütücü — NLP katmanlarını temel mesajın ÜZERİNE bindirir. | `task_executor`, `ajan:shadow_executor`, `api`, `lilith` | `mirror_truth`, `pattern_interrupt`, `dark_nlp`, `dark_triad`, +2 | S1:10 S2:✅ S3:✅ | `pytest -q tests/unit/test_config_contract.py tests/unit/test_gorev2_artiklar.py tests/unit/test_p0_repairs.py` |

### Deterministik motorlar (9)

_LLM'siz ölçüm: 7 sütun, anahtar, belirsizlik._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `frequency_engine`<br>`agent_core/engines/frequency_engine.py` | FREQUENCY temporal waveform engine. | `pillar_orchestrator`, `seismos_engine`, `strata_engine`, `observation_adapter`, +4 | `spectrum`, `post_units` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_spectrum_faz_b.py tests/unit/test_deterministic_math_genesis.py tests/unit/test_p0_repairs.py` |
| `gravity_engine`<br>`agent_core/engines/gravity_engine.py` | GRAVITY narrative attractor engine (engagement + text-density modes). | `pillar_orchestrator` | `void_engine` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_forensic_closers_vault_rack_gravity_carrier.py tests/test_pillar_engines.py tests/unit/test_p0_repairs.py` |
| `key_engine`<br>`agent_core/engines/key_engine.py` | KEY transparent rule-based synthesis. | `pillar_orchestrator` | — | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_final_sweep_honesty.py tests/unit/test_deterministic_math_genesis.py tests/unit/test_p0_repairs.py` |
| `pillar_orchestrator`<br>`agent_core/engines/pillar_orchestrator.py` | Two-phase asynchronous 7-Pillar orchestrator. | `deterministic_core`, `task_executor` | `frequency_engine`, `gravity_engine`, `key_engine`, `pulse_engine`, +3 | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_engine_determinism.py tests/unit/test_pillar_failure_policy.py tests/unit/test_p0_repairs.py` |
| `pulse_engine`<br>`agent_core/engines/pulse_engine.py` | PULSE digital body-language metrics. | `pillar_orchestrator` | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/test_pillar_engines.py tests/unit/test_p0_repairs.py tests/unit/test_wiring_api.py` |
| `seismos_engine`<br>`agent_core/engines/seismos_engine.py` | SEISMOS behavioral fracture detector. | `pillar_orchestrator` | `frequency_engine` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_epistemic_architecture_p0_p1_p2.py tests/test_pillar_engines.py tests/unit/test_p0_repairs.py` |
| `spectrum`<br>`agent_core/engines/spectrum.py` | FAZ B · B6 + GENESIS G1.3 — GERÇEK SPEKTRAL ANALİZ (FFT + Lomb-Scargle + Fisher g FAP). | `frequency_engine` | — | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_spectrum_faz_b.py tests/unit/test_deterministic_math_genesis.py tests/unit/test_wiring_timing.py` |
| `strata_engine`<br>`agent_core/engines/strata_engine.py` | STRATA longitudinal layers and fossil records — 3-tertile, zero-floor & coverage gated. | `pillar_orchestrator` | `frequency_engine`, `void_engine`, `post_units` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_p2_strata_void_honesty.py tests/unit/test_goose_faz1_5_deep_hardening.py tests/unit/test_p0_repairs.py` |
| `void_engine`<br>`agent_core/engines/void_engine.py` | VOID negative-space engine — Turkish agglutinative morphology & negation aware. | `gravity_engine`, `pillar_orchestrator`, `strata_engine` | `post_units` | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_p2_strata_void_honesty.py tests/unit/test_deterministic_math_genesis.py tests/unit/test_p0_repairs.py` |

### Yetenek omurgası (5)

_Tek sözleşme + tek defter + tek koşucu (Capability Spine)._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `capabilities`<br>`agent_core/capabilities/__init__.py` | Capability Spine — Pineal'in tek yetenek sözleşmesi (Faz 0). | `osint_investigator`, `deep_profile_resolver`, `platform_registry`, `profile_deep_scan`, +9 | `base`, `policy`, `registry`, `runner` | S1:44 | `pytest -q tests/unit/test_mcp_tools.py tests/unit/test_mcp_server.py` |
| `base`<br>`agent_core/capabilities/base.py` | Capability Spine — tek sözleşme katmanı (Faz 0). | `osint_investigator`, `capabilities`, `adapters_company`, `adapters_identity`, +27 | — | S1:24 S2:✅ S3:✅ | `pytest -q tests/unit/test_mcp_tools.py tests/unit/test_mcp_results.py tests/unit/test_uyandir.py` |
| `registry`<br>`agent_core/capabilities/registry.py` | CapabilityRegistry — yetenek envanterinin TEK kaynağı. | `osint_investigator`, `capabilities`, `runner`, `server`, +17 | `adapters_company`, `adapters_identity`, `adapters_jury`, `adapters_language`, +9 | S1:19 S2:✅ S3:✅ | `pytest -q tests/unit/test_mcp_tools.py tests/unit/test_mcp_server.py tests/unit/test_uyandir.py` |
| `runner`<br>`agent_core/capabilities/runner.py` | CapabilityRunner — yetenekleri çalıştıran TEK geçit. | `osint_investigator`, `capabilities`, `adapters_web`, `server`, +11 | `adapters_osint`, `base`, `policy`, `registry`, +30 | S1:12 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_minor_gate_faz0.py tests/unit/test_mcp_server.py` |
| `timeline_bridge`<br>`agent_core/capabilities/timeline_bridge.py` | FAZ A (2) · KANIT MÜHRÜ KÖPRÜSÜ — capability çıktısı → EvidenceTimeline. | `osint_investigator` | `base`, `evidence_timeline` | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_wiring_api.py tests/integration/test_holistic_e2e.py` |

### Yetenek adaptörleri (11)

_Dış/yerel araçların tek sözleşmeye bağlanmış hâli._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `adapters_company`<br>`agent_core/capabilities/adapters_company.py` | FAZ D · D6 — KURUM HEDEFİ adaptörleri: theHarvester · açık SEO · kişi künyesi. | `registry`, `yetenek:sensor.company.harvester`, `yetenek:sensor.company.people`, `yetenek:sensor.company.seo` | `adapters_osint`, `base`, `company_recon` | S1:— S2:✅ S3:✅ | `pytest -q tests/unit/test_uyandir.py tests/unit/test_mcp_server.py tests/e2e/test_smoke.py` |
| `adapters_identity`<br>`agent_core/capabilities/adapters_identity.py` | Kimlik sensörü — native çapraz platform kullanıcı-adı yoklaması. | `registry`, `yetenek:sensor.identity.handle_probe`, `yetenek:sensor.identity.phone_probe` | `adapters_osint`, `base`, `handle_probe`, `phone_probe` | S1:— S2:✅ S3:✅ | `pytest -q tests/unit/test_uyandir.py tests/unit/test_mcp_server.py tests/e2e/test_smoke.py` |
| `adapters_jury`<br>`agent_core/capabilities/adapters_jury.py` | FAZ D · D2 — YEREL JÜRİ yeteneği: karar makineden çıkmaz, maliyeti sıfırdır. | `registry`, `yetenek:verifier.jury.local` | `base`, `local_jury` | S1:— S2:✅ S3:✅ | `pytest -q tests/unit/test_uyandir.py tests/unit/test_mcp_server.py tests/e2e/test_smoke.py` |
| `adapters_language`<br>`agent_core/capabilities/adapters_language.py` | FAZ D · D4 — DİL yetenekleri omurgada: tespit + yerel çeviri. | `registry`, `yetenek:extractor.text.language`, `yetenek:extractor.text.translate_local` | `adapters_osint`, `base`, `services.language`, `translation` | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_language_capabilities.py tests/unit/test_uyandir.py tests/unit/test_mcp_server.py` |
| `adapters_media`<br>`agent_core/capabilities/adapters_media.py` | FAZ D · D3 — MEDYA ADLİ HATTI adaptörleri: indir · kare · yazı · eşleştir. | `registry`, `yetenek:analyzer.media.frames`, `yetenek:analyzer.media.similarity`, `yetenek:extractor.media.transcript`, +1 | `adapters_osint`, `base`, `media_forensics` | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_media_forensics.py tests/unit/test_uyandir.py tests/unit/test_mcp_server.py` |
| `adapters_osint`<br>`agent_core/capabilities/adapters_osint.py` | Faz 0 adaptörleri — mevcut OSINT tarayıcılarını tek sözleşmeye bağlar. | `adapters_company`, `adapters_identity`, `adapters_language`, `adapters_media`, +9 | `base`, `state`, `holehe_scanner`, `maigret_scanner`, +2 | S1:8 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_holehe_scanner.py tests/unit/test_uyandir.py` |
| `adapters_report`<br>`agent_core/capabilities/adapters_report.py` | FAZ C · C4 — SESLİ RAPOR: görev sonucu **konuşulan** bir rapora çevrilir. | `registry`, `yetenek:voice.report.script` | `base` | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_speech_report_faz_c.py tests/unit/test_uyandir.py tests/unit/test_mcp_server.py` |
| `adapters_report_factory`<br>`agent_core/capabilities/adapters_report_factory.py` | FAZ D · D5 — RAPOR FABRİKASI adaptörleri: PDF · diyagram · video. | `registry`, `yetenek:renderer.report.diagram`, `yetenek:renderer.report.pdf`, `yetenek:renderer.report.video` | `adapters_osint`, `base`, `report_factory` | S1:— S2:✅ S3:✅ | `pytest -q tests/unit/test_uyandir.py tests/unit/test_mcp_server.py tests/e2e/test_smoke.py` |
| `adapters_sensors`<br>`agent_core/capabilities/adapters_sensors.py` | FAZ A · RETİNA (2) — SENSÖRLER: X, Instagram ikinci kaynak, ücretsiz okuma. | `registry`, `yetenek:sensor.ig.instagrapi`, `yetenek:sensor.search.searxng`, `yetenek:sensor.web.agent_reach`, +1 | `adapters_osint`, `base`, `egress`, `instagram_ghost`, +1 | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_deep_url_cables.py tests/unit/test_uyandir.py` |
| `adapters_voice`<br>`agent_core/capabilities/adapters_voice.py` | FAZ C · C2 — YEREL SES (TTS) yeteneği: Aspasia konuşur, ses MAKİNEDE KALIR. | `registry`, `services.speech`, `speech_audio`, `speech_state`, +2 | `base`, `egress`, `state`, `operator_scope` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_speech_faz_c.py tests/unit/test_stt_multipart_engine.py tests/unit/test_uyandir.py` |
| `adapters_web`<br>`agent_core/capabilities/adapters_web.py` | FAZ A · RETİNA (1) — TEMİZ METİN OMURGASI. | `registry`, `web_research`, `yetenek:extractor.web.crawl4ai`, `yetenek:extractor.web.scrapling`, +1 | `adapters_osint`, `base`, `egress`, `runner`, +5 | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_crawl_enricher.py tests/unit/test_uyandir.py` |

### Kapılar (güvenlik/politika) (14)

_Kasa, rıza, bütçe, hız, çocuk kilidi, ENABLE_* bayrakları._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `egress`<br>`agent_core/capabilities/egress.py` | Capability Spine · TEK HTTP ÇIKIŞ KAPISI (egress) — E-GÖZ1-3. | `human_behavior`, `lilith_growth`, `osint_investigator`, `adapters_sensors`, +18 | `vault_gate` | S1:6 S2:✅ S3:✅ | `pytest -q tests/unit/test_egress_single_spine.py tests/unit/test_osint_investigator.py tests/unit/test_local_jury.py` |
| `policy`<br>`agent_core/capabilities/policy.py` | PolicyKernel — her yeteneğin geçmek zorunda olduğu güvenlik/politika kapısı. | `capabilities`, `registry`, `runner`, `state`, +13 | — | S1:13 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_wiring_guard.py tests/unit/test_mcp_server.py` |
| `state`<br>`agent_core/capabilities/state.py` | Politika durumunun TEK üretim yeri (Faz A · üretim bağlantısı). | `osint_investigator`, `adapters_osint`, `adapters_voice`, `state_bridge`, +35 | `policy`, `operator_scope` | S1:8 S2:✅ S3:✅ | `pytest -q tests/unit/test_retina_faz_a.py tests/unit/test_wiring_guard.py tests/unit/test_uyandir.py` |
| `legal`<br>`agent_core/legal/__init__.py` | Yasal uyarı ve kullanım koşulları — TEK KAYNAK. | `public_demo` | — | S1:— S2:✅ S3:— | `pytest -q tests/unit/test_public_showcase.py` |
| `safety`<br>`agent_core/safety/__init__.py` | Güvenlik kilitleri. | `osint_investigator`, `runner`, `deep_profile_resolver`, `routes.minor_gate`, +1 | `safety.minor_gate` | S1:5 | `pytest -q tests/unit/test_minor_gate_api.py tests/unit/test_minor_gate_faz0.py` |
| `safety.minor_gate`<br>`agent_core/safety/minor_gate.py` | ÇOCUK KIRMIZI ÇİZGİSİ — 18 yaş altı için küresel kilit (Faz 0). | `osint_investigator`, `runner`, `state_bridge`, `safety`, +4 | — | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_minor_gate_api.py tests/unit/test_minor_gate_faz0.py tests/e2e/test_smoke.py` |
| `vault_gate`<br>`agent_core/scraper/vault_gate.py` | Yaprak kasa kapısı (leaf vault gate) — E-GÖZ2-3. | `osint_investigator`, `adapters_web`, `egress`, `run_scraper`, +5 | `vault_path` | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_egress_single_spine.py tests/unit/test_phone_probe_security.py tests/unit/test_wiring_api.py` |
| `claim_decision_gate`<br>`agent_core/services/claim_decision_gate.py` | Deterministic claim-linked decision gate for outbound message text. | `autonomous_verifier`, `task_executor` | — | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_claim_decision_gate.py tests/unit/test_epistemic_architecture_p0_p1_p2.py tests/unit/test_wiring_timing.py` |
| `consent_ledger`<br>`agent_core/services/consent_ledger.py` | Denetlenebilir açık rıza ve işleme amacı defteri (`memory/ledger/consent-records.jsonl`). | `experimental_routes`, `mission_runner`, `scanner_consent` | — | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_consent_ledger_fail_closed.py tests/unit/test_security_genesis_p0.py tests/unit/test_wiring_api.py` |
| `net_hygiene`<br>`agent_core/services/net_hygiene.py` | Ağ hijyeni — hedef GERÇEKTEN dış ağda mı? (SSRF kapısı, fail-closed). | `company_recon`, `media_forensics` | — | S1:— S2:✅ S3:✅ | `pytest -q tests/unit/test_company_recon.py tests/unit/test_media_forensics.py tests/e2e/test_capability_reachability_e2e.py` |
| `quota_governor`<br>`agent_core/services/quota_governor.py` | Provider quota governor: runtime rate/token accounting and health state. | `llm_gateway`, `routed_chat` | `final_routing_policy`, `provider_manager` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_quota_governor.py tests/unit/test_final_spec_compliance.py tests/unit/test_wiring_api.py` |
| `quote_guard`<br>`agent_core/services/quote_guard.py` | Alıntı bekçisi — "doğrulandı" statüsünü YALNIZ kod yazar. | `autonomous_verifier`, `depth_analyst`, `task_executor` | `threshold_calibration`, `post_normalize` | S1:6 S2:✅ S3:✅ | `pytest -q tests/unit/test_crawl_enricher.py tests/unit/test_depth_and_forensics.py tests/unit/test_p0_repairs.py` |
| `safe_web_fetch`<br>`agent_core/services/safe_web_fetch.py` | Bounded public-web fetches through the DNS-pinning egress primitive. | `adapters_web`, `crawl_enricher` | `egress`, `security` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_safe_web_fetch.py tests/unit/test_retina_faz_a.py tests/e2e/test_capability_reachability_e2e.py` |
| `vault_state`<br>`backend/services/vault_state.py` | Pure vault key classification helpers shared by API gates. | `api` | — | S1:— S2:✅ S3:✅ | `pytest -q tests/unit/test_wiring_api.py tests/unit/test_stage2_routes.py tests/e2e/test_smoke.py` |

### Hafıza katmanları (8)

_Görev hafızası, kristal, değişim izleme, anlamsal hafıza, önbellek._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `canonical_memory`<br>`agent_core/services/canonical_memory.py` | Kanonik kanıt deposu — bozulmada FAIL-CLOSED davranan tek kaynak. | `hindsight_memory`, `task_executor` | `security`, `principal`, `task_ownership` | S1:19 S2:✅ S3:✅ | `pytest -q tests/unit/test_canonical_memory_recovery.py tests/unit/test_canonical_memory_conflicts.py tests/e2e/test_smoke.py` |
| `change_tracker`<br>`agent_core/services/change_tracker.py` | FAZ B · B7 — DEĞİŞİM İZLEME. | `deterministic_core`, `task_executor`, `forensics_and_memory`, `mission_runner`, +1 | `operator_scope` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_change_tracker_faz_b.py tests/unit/test_deterministic_math_genesis.py tests/unit/test_p0_repairs.py` |
| `graph_builder`<br>`agent_core/services/graph_builder.py` | FAZ B · B4 — GERÇEK İLİŞKİ GRAFI (kanıttan). | `deterministic_core`, `brain_hub`, `forensics_and_memory` | — | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_graph_faz_b.py tests/unit/test_deterministic_math_genesis.py tests/unit/test_task_ownership.py` |
| `hindsight_memory`<br>`agent_core/services/hindsight_memory.py` | HindsightMemory — CanonicalMemory'nin anlamsal arama genişletmesi. | `task_executor`, `tasks` | `canonical_memory`, `operator_scope` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_hindsight_memory.py tests/unit/test_dependency_health.py tests/unit/test_p0_repairs.py` |
| `memory_crystal`<br>`agent_core/services/memory_crystal.py` | FAZ B · B2/B3 — HAFIZA KRİSTALİ: hedefin geçmişi TEK YERDE, geri çağrılabilir. | `task_executor`, `brain_hub`, `forensics_and_memory`, `mission_runner`, +1 | `operator_scope` | S1:6 S2:✅ S3:✅ | `pytest -q tests/unit/test_memory_crystal_faz_b.py tests/integration/test_memory_crystal_api_faz_b.py tests/integration/test_holistic_e2e.py` |
| `memory_injector`<br>`agent_core/services/memory_injector.py` | Bellek enjektörü — operatör kurallarını (dealbreakers) prompt'a taşır. | `task_executor` | `operator_scope` | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_memory_injector.py tests/unit/test_m2_deletion_and_operator_isolation.py tests/unit/test_p0_repairs.py` |
| `redis_bus`<br>`agent_core/services/redis_bus.py` | PINEAL-HERETIC v5.0 - Redis Pub/Sub Event Bus | `agent_status_tracker`, `agent_worker` | — | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_task_lifecycle.py tests/unit/test_beacon_liveness.py tests/unit/test_p0_repairs.py` |
| `response_cache`<br>`agent_core/services/response_cache.py` | Birebir (exact) yanıt önbelleği — LLM maliyetini ve gecikmeyi düşürür. | `llm_gateway`, `tasks` | `operator_scope` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_response_cache.py tests/unit/test_m2_deletion_and_operator_isolation.py tests/unit/test_spend_cap.py` |

### LLM katmanı (8)

_Ağ geçidi, model rotası, maliyet tavanları._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `final_routing_policy`<br>`agent_core/services/final_routing_policy.py` | FINAL-KARAR-MATRIX - production routing policy | `interface`, `llm_gateway`, `quota_governor`, `routed_chat` | — | S1:8 S2:✅ S3:✅ | `pytest -q tests/unit/test_final_routing_policy.py tests/unit/test_llm_gateway.py tests/unit/test_wiring_api.py` |
| `llm_gateway`<br>`agent_core/services/llm_gateway.py` | LLM ağ geçidi — tüm model trafiğinin TEK kapısı (yetki, maliyet, kanıt, kimlik). | `authenticity_auditor`, `autonomous_verifier`, `lilith_growth`, `mirror_truth`, +12 | `egress`, `final_routing_policy`, `provider_manager`, `quota_governor`, +3 | S1:68 S2:✅ S3:✅ | `pytest -q tests/unit/test_llm_gateway.py tests/unit/test_llm_gateway_rtk_integration.py tests/e2e/test_smoke.py` |
| `provider_manager`<br>`agent_core/services/provider_manager.py` | Provider catalog and tenant-scoped connection management. | `llm_gateway`, `quota_governor`, `routed_chat`, `unified_router` | `security` | S1:8 S2:✅ S3:✅ | `pytest -q tests/unit/test_provider_manager.py tests/unit/test_quota_governor.py tests/unit/test_p0_repairs.py` |
| `routed_chat`<br>`agent_core/services/routed_chat.py` | Runtime bridge between provider planning and gateway-owned LLM execution. | `api` | `final_routing_policy`, `llm_gateway`, `provider_manager`, `quota_governor`, +1 | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_routed_chat.py tests/unit/test_routing_cost_firewall.py tests/unit/test_wiring_api.py` |
| `threshold_calibration`<br>`agent_core/services/threshold_calibration.py` | FAZ B · B5 — EŞİK KALİBRASYONU (ölçülmemiş 0.70 biter). | `quote_guard`, `taste_filter`, `forensics_and_memory` | — | S1:2 S2:✅ S3:— | `pytest -q tests/unit/test_threshold_calibration_faz_b.py tests/integration/test_calibration_api_faz_b.py tests/unit/test_crawl_enricher.py` |
| `token_compressor`<br>`agent_core/services/token_compressor.py` | token_compressor.py | `llm_gateway` | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_token_compressor_fixture_parity.py tests/unit/test_spend_cap.py tests/e2e/test_llm_protocol.py` |
| `token_optimizer`<br>`agent_core/services/token_optimizer.py` | Bounded, fail-open compression for LLM tool output. | `api` | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_token_optimizer.py tests/e2e/test_openai_compatibility.py` |
| `unified_router`<br>`agent_core/services/unified_router.py` | Explainable multi-provider route planning and resilience state. | `routed_chat`, `api` | `provider_manager` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_unified_router.py tests/unit/test_routed_chat.py tests/unit/test_wiring_api.py` |

### Servisler (61)

_Alan servisleri (kanıt, kimlik, medya, rapor…)._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `config_loader`<br>`agent_core/config_loader.py` | Karar konfigürasyonu yükleyicisi — eşikler kod içine GÖMÜLMEZ. | `decision_engine`, `uncertainty_engine`, `task_executor` | — | S1:6 S2:✅ S3:✅ | `pytest -q tests/unit/test_config_contract.py tests/unit/test_decision_engine.py tests/unit/test_p0_repairs.py` |
| `dark_nlp`<br>`agent_core/nlp/dark_nlp.py` | Dil kalıpları motoru — gömülü komut ve varsayım (presupposition) üretimi. | `shadow_executor` | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_dark_nlp_and_shadow.py tests/unit/test_wiring_timing.py tests/e2e/test_capability_reachability_e2e.py` |
| `deterministic_core`<br>`agent_core/pipeline/deterministic_core.py` | GENESIS G2.1 — Pineal Deterministic Intelligence çekirdeği (0 LLM, 0 dış ağ). | `deterministic` | `pillar_orchestrator`, `pipeline`, `change_tracker`, `follower_audit`, +5 | S1:1 S2:✅ S3:— | `pytest -q tests/unit/test_deterministic_intelligence_contract.py` |
| `dark_triad`<br>`agent_core/psychology/dark_triad.py` | Karanlik uclu: Kanıt ve psikodinamik derinlik tabanlı ölçüm gövdesi. | `shadow_executor`, `experimental_routes` | `theme_cluster`, `post_normalize` | S1:8 S2:✅ S3:✅ | `pytest -q tests/unit/test_dark_triad_measurement.py tests/unit/test_gorev2_artiklar.py tests/unit/test_wiring_timing.py` |
| `archive_ingestion`<br>`agent_core/services/archive_ingestion.py` | GENESIS G2.2 — Sosyal medya arşiv içe aktarma (Instagram JSON, X/Twitter tweets.js, CSV/JSONL). | `deterministic` | — | S1:1 S2:✅ S3:— | `pytest -q tests/unit/test_deterministic_intelligence_contract.py` |
| `browser_session`<br>`agent_core/services/browser_session.py` | Canlı kazıyıcı tarayıcısı — kokpit LCD'sinden görülen gerçek Chromium. | `api`, `browser_routes`, `scrape_dispatch` | `browser_capability` | S1:2 S2:✅ S3:— | `pytest -q tests/unit/test_minor_gate_api.py tests/unit/test_vault_egress_lock.py tests/unit/test_vault_manual_lock.py` |
| `claim_aggregator`<br>`agent_core/services/claim_aggregator.py` | Cross-Agent Canonical Claim Aggregator & Conflict Gate (P1/P2). | `upstream_findings`, `task_executor` | `identity_context` | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_claim_aggregator.py tests/unit/test_goose_faz1_5_deep_hardening.py tests/unit/test_p0_repairs.py` |
| `company_recon`<br>`agent_core/services/company_recon.py` | FAZ D · D6 — KURUM HEDEFİ: şirket/kurum/alan adı hedefleme. | `adapters_company`, `brain_hub`, `company` | `egress`, `net_hygiene` | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_company_recon.py tests/unit/test_company_capabilities.py tests/unit/test_uyandir.py` |
| `confidence`<br>`agent_core/services/confidence.py` | Shared validation for confidence-shaped values and epistemic evidence status. | `authenticity_auditor`, `human_behavior`, `lilith_growth`, `mirror_truth`, +10 | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_confidence_honesty.py tests/unit/test_executor_confidence_semantics.py tests/e2e/test_smoke.py` |
| `crawl_enricher`<br>`agent_core/services/crawl_enricher.py` | Crawl4AI markdown extraction over the pinned, bounded web transport. | `adapters_web`, `experimental_routes`, `web_research` | `egress`, `state`, `vault_gate`, `safe_web_fetch`, +2 | S1:7 S2:✅ S3:✅ | `pytest -q tests/unit/test_crawl_enricher.py tests/unit/test_minor_gate_api.py tests/unit/test_uyandir.py` |
| `cross_profiler`<br>`agent_core/services/cross_profiler.py` | P2 · ÇAPRAZ PROFİLLEME — farklı platform hesaplarını deterministik eşleştir. | `task_executor` | `base`, `confidence` | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_p2_cross_profiling.py tests/unit/test_p1_p2_deep_profiling.py tests/unit/test_p0_repairs.py` |
| `deep_profile_resolver`<br>`agent_core/services/deep_profile_resolver.py` | P1 · DERİN PROFİL ÇÖZÜMLEME — bulunan profil URL'leri → yetenek omurgası. | `task_executor` | `capabilities`, `adapters_osint`, `registry`, `runner`, +5 | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_consent_gate_wiring.py tests/unit/test_p1_p2_deep_profiling.py tests/unit/test_wiring_api.py` |
| `deep_url_cables`<br>`agent_core/services/deep_url_cables.py` | Derin tarama kablosu — "bulunan adres" → "gerçekten taranan profil". | `task_executor` | `profile_router` | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_deep_url_cables.py tests/unit/test_p0_repairs.py tests/e2e/test_smoke.py` |
| `dependency_health`<br>`agent_core/services/dependency_health.py` | Startup dependency classification for production health gates. | `api` | — | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_dependency_health.py tests/unit/test_live_gate_repairs.py tests/unit/test_wiring_api.py` |
| `epistemic`<br>`agent_core/services/epistemic.py` | Kanıt taşıyan çıkarımların güven filtresi. LLM'e sorulmaz, SAYILIR. | `hook_studio` | `confidence`, `uncertainty_engine` | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_epistemic_layer.py tests/unit/test_hook_studio.py tests/integration/test_pipeline_e2e_wiring.py` |
| `evidence_timeline`<br>`agent_core/services/evidence_timeline.py` | Type-gated, neutral ordering for canonical pillar evidence. | `timeline_bridge`, `deviation_detector`, `pipeline`, `report_factory`, +1 | — | S1:8 S2:✅ S3:✅ | `pytest -q tests/unit/test_evidence_timeline.py tests/unit/test_claim_sampling_models.py tests/unit/test_p0_repairs.py` |
| `follower_audit`<br>`agent_core/services/follower_audit.py` | Takipçi/kitle denetimi — saf deterministik aritmetik (LLM'siz). | `deterministic_core`, `task_executor` | — | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_wiring_follower.py tests/unit/test_depth_and_forensics.py tests/unit/test_p0_repairs.py` |
| `frame_consensus`<br>`agent_core/services/frame_consensus.py` | Etiket mutabakatı — tek model iddiası ölçüm DEĞİLDİR; iki BAĞIMSIZ model aynı | `task_executor` | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_frame_consensus.py tests/integration/test_task_executor_flow.py` |
| `frame_evidence`<br>`agent_core/services/frame_evidence.py` | Tarihli kare kanıtı — havuzlanmış görsel özetin yerini alan hat. | `task_executor` | `frequency_engine`, `media_provenance` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_frame_evidence.py tests/lifecycle/test_investigation.py tests/integration/test_task_executor_flow.py` |
| `frame_semantics`<br>`agent_core/services/frame_semantics.py` | İkinci kademe: KARE SEMANTİĞİ — çıkarım üretir, ÖLÇÜM üretmez. | `task_executor` | `pipeline` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_frame_semantics.py tests/lifecycle/test_semantic_contract.py tests/integration/test_task_executor_flow.py` |
| `handle_probe`<br>`agent_core/services/handle_probe.py` | Çapraz platform kullanıcı-adı yoklaması (native, dış bağımlılık YOK). | `adapters_identity`, `phone_probe` | `egress`, `maigret_scanner` | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_handle_probe_cross_platform.py tests/e2e/test_capability_reachability_e2e.py` |
| `holehe_scanner`<br>`agent_core/services/holehe_scanner.py` | Holehe entegrasyonu — e-posta kayıt taraması (FAZ 3, deneysel). | `osint_investigator`, `adapters_osint`, `experimental_routes` | `egress`, `state`, `vault_gate`, `osint_normalizer` | S1:11 S2:✅ S3:✅ | `pytest -q tests/unit/test_holehe_scanner.py tests/unit/test_minor_gate_api.py tests/unit/test_consolidation_faz1_5.py` |
| `identity_context`<br>`agent_core/services/identity_context.py` | Always-on Open-Web IdentityContext with Syndication Dedup & Homonym Guard (P1). | `claim_aggregator`, `upstream_findings`, `task_executor`, `mission_runner`, +1 | — | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_identity_context.py tests/unit/test_epistemic_architecture_p0_p1_p2.py tests/unit/test_p0_repairs.py` |
| `jury_consensus`<br>`agent_core/services/jury_consensus.py` | FAZ B · B1 — BAĞIMSIZ JÜRİ KONSENSÜS DENETÇİSİ. | `autonomous_verifier`, `local_jury` | — | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_jury_consensus_faz_b.py tests/unit/test_local_jury.py tests/integration/test_holistic_e2e.py` |
| `services.language`<br>`agent_core/services/language.py` | FAZ D · D4 — DİL TESPİTİ: deterministik, modelsiz, ağsız. | `adapters_language`, `adapters_web`, `media_forensics`, `translation`, +1 | — | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_language_detect.py tests/unit/test_language_capabilities.py tests/e2e/test_capability_reachability_e2e.py` |
| `local_jury`<br>`agent_core/services/local_jury.py` | FAZ D · D2 — YEREL JÜRİ: aynı kanıt, birden çok yerel kafada bağımsız oylanır. | `adapters_jury`, `forensics_and_memory` | `egress`, `confidence`, `jury_consensus` | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_local_jury.py tests/unit/test_local_jury_capability.py tests/e2e/test_smoke.py` |
| `maigret_db_refresh`<br>`agent_core/services/maigret_db_refresh.py` | FAZ A · A8 — maigret site listesini WhatsMyName/sherlock verisiyle tazeleme. | `maigret_scanner` | — | S1:1 S2:✅ S3:— | `pytest -q tests/unit/test_maigret_db_refresh.py tests/unit/test_maigret_db_env.py` |
| `maigret_scanner`<br>`agent_core/services/maigret_scanner.py` | Maigret entegrasyonu — kullanıcı adı varlık taraması (FAZ 2). | `osint_investigator`, `adapters_osint`, `handle_probe`, `experimental_routes` | `state`, `maigret_db_refresh`, `osint_normalizer` | S1:11 S2:✅ S3:✅ | `pytest -q tests/unit/test_maigret_scanner.py tests/unit/test_retina_faz_a.py tests/unit/test_maigret_db_env.py` |
| `media_forensics`<br>`agent_core/services/media_forensics.py` | FAZ D · D3 — MEDYA ADLİ HATTI: indir · kare kare ölç · yazıya dök · eşleştir. | `adapters_media`, `forensics_and_memory`, `tasks` | `egress`, `services.language`, `net_hygiene`, `operator_scope` | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_media_forensics.py tests/unit/test_security_genesis_p0.py tests/unit/test_uyandir.py` |
| `message_decision_context`<br>`agent_core/services/message_decision_context.py` | Deterministic, type-gated handoff from the neutral timeline to messaging. | `task_executor` | — | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_message_decision_context.py tests/unit/test_tier2_evidence_adapter.py tests/integration/test_task_executor_flow.py` |
| `neuro_signals`<br>`agent_core/services/neuro_signals.py` | Lilith NeuroMetrics girdilerini deterministik MOTOR ÖLÇÜMLERİNDEN türeten tek kaynak. | `task_executor`, `lilith` | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_neuro_signals.py tests/unit/test_p0_repairs.py tests/e2e/test_cross_stack_runtime.py` |
| `osint_normalizer`<br>`agent_core/services/osint_normalizer.py` | OSINT adaptörleri için birleşik ve güvenli parser/normalizer. | `holehe_scanner`, `maigret_scanner`, `socid_enricher` | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_osint_normalizer.py tests/unit/test_holehe_scanner.py tests/e2e/test_capability_reachability_e2e.py` |
| `phone_probe`<br>`agent_core/services/phone_probe.py` | Telefon Numarası OSINT ve Varlık Yoklama Servisi (Phone Probe). | `adapters_identity` | `egress`, `state`, `vault_gate`, `handle_probe` | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_phone_probe_security.py tests/e2e/test_capability_reachability_e2e.py` |
| `pillar_evidence_adapter`<br>`agent_core/services/pillar_evidence_adapter.py` | Deterministic adapter from the real 7-Pillar bundle to EvidenceItems. | `autonomous_verifier`, `task_executor` | `frequency_engine` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_pillar_evidence_adapter.py tests/unit/test_p2_cross_profiling.py tests/unit/test_p0_repairs.py` |
| `platform_registry`<br>`agent_core/services/platform_registry.py` | Platform karar merkezi — TEK sahiplik ([023]/[049]/W4.2). | `profile_router`, `mission_runner`, `preflight` | `capabilities`, `base`, `registry`, `runner`, +7 | S1:10 S2:✅ S3:✅ | `pytest -q tests/unit/test_post_units.py tests/unit/test_deep_url_cables.py tests/unit/test_wiring_api.py` |
| `post_units`<br>`agent_core/services/post_units.py` | Multimodal PostUnit & SamplingWindow builder (P1). | `target_psyche_profiler`, `frequency_engine`, `strata_engine`, `void_engine`, +2 | — | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_post_units.py tests/unit/test_epistemic_architecture_p0_p1_p2.py tests/unit/test_p0_repairs.py` |
| `profile_deep_scan`<br>`agent_core/services/profile_deep_scan.py` | P1 · PROFİL DERİNLEŞTİRME — bulunan profilleri yeteneklerle gerçekten kazı. | `deep_profile_resolver` | `capabilities`, `base`, `registry`, `runner`, +4 | S1:— S2:✅ S3:✅ | `pytest -q tests/unit/test_consent_gate_wiring.py tests/unit/test_p1_p2_deep_profiling.py tests/e2e/test_capability_reachability_e2e.py` |
| `profile_router`<br>`agent_core/services/profile_router.py` | P1 · PROFİL YÖNLENDİRME — bulunan URL → doğru yetenek. | `interface`, `deep_profile_resolver`, `deep_url_cables`, `platform_registry`, +2 | `platform_registry`, `yetenek:extractor.identity.socid`, `yetenek:sensor.ig.instagrapi`, `yetenek:sensor.x.twscrape` | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_cross_platform_targets.py tests/unit/test_wiring_api.py tests/unit/test_stage2_routes.py` |
| `psychodynamic_depth`<br>`agent_core/services/psychodynamic_depth.py` | GÖREV 2.3 + 2.4 — 4 kanalli capraz-gerilim motoru + epistemik kapi. | `deterministic_core`, `task_executor` | `theme_cluster`, `post_normalize` | S1:3 S2:✅ S3:✅ | `pytest -q tests/unit/test_gorev2_artiklar.py tests/unit/test_gorev2_depth_engine.py tests/unit/test_p0_repairs.py` |
| `report_factory`<br>`agent_core/services/report_factory.py` | FAZ D · D5 — RAPOR FABRİKASI: kanıt bağlantılı, hash'li rapor paketi. | `adapters_report_factory`, `deterministic`, `reports`, `tasks` | `evidence_timeline`, `operator_scope`, `optional_deps`, `yetenek:analyzer.media.frames`, +1 | S1:8 S2:✅ S3:✅ | `pytest -q tests/unit/test_report_factory.py tests/unit/test_stage2_routes.py tests/unit/test_uyandir.py` |
| `runtime_status`<br>`agent_core/services/runtime_status.py` | Canonical, machine-readable status for non-Python repository components. | `api` | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_rust_runtime_status.py tests/unit/test_wiring_api.py tests/e2e/test_smoke.py` |
| `search_engine`<br>`agent_core/services/search_engine.py` | Çok kaynaklı arama ve doğrulama motoru (Tavily + SerpAPI + Exa + DuckDuckGo/SearXNG). | `task_executor` | `capabilities`, `base`, `egress`, `registry`, +5 | S1:13 S2:✅ S3:✅ | `pytest -q tests/unit/test_search_engine_contract.py tests/unit/test_crawl_enricher.py tests/unit/test_p0_repairs.py` |
| `socid_enricher`<br>`agent_core/services/socid_enricher.py` | socid-extractor entegrasyonu — profil URL'sinden yapılandırılmış kimlik kaydı. | `adapters_osint`, `experimental_routes`, `web_research` | `egress`, `osint_normalizer`, `security` | S1:7 S2:✅ S3:✅ | `pytest -q tests/unit/test_socid_enricher.py tests/unit/test_minor_gate_api.py tests/unit/test_crawl_enricher.py` |
| `services.speech`<br>`agent_core/services/speech.py` | FAZ C · C2 — SES SERVİSİ: Aspasia konuşur (tek geçit = Capability Spine). | `routes.speech`, `speech_state` | `adapters_voice`, `base`, `policy`, `registry`, +5 | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_speech_faz_c.py tests/unit/test_speech_report_faz_c.py tests/e2e/test_capability_reachability_e2e.py` |
| `stealth_provider`<br>`agent_core/services/stealth_provider.py` | STEALTH_PROVIDER seçici — playwright_stealth \| invisible \| cloak \| none (FAZ 5). | `platform_registry`, `experimental_routes` | `optional_deps` | S1:1 S2:✅ S3:— | `pytest -q tests/unit/test_stealth_provider.py tests/unit/test_consolidation_faz1_5.py` |
| `taste_filter`<br>`agent_core/services/taste_filter.py` | FAZ C · C1 — JENERİK YANIT FİLTRESİ ("laf salatası düşer"). | `aspasia_chief`, `forensics_and_memory` | `threshold_calibration` | S1:2 S2:✅ S3:— | `pytest -q tests/unit/test_taste_filter_faz_c.py tests/integration/test_taste_filter_api_faz_c.py tests/unit/test_aspasia_promotion.py` |
| `theme_cluster`<br>`agent_core/services/theme_cluster.py` | GÖREV 2.1 — Denetimsiz semantik kumeleme: profil-spesifik temalar. | `deterministic_core`, `dark_triad`, `psychodynamic_depth` | — | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_gorev2_depth_engine.py tests/unit/test_deterministic_math_genesis.py tests/unit/test_p0_repairs.py` |
| `tier2_evidence_adapter`<br>`agent_core/services/tier2_evidence_adapter.py` | Narrow canonicalization for semantically explicit agent-output fields. | `autonomous_verifier`, `task_executor` | — | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_tier2_evidence_adapter.py tests/unit/test_goose_faz1_5_deep_hardening.py tests/unit/test_p0_repairs.py` |
| `timing_forensics`<br>`agent_core/services/timing_forensics.py` | Zaman forensigi: legacy dagilim olcumleri + GÖREV 2.2 yorunge motoru. | `pattern_interrupt`, `deterministic_core`, `task_executor` | — | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_depth_and_forensics.py tests/unit/test_gorev2_depth_engine.py tests/unit/test_p0_repairs.py` |
| `translation`<br>`agent_core/services/translation.py` | FAZ D · D4 — ÇEVİRİ: ses ve dinlemeyle AYNI kural — metin makineden çıkmaz. | `adapters_language`, `routes.language` | `egress`, `services.language` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_translation_local.py tests/unit/test_language_capabilities.py tests/unit/test_uyandir.py` |
| `uncertainty_engine`<br>`agent_core/services/uncertainty_engine.py` | Belirsizlik motoru — veri kalitesini ayrıştırarak puanlar. | `decision_engine`, `epistemic`, `task_executor`, `hook_studio` | `config_loader`, `confidence` | S1:13 S2:✅ S3:✅ | `pytest -q tests/unit/test_uncertainty_engine.py tests/unit/test_p0_repairs.py tests/e2e/test_smoke.py` |
| `upstream_findings`<br>`agent_core/services/upstream_findings.py` | Type-gated upstream findings & verified identity context for agent prompts. | `authenticity_auditor`, `depth_analyst`, `human_behavior`, `mirror_truth`, +4 | `claim_aggregator`, `identity_context` | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_claim_aggregator.py tests/unit/test_upstream_verification_channel.py tests/unit/test_p0_repairs.py` |
| `verdict_synthesizer`<br>`agent_core/services/verdict_synthesizer.py` | Deterministik Kanıt Özeti ve Kalibre Sentez Belgesi (verdict digest) — [FIX #4 + P0/P2] | `aspasia_chief`, `task_executor` | — | S1:5 S2:✅ S3:✅ | `pytest -q tests/unit/test_verdict_synthesizer_epistemic.py tests/unit/test_goose_faz1_5_deep_hardening.py tests/unit/test_p0_repairs.py` |
| `vision_analyzer`<br>`agent_core/services/vision_analyzer.py` | Görsel kanıt analizcisi — çoklu modlu (vision) inceleme, doğrulamalı indirme. | `task_executor` | `egress`, `llm_gateway`, `security` | S1:4 S2:✅ S3:✅ | `pytest -q tests/unit/test_vision_analyzer.py tests/unit/test_vision_analyzer_gate.py tests/e2e/test_smoke.py` |
| `operator_scope`<br>`agent_core/utils/operator_scope.py` | Operatör kapsam yardımcısı — paylaşımlı hafıza ve önbelleği operatöre göre ayırır. | `adapters_voice`, `state`, `change_tracker`, `hindsight_memory`, +8 | `principal` | S1:— S2:✅ S3:✅ | `pytest -q tests/unit/test_uyandir.py tests/unit/test_mcp_server.py tests/e2e/test_smoke.py` |
| `optional_deps`<br>`agent_core/utils/optional_deps.py` | İsteğe bağlı bağımlılık yoklaması — TEK KAYNAK. | `adapters_osint`, `crawl_enricher`, `report_factory`, `stealth_provider` | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_optional_deps_probe.py tests/unit/test_uyandir.py tests/e2e/test_smoke.py` |
| `post_normalize`<br>`agent_core/utils/post_normalize.py` | Kanonik gönderi metni normalleştirici (`list[str]` ve `list[dict]` uyumlu). | `deterministic_core`, `dark_triad`, `psychodynamic_depth`, `quote_guard` | — | S1:— S2:✅ S3:✅ | `pytest -q tests/unit/test_p0_repairs.py tests/unit/test_wiring_api.py tests/e2e/test_smoke.py` |
| `security`<br>`agent_core/utils/security.py` | Shared production security primitives. | `human_behavior`, `aspasia_chief`, `adapters_sensors`, `adapters_web`, +17 | `egress`, `operator_scope` | S1:11 S2:✅ S3:✅ | `pytest -q tests/unit/test_security_hardening.py tests/unit/test_security_isolation.py tests/e2e/test_smoke.py` |
| `vault_path`<br>`agent_core/utils/vault_path.py` | Kasa dosyası yolunun TEK çözüm kuralı (P1-33). | `vault_gate`, `api` | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_security_genesis_p0.py tests/unit/test_wiring_api.py tests/unit/test_retina_faz_a.py` |
| `version`<br>`agent_core/version.py` | Depo sürümünün TEK KAYNAĞI: kök dizindeki ``VERSION`` dosyası. | `server`, `api` | — | S1:1 S2:✅ S3:— | `pytest -q tests/unit/test_version_identity.py tests/unit/test_mcp_server.py tests/integration/test_mcp_api_status_faz_d.py` |
| `agent_worker`<br>`agent_core/workers/agent_worker.py` | PINEAL-HERETIC — Ajan Yuvası CANLILIK İŞARETÇİSİ (liveness beacon). | `agent_rack` | `egress`, `redis_bus` | S1:3 S2:✅ S3:— | `pytest -q tests/unit/test_agent_worker.py tests/unit/test_task_lifecycle.py` |

### Yaşam kırılması hattı (17)

_Zaman serisi taban çizgisi + sapma tespiti._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `lifecycle`<br>`agent_core/lifecycle/__init__.py` | Boylamsal (longitudinal) yaşam kırılması hattı. | `investigation` | `pipeline`, `report` | S1:21 | `pytest -q tests/unit/test_frame_evidence.py tests/unit/test_frame_semantics.py` |
| `baseline_builder`<br>`agent_core/lifecycle/baseline_builder.py` | Boylamsal **kişisel normal** (baseline) — sapma ölçümünün tek referansı. | `cluster_analyzer`, `default_specs`, `deviation_detector`, `medium_change`, +5 | — | S1:6 S2:✅ S3:✅ | `pytest -q tests/lifecycle/test_lifecycle_baseline.py tests/lifecycle/test_lifecycle_mutations.py tests/unit/test_p0_repairs.py` |
| `cluster_analyzer`<br>`agent_core/lifecycle/cluster_analyzer.py` | Küme analizi — tek sapma gürültü, iki sapma tesadüf, üç EKSEN desen. | `pipeline` | `baseline_builder`, `deviation_detector`, `families`, `medium_change`, +1 | S1:2 S2:✅ S3:✅ | `pytest -q tests/lifecycle/test_lifecycle_cluster_analyzer.py tests/lifecycle/test_lifecycle_mutations.py tests/unit/test_deterministic_math_genesis.py` |
| `default_specs`<br>`agent_core/lifecycle/default_specs.py` | Varsayılan sinyal semantiği — toleransın TEK beyan yeri. | `pipeline` | `baseline_builder` | S1:4 S2:✅ S3:✅ | `pytest -q tests/lifecycle/test_lifecycle_baseline.py tests/lifecycle/test_rare_event_decline.py tests/unit/test_wiring_timing.py` |
| `deviation_detector`<br>`agent_core/lifecycle/deviation_detector.py` | Sapma dedektörü — baseline'a göre sapmayı KANIT kaydına çevirir. | `cluster_analyzer`, `pipeline` | `baseline_builder`, `families`, `medium_change`, `rare_event`, +1 | S1:3 S2:✅ S3:✅ | `pytest -q tests/lifecycle/test_lifecycle_deviation_detector.py tests/lifecycle/test_lifecycle_mutations.py tests/unit/test_deterministic_math_genesis.py` |
| `families`<br>`agent_core/lifecycle/families.py` | Sinyal aileleri — bağımsızlık sayımının tek kaynağı. | `cluster_analyzer`, `deviation_detector`, `pipeline` | — | S1:2 S2:✅ S3:✅ | `pytest -q tests/lifecycle/test_lifecycle_mutations.py tests/lifecycle/test_lifecycle_cluster_analyzer.py tests/unit/test_wiring_timing.py` |
| `ig_time`<br>`agent_core/lifecycle/ig_time.py` | Instagram medya zamanı — shortcode'dan bağımsız çapraz doğrulama. | `observation_adapter`, `task_executor` | — | S1:2 S2:✅ S3:— | `pytest -q tests/lifecycle/test_lifecycle_ig_time.py tests/lifecycle/test_investigation.py tests/unit/test_deterministic_intelligence_contract.py` |
| `investigation`<br>`agent_core/lifecycle/investigation.py` | Soruşturma döngüsü — raporun "bilmiyorum"larını kapatmayı DENER, uydurmaz. | `task_executor` | `lifecycle`, `visual_frames` | S1:1 S2:✅ S3:✅ | `pytest -q tests/lifecycle/test_investigation.py tests/unit/test_p0_repairs.py tests/e2e/test_smoke.py` |
| `media_provenance`<br>`agent_core/lifecycle/media_provenance.py` | Medya kökeni kapısı — "kurgu mu, sızıntı mı?" sorusunun tek cevap yeri. | `observation_adapter`, `visual_frames`, `frame_evidence`, `task_executor` | — | S1:2 S2:✅ S3:✅ | `pytest -q tests/lifecycle/test_lifecycle_media_provenance.py tests/lifecycle/test_investigation.py tests/unit/test_frame_evidence.py` |
| `medium_change`<br>`agent_core/lifecycle/medium_change.py` | Üretim biçimi değişimi — karıştırıcı etkenin ÖLÇÜLMESİ (tahmini değil). | `cluster_analyzer`, `deviation_detector`, `pipeline` | `baseline_builder` | S1:3 S2:✅ S3:✅ | `pytest -q tests/lifecycle/test_lifecycle_medium_change.py tests/lifecycle/test_lifecycle_mutations.py tests/unit/test_deterministic_math_genesis.py` |
| `observation_adapter`<br>`agent_core/lifecycle/observation_adapter.py` | Gözlem adaptörü — mevcut Pineal verisini TARİHLİ sinyal serisine çevirir. | `pipeline` | `frequency_engine`, `baseline_builder`, `ig_time`, `media_provenance`, +1 | S1:6 S2:✅ S3:✅ | `pytest -q tests/unit/test_frame_evidence.py tests/unit/test_deterministic_math_genesis.py tests/unit/test_p0_repairs.py` |
| `persistence`<br>`agent_core/lifecycle/persistence.py` | Kalıcılık ölçümü — "iki uç nokta" yanılsamasının kapatıldığı yer. | `cluster_analyzer`, `pipeline` | `baseline_builder` | S1:1 S2:✅ S3:✅ | `pytest -q tests/lifecycle/test_lifecycle_persistence.py tests/unit/test_p0_repairs.py tests/e2e/test_smoke.py` |
| `pipeline`<br>`agent_core/lifecycle/pipeline.py` | Boylamsal hattın orkestratörü — veriden mühürlü rapora tek çağrı. | `lifecycle`, `deterministic_core`, `frame_semantics`, `task_executor` | `baseline_builder`, `cluster_analyzer`, `default_specs`, `deviation_detector`, +7 | S1:8 S2:✅ S3:✅ | `pytest -q tests/lifecycle/test_lifecycle_pipeline.py tests/unit/test_frame_semantics.py tests/integration/test_pipeline_e2e_wiring.py` |
| `rare_event`<br>`agent_core/lifecycle/rare_event.py` | Seyrek/ikili sinyalde ORAN düşüşü — "yavaş ölen ritüel" kaybolmasın. | `deviation_detector` | `baseline_builder` | S1:2 S2:✅ S3:✅ | `pytest -q tests/lifecycle/test_rare_event_decline.py tests/unit/test_deterministic_math_genesis.py tests/integration/test_task_executor_flow.py` |
| `report`<br>`agent_core/lifecycle/report.py` | Yaşam kırılması raporu — mühürlenebilir, tiplenmiş çıktı sözleşmesi. | `lifecycle`, `pipeline` | — | S1:2 S2:✅ S3:✅ | `pytest -q tests/lifecycle/test_semantic_contract.py tests/lifecycle/test_lifecycle_pipeline.py tests/unit/test_p0_repairs.py` |
| `strata_bridge`<br>`agent_core/lifecycle/strata_bridge.py` | Strata köprüsü — pillar'ın ÖN-HESAPLANMIŞ erken/geç karşılaştırmasını okur. | `pipeline` | `frequency_engine` | S1:1 S2:✅ S3:✅ | `pytest -q tests/lifecycle/test_lifecycle_strata_bridge.py tests/unit/test_deterministic_math_genesis.py tests/integration/test_task_executor_flow.py` |
| `visual_frames`<br>`agent_core/lifecycle/visual_frames.py` | Tarihli görsel kare sözleşmesi — zaman serisi görsel kanıtın TEK taşıyıcısı. | `investigation`, `observation_adapter` | `baseline_builder`, `media_provenance` | S1:2 S2:✅ S3:✅ | `pytest -q tests/unit/test_frame_evidence.py tests/lifecycle/test_lifecycle_mutations.py tests/unit/test_p0_repairs.py` |

### Aspasia (sohbet) (4)

_Gözlemci persona; telemetri özeti + sohbet, karar verici değildir._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `aspasia_chief`<br>`agent_core/aspasia/aspasia_chief.py` | ASPASIA — kullanıcıya bakan Sokratik şef katmanı (danışman, kanıt bekçisi). | `api` | `interface`, `llm_gateway`, `taste_filter`, `verdict_synthesizer`, +1 | S1:7 S2:✅ S3:✅ | `pytest -q tests/integration/test_aspasia_chief.py tests/unit/test_aspasia_promotion.py tests/unit/test_wiring_api.py` |
| `interface`<br>`agent_core/aspasia/interface.py` | ASPASIA PROMOTION — merkezi doğal-dil arayüzünün okuma/komut katmanı. | `aspasia_chief`, `api`, `aspasia_state` | `cognitive_router`, `final_routing_policy`, `profile_router` | S1:9 S2:✅ S3:✅ | `pytest -q tests/unit/test_stage2_routes.py tests/unit/test_aspasia_promotion.py tests/unit/test_wiring_api.py` |
| `aspasia.mobile_coach`<br>`agent_core/aspasia/mobile_coach.py` | Mobil danışman (koç) istemi — SUNUCU TARAFINDA kurulur. | `routes.mobile_coach` | — | S1:1 S2:✅ S3:— | `pytest -q tests/unit/test_mobile_coach_bridge.py` |
| `dialogue_manager`<br>`agent_core/chat/dialogue_manager.py` | Diyalog yöneticisi — görev başına oturum, mesaj geçmişi ve sıralı yanıt üretimi. | `api` | `llm_gateway` | S1:3 S2:✅ S3:— | `pytest -q tests/unit/test_dialogue_manager_retention.py tests/test_system_modules.py tests/unit/test_minor_gate_api.py` |

### MCP / araç köprüsü (8)

_Defterdeki yetenekleri MCP araçları olarak sunar._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `mcp`<br>`agent_core/mcp/__init__.py` | FAZ D · D1 — MCP (Model Context Protocol) ihracı. | `server`, `forensics_and_memory` | `protocol`, `server`, `tools` | S1:10 | `pytest -q tests/unit/test_mcp_tools.py tests/unit/test_mcp_server.py` |
| `__main__`<br>`agent_core/mcp/__main__.py` | ``python -m agent_core.mcp`` — MCP stdio sunucusu giriş noktası. | — | `server` | S1:2 | `pytest -q tests/unit/test_mcp_server.py tests/integration/test_mcp_server_stdio.py` |
| `protocol`<br>`agent_core/mcp/protocol.py` | FAZ D · D1 — MCP (Model Context Protocol) tel katmanı: JSON-RPC 2.0 + sürüm. | `mcp`, `server`, `forensics_and_memory` | — | S1:5 S2:✅ S3:— | `pytest -q tests/unit/test_mcp_protocol.py tests/unit/test_mcp_server.py` |
| `results`<br>`agent_core/mcp/results.py` | FAZ D · D1 — CapabilityResult → MCP sonucu (dürüst çeviri). | `server` | `base` | S1:1 S2:✅ S3:— | `pytest -q tests/unit/test_mcp_results.py tests/unit/test_mcp_server.py` |
| `server`<br>`agent_core/mcp/server.py` | FAZ D · D1 — MCP sunucusu: Pineal'in yetenekleri standart kapıdan dışarıda. | `mcp`, `__main__`, `forensics_and_memory` | `base`, `policy`, `registry`, `runner`, +7 | S1:2 S2:✅ S3:— | `pytest -q tests/unit/test_mcp_server.py tests/unit/test_version_identity.py tests/integration/test_mcp_api_status_faz_d.py` |
| `state_bridge`<br>`agent_core/mcp/state_bridge.py` | FAZ D · D1 — MCP için durum köprüsü: kasa gerçeği + giriş kontrolü. | `server`, `forensics_and_memory` | `policy`, `state`, `safety.minor_gate` | S1:2 S2:✅ S3:— | `pytest -q tests/unit/test_mcp_state_bridge.py tests/unit/test_mcp_server.py tests/integration/test_mcp_api_status_faz_d.py` |
| `status`<br>`agent_core/mcp/status.py` | FAZ D · D1 — MCP sunucusunun KENDİ durum aracı (``pineal_status``). | `server` | `base`, `policy`, `registry` | S1:1 S2:✅ S3:— | `pytest -q tests/unit/test_mcp_server.py` |
| `tools`<br>`agent_core/mcp/tools.py` | FAZ D · D1 — yetenek defteri → MCP araçları (tek kaynak, uydurma yok). | `mcp`, `server`, `forensics_and_memory` | `base`, `registry` | S1:4 S2:✅ S3:— | `pytest -q tests/unit/test_mcp_tools.py tests/unit/test_export_skills.py tests/unit/test_mcp_server.py` |

### Sensörler (kazıyıcı) (2)

_Instagram kazıyıcı ve oturum katmanı._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `instagram_ghost`<br>`agent_core/scraper/instagram_ghost.py` | PINEAL-HERETIC v2.0 - Instagram Ghost Scraper (Self-Hosted) | `adapters_sensors`, `run_scraper`, `platform_registry`, `api`, +3 | — | S1:16 S2:✅ S3:— | `pytest -q tests/unit/test_instagram_ghost_captions.py tests/test_instagram_ghost.py tests/unit/test_post_units.py` |
| `run_scraper`<br>`agent_core/scraper/run_scraper.py` | CLI kazıyıcı girişi — kasa kapısı KOMUT SATIRINDA da uygulanır. | — | `instagram_ghost`, `vault_gate` | S1:1 S2:✅ S3:— | `pytest -q tests/unit/test_p1_5_scraper_errors.py` |

### Sözleşmeler (veri modelleri) (11)

_Pydantic modelleri; herkes kullanır, kimseyi tetiklemez._

| Modül | Ne yapar | Kim tetikler | Neyi tetikler | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `channel_status`<br>`agent_core/domain/channel_status.py` | P0 · KANAL DURUMU — "koşmadı" ile "bulamadı" AYRIMI. | 6 modül kullanır | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_honest_pipeline_integration.py tests/unit/test_wiring_api.py tests/unit/test_identity_context.py` |
| `content_basis`<br>`agent_core/domain/content_basis.py` | P0 · KANIT TİPİ AYRIMI — "gönderi" ile "arama sonucu" AYNI ŞEY DEĞİLDİR. | 6 modül kullanır | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_honest_pipeline_integration.py tests/unit/test_p0_repairs.py tests/unit/test_post_units.py` |
| `evidence_models`<br>`agent_core/domain/evidence_models.py` | Canonical, epistemically typed evidence contract. | 21 modül kullanır | — | S1:11 S2:✅ S3:✅ | `pytest -q tests/unit/test_claim_aggregator.py tests/unit/test_evidence_timeline.py tests/unit/test_mcp_server.py` |
| `memory_models`<br>`agent_core/domain/memory_models.py` | Alan modelleri — görev, profil ve oturum verisinin TİPLİ sözleşmesi. | 8 modül kullanır | — | S1:39 S2:✅ S3:✅ | `pytest -q tests/unit/test_wiring_api.py tests/unit/test_model_chains.py tests/unit/test_wiring_timing.py` |
| `message_context_models`<br>`agent_core/domain/message_context_models.py` | Prompt-neutral decision context for controlled evidence handoff. | 3 modül kullanır | — | S1:— | — |
| `pillar_models`<br>`agent_core/domain/pillar_models.py` | Pineal 7-Pillar Wave-1 deterministic domain contracts. | 15 modül kullanır | — | S1:17 S2:✅ S3:— | `pytest -q tests/unit/test_evidence_timeline.py tests/unit/test_verifier_dual_mode.py tests/unit/test_pillar_bundle_bridge.py` |
| `pillar_wave2_models`<br>`agent_core/domain/pillar_wave2_models.py` | Pineal 7-Pillar Wave-2 deterministic domain contracts. | 6 modül kullanır | — | S1:8 S2:✅ S3:✅ | `pytest -q tests/unit/test_verifier_dual_mode.py tests/unit/test_pillar_bundle_bridge.py tests/unit/test_p0_repairs.py` |
| `pipeline_status`<br>`agent_core/domain/pipeline_status.py` | Boru hattı durum kümesi — görev yaşam döngüsünün SÖZLÜĞÜ. | 6 modül kullanır | — | S1:13 | `pytest -q tests/unit/test_p0_repairs.py tests/unit/test_decision_engine.py` |
| `responsibility`<br>`agent_core/domain/responsibility.py` | Sorumluluk Zinciri (Responsibility Chain) — görev sözleşmesi ve iz şeması. | 1 modül kullanır | — | S1:2 S2:✅ S3:✅ | `pytest -q tests/audit/test_responsibility_rules.py tests/unit/test_task_contract_wiring.py tests/unit/test_p0_repairs.py` |
| `task_execution_state`<br>`agent_core/domain/task_execution_state.py` | Isolated task lifecycle projection and conservative route-completion policy. | 2 modül kullanır | — | S1:1 S2:✅ S3:✅ | `pytest -q tests/unit/test_sprint2_task_state.py tests/unit/test_p0_repairs.py tests/unit/test_wiring_api.py` |
| `schemas.telemetry`<br>`agent_core/schemas/telemetry.py` | Telemetri olay şeması — arayüze akan olayların TİPLİ sözleşmesi. | 3 modül kullanır | — | S1:5 | `pytest -q tests/unit/test_task_lifecycle.py tests/unit/test_security_hardening.py` |

## 7 · Arayüz (42 dosya)

`http` kenarları arayüz dosyasında geçen `/api/...` yollarının FastAPI rota tablosuyla eşleşmesidir.

| Dosya | Kim içerir | Çağırdığı API modülleri | İçerdikleri | Kanıt | Doğrula |
| --- | --- | --- | --- | --- | --- |
| `frontend/src/App.svelte` | `main.ts` | `vault_and_agents` | `Icon.svelte`, `SupportPanel.svelte`, `UnifiedPinealCockpit.svelte`, `WelcomeLanding.svelte`, +3 | S1:6 | `pytest -q tests/unit/test_edge_ws_auth_proxy.py tests/unit/test_status_source_honesty.py` |
| `frontend/src/components/Icon.svelte` | `App.svelte`, `UnifiedPinealCockpit.svelte`, `WelcomeLanding.svelte`, +21 | — | — | S1:dolaylı | `cd frontend && npx vitest run deterministic-cockpit.test.ts modern-cockpit.test.ts` |
| `frontend/src/components/SupportPanel.svelte` | `App.svelte` | `api`, `forensics_and_memory`, `support`, `tasks` | `store.ts` | S1:2 | `cd frontend && npx vitest run support-resolution.test.ts` |
| `frontend/src/components/TaskEvidence.svelte` | `UnifiedPinealCockpit.svelte`, `HomeDecisionBrief.svelte` | — | — | S1:1 | `cd frontend && npx vitest run task-evidence.test.ts` |
| `frontend/src/components/UnifiedPinealCockpit.svelte` | `App.svelte` | `api`, `brain_hub`, `commander`, `experimental_routes`, +9 | `Icon.svelte`, `TaskEvidence.svelte`, `AspasiaChatTab.svelte`, `BrowserControlTab.svelte`, +19 | S1:7 | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/WelcomeLanding.svelte` | `App.svelte` | `deterministic` | `Icon.svelte`, `sampleDossier.ts`, `store.ts` | S1:1 | `cd frontend && npx vitest run deterministic-cockpit.test.ts` |
| `frontend/src/components/cockpit/AspasiaChatTab.svelte` | `UnifiedPinealCockpit.svelte` | `experimental_routes`, `routes.minor_gate`, `routes.mobile_coach` | `Icon.svelte`, `store.ts` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/BrowserControlTab.svelte` | `UnifiedPinealCockpit.svelte` | `browser_routes` | `Icon.svelte`, `store.ts` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/CockpitHeader.svelte` | `UnifiedPinealCockpit.svelte` | — | `Icon.svelte`, `consoleAudio.ts`, `telemetry.ts`, `theme.ts`, +1 | S1:1 | `cd frontend && npx vitest run phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/CockpitSidebar.svelte` | `UnifiedPinealCockpit.svelte` | — | `Icon.svelte`, `theme.ts`, `version.ts` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/CompanyTab.svelte` | `UnifiedPinealCockpit.svelte` | `company` | `Icon.svelte`, `channelStatus.ts`, `store.ts` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/CrossScanTab.svelte` | `UnifiedPinealCockpit.svelte` | `brain_hub`, `commander`, `experimental_routes` | `Icon.svelte`, `activeDossierBridge.ts`, `channelStatus.ts`, `store.ts` | S1:1 | `cd frontend && npx vitest run phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/DemoAndTermsModal.svelte` | `UnifiedPinealCockpit.svelte` | — | `Icon.svelte` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/DeterministicWorkbench.svelte` | `HomeTargetLauncher.svelte` | `deterministic`, `reports` | `Icon.svelte`, `store.ts` | S1:1 | `cd frontend && npx vitest run deterministic-cockpit.test.ts` |
| `frontend/src/components/cockpit/HistoryReportModal.svelte` | `UnifiedPinealCockpit.svelte` | `reports` | `Icon.svelte`, `theme.ts`, `store.ts` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/HomeAdvisorAndAgents.svelte` | `HomeDashboardTab.svelte` | — | `Icon.svelte`, `channelStatus.ts`, `taskRunStatus.ts`, `theme.ts`, +1 | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/HomeDashboardTab.svelte` | `UnifiedPinealCockpit.svelte` | — | `Icon.svelte`, `HomeAdvisorAndAgents.svelte`, `HomeDecisionBrief.svelte`, `HomeGuideBanner.svelte`, +4 | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/HomeDecisionBrief.svelte` | `HomeDashboardTab.svelte` | — | `Icon.svelte`, `TaskEvidence.svelte`, `LifeRuptureMatrix.svelte`, `channelStatus.ts`, +4 | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/HomeGuideBanner.svelte` | `HomeDashboardTab.svelte` | — | `Icon.svelte`, `store.ts` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/HomeTargetLauncher.svelte` | `HomeDashboardTab.svelte` | — | `Icon.svelte`, `DeterministicWorkbench.svelte`, `theme.ts`, `store.ts` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/JuryConsensusPanel.svelte` | `SystemToolsTab.svelte` | — | `Icon.svelte`, `activeDossierBridge.ts`, `store.ts` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/LifeRuptureMatrix.svelte` | `HomeDecisionBrief.svelte` | — | `epistemic.ts` | S1:1 | `cd frontend && npx vitest run deterministic-cockpit.test.ts` |
| `frontend/src/components/cockpit/LilithStudioTab.svelte` | `UnifiedPinealCockpit.svelte` | `hook_studio`, `lilith` | `Icon.svelte`, `store.ts` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/MediaVoiceTab.svelte` | `UnifiedPinealCockpit.svelte` | `forensics_and_memory` | `Icon.svelte`, `activeDossierBridge.ts`, `channelStatus.ts`, `store.ts` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/ReportsMemoryTab.svelte` | `UnifiedPinealCockpit.svelte` | `api`, `forensics_and_memory`, `public_demo`, `reports`, +2 | `Icon.svelte`, `store.ts` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/SettingsModal.svelte` | `UnifiedPinealCockpit.svelte` | — | `Icon.svelte` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/cockpit/SystemToolsTab.svelte` | `UnifiedPinealCockpit.svelte` | `api`, `brain_hub`, `experimental_routes`, `forensics_and_memory`, +3 | `Icon.svelte`, `JuryConsensusPanel.svelte`, `channelStatus.ts`, `store.ts` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/components/visualizers/NeuralTelemetryBoard.svelte` | `App.svelte` | — | `Icon.svelte`, `channelStatus.ts` | S1:1 | `cd frontend && npx vitest run neural-telemetry-board.test.ts` |
| `frontend/src/lib/activeDossierBridge.ts` | `CrossScanTab.svelte`, `JuryConsensusPanel.svelte`, `MediaVoiceTab.svelte` | `commander` | `store.ts` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/lib/channelStatus.ts` | `CompanyTab.svelte`, `CrossScanTab.svelte`, `HomeAdvisorAndAgents.svelte`, +4 | — | — | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts neural-telemetry-board.test.ts` |
| `frontend/src/lib/consoleAudio.ts` | `UnifiedPinealCockpit.svelte`, `CockpitHeader.svelte` | — | — | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/lib/decisionBrief.ts` | `HomeDashboardTab.svelte`, `HomeDecisionBrief.svelte` | — | `epistemic.ts` | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/lib/epistemic.ts` | `HomeDecisionBrief.svelte`, `LifeRuptureMatrix.svelte`, `decisionBrief.ts` | — | — | S1:1 | `cd frontend && npx vitest run deterministic-cockpit.test.ts` |
| `frontend/src/lib/evidence.ts` | `UnifiedPinealCockpit.svelte` | — | — | S1:1 | `cd frontend && npx vitest run evidence.test.ts` |
| `frontend/src/lib/sampleDossier.ts` | `WelcomeLanding.svelte` | — | — | S1:dolaylı | `cd frontend && npx vitest run deterministic-cockpit.test.ts` |
| `frontend/src/lib/taskRunStatus.ts` | `UnifiedPinealCockpit.svelte`, `HomeAdvisorAndAgents.svelte`, `HomeDashboardTab.svelte` | — | — | S1:dolaylı | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/lib/tauriBridge.ts` | `UnifiedPinealCockpit.svelte`, `main.ts` | — | `version.ts` | S1:1 | `pytest -q tests/unit/test_version_identity.py` |
| `frontend/src/lib/telemetry.ts` | `App.svelte`, `UnifiedPinealCockpit.svelte`, `CockpitHeader.svelte` | `api`, `forensics_and_memory`, `routes.telemetry` | `store.ts` | S1:2 | `cd frontend && npx vitest run phase-zero-regression.test.ts` |
| `frontend/src/lib/theme.ts` | `UnifiedPinealCockpit.svelte`, `CockpitHeader.svelte`, `CockpitSidebar.svelte`, +4 | — | — | S1:2 | `cd frontend && npx vitest run modern-cockpit.test.ts phase-zero-regression.test.ts` |
| `frontend/src/lib/version.ts` | `CockpitSidebar.svelte`, `tauriBridge.ts`, `main.ts` | — | — | S1:1 | `pytest -q tests/unit/test_version_identity.py` |
| `frontend/src/main.ts` | — | — | `App.svelte`, `tauriBridge.ts`, `version.ts` | S1:1 | `pytest -q tests/unit/test_version_identity.py` |
| `frontend/src/store.ts` | `App.svelte`, `SupportPanel.svelte`, `UnifiedPinealCockpit.svelte`, +20 | `api`, `forensics_and_memory`, `support`, `tasks` | — | S1:8 | `cd frontend && npx vitest run task-evidence.test.ts modern-cockpit.test.ts` |

## 8 · Kurallar (yeni bir parça eklerken)

1. **Yeni modül** → otomatik haritaya girer; katmanı `LAYER_RULES`'tan gelir. Eşleşmezse `--check` düşer.
2. **Kanıtsız parça giremez:** ajan/yetenek/kapı için en az bir test (S1) zorunlu; her modülün
   fonksiyon gövdesi en az bir testte yürümeli (S2). Muafiyet yalnız gerekçeyle (`RUNTIME_EXEMPT`).
3. **Ana zincir kopamaz:** `CHAINS` içindeki her ok kodda var olmalı ve çalışma zamanında kanıtlı olmalı.
4. Değişiklikten sonra: `python scripts/mimari_harita.py` (harita) ve gerekirse
   `python scripts/mimari_harita.py --kanit-kos` (çalışma zamanı raporu). CI ikisini de denetler.

