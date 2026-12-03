# Changelog

## Unreleased — 2026-12-01 — Yeteneklerin uçtan uca erişimi ölçüldü (S3 0/28 → 28/28) + iki gerçek kusur

- **Yeni `tests/e2e/test_capability_reachability_e2e.py`:** defterdeki 28 yeteneğin
  her biri artık GERÇEK bir kullanıcı girişinden (HTTP ucu) koşturuluyor; kasa gerçek
  `/api/vault` + `/api/vault/unlock` akışıyla açılıyor, hiçbir kapı atlanmıyor. Taklit
  edilen tek şey dış dünya: HTTP (`MockTransport`), DNS (sabit public adres — SSRF
  denetimi gerçek kodla koşar), ham soket (gerçek ağ yasak) ve üçüncü taraf
  kütüphane/CLI'lar. Dört giriş akışı:
  ana analiz (`/api/initiate` → X sensörü → OSINT ajanı → derin profil → kimlik
  araması: twscrape, maigret, handle_probe, holehe, instagrapi, socid, searxng) ·
  operatör onayı (trafilatura → crawl4ai → scrapling) · X ikinci okuma yolu
  (agent-reach) · araç uçları (medya ×4, kurum ×3, dil ×2, ses ×3, jüri, rapor ×3,
  telefon). Aynı araç istekleri kasa KİLİTLİYKEN de koşturuluyor: hiçbir yetenek
  gövdesine girilmiyor. Defter testi: yeni bir yetenek bir giriş akışına bağlanmadan
  eklenemez (`ORPHANS` boş).
- **Kusur 1 — meslek beyanı anahtarsız kurulumda doğrulanmıyordu:**
  `identity_context.enrich_public_identity_context` yalnız ücretli arama anahtarı
  (Tavily/SerpAPI/Exa) varsa çalışıyordu; operatör SearXNG'yi açık yapılandırmış olsa
  bile biyografideki "Oyuncu" beyanı hiç aranmıyordu. Artık açıkça yapılandırılmış
  SearXNG de sayılıyor; kazıma tabanlı DuckDuckGo yedeği bilinçli olarak sayılmıyor
  (davranış korunur). İki birim testi eklendi.
- **Kusur 2 — operatör onay yolu ölüydü:** `/api/scraper/authorize-alternative` ucunun
  beklediği `pending_alternative_authorization` teklifini yazan kod FAZ A'da
  (2026-10-05) silinmişti; uç her zaman `no_pending_authorization` dönüyor, ONAY
  KABLOSU (`authorized_alternatives` → `cross_platform_authorized`) ve temiz metin
  omurgası hiçbir akıştan tetiklenmiyordu (birim testleri teklifi elle enjekte ederek
  bunu gizliyordu). Artık çapraz arama kapalı olduğu için duran görev
  (`cross_platform_disabled` / `unsupported_platform`) operatöre bir onay teklifi
  bırakıyor. Teklif tek başına hiçbir şey yapmaz (dış istek yok, kapı açılmaz);
  yalnız operatör onaylarsa uç çocuk kilidi + kasa kapısından geçerek araştırmayı koşar.
- Harita: yetenek S3 **0/28 → 28/28**, modül S3 148 → **173**/203, bağlantı kanıtı
  674 → **703**/734 kenar. README: **3609 passed**, 327 test modülü, 857 dosya,
  `backend/api.py` 5748 satır.
- CI'da canlı OpenRouter fiyatı yine kaydı: `deepseek/deepseek-v4-pro` dakikalar arayla
  $0.63389/$1.5792 (CI 47220273670) ve $0.62375/$1.5086 (CI 47221703096) okundu — yeni bir
  kotasyon ailesi (oran ~0.40-0.41). Kasım 26-28 emsali gibi tarihsel durum olarak kaydedildi:
  rejim tavan/tabanı genişlemez, aile dışı oran yine kırmızı yanar + test.

## Unreleased — 2026-12-01 — README haritayı gösteriyor + bayat sayılar düzeltildi

- **README §14'e otomatik harita özeti:** `scripts/mimari_harita.py` artık README'deki
  `<!-- MIMARI_HARITA:BASLA -->` … `<!-- MIMARI_HARITA:BITIR -->` bloğunu da üretir:
  parça sayıları + S1/S2/S3 kanıt sütunları (tam haritayla AYNI satırlar, tek kaynak),
  katman diyagramı (mermaid), 7 ana zincirin durumu ve hızlı bulucu. `--check`
  (dolayısıyla CI) README özeti bayatsa kırmızı yanar; sözleşme
  `test_readme_map_summary_is_fresh_and_visible`. §1 okuma rehberine harita satırı,
  §15'e `mimari_harita.py --check` komutu eklendi.
- **Bayat README sayıları düzeltildi:** arka uç 3321+ → **3600 passed**, ön yüz
  37/37 → **43/43**, test modülü 312 → **326**, `backend/api.py` 5601 → **5705** satır.
- Harita üretecinde sayım tablosu ve katman diyagramı yardımcı fonksiyonlara
  ayrıldı; `docs/MIMARI_HARITA.md` bayt bayt aynı kaldı.

## Unreleased — 2026-12-01 — MİMARİ KANIT HARİTASI (öğrenme eğrisi + unutma riski)

- **`scripts/mimari_harita.py` → `docs/MIMARI_HARITA.md` + `docs/mimari_harita.json`:**
  sistemin tek gezilebilir haritası artık **koddan üretilir** (AST import grafiği,
  yürütücünün `self.agents` tablosu, yetenek defteri, `PolicyKernel` kapıları,
  FastAPI'nin gerçek rota tablosu, Svelte dosyalarındaki `/api/...` çağrıları).
  Her parça için *nerede · kim tetikler · neyi tetikler · kanıt seviyesi · tek
  doğrulama komutu*; hızlı bulucu (MemoryCrystal, HindsightMemory, ChangeTracker,
  PolicyKernel, MinorGate, Vault…), katman diyagramı ve ana zincirler.
- **Kanıt seviyeleri:** S1 statik (test hedefliyor), S2 çalışma zamanı (fonksiyon
  gövdesi bir testte gerçekten yürüdü — `--cov-context=test`), S3 uçtan uca, ve
  kenar başına **bağlantı kanıtı** (iki uç aynı testte birlikte yürüdü).
  Ölçüm `reports/mimari_kanit.json`'da; CI aynı test koşusundan yeniden ölçer.
- **CI bekçisi + sözleşme testi** (`tests/unit/test_mimari_harita.py`): harita
  bayatsa, kanıtsız ajan/yetenek/kapı/arayüz dosyası, kopan ana zincir ya da BOŞ
  test dosyası varsa kırmızı. Elle yazılmış sayı yok.
- **Haritanın bulduğu boşluklar kapatıldı:** `8ea5ad6`'da yanlışlıkla **boşaltılmış
  5 test dosyası** (2053 satır: `test_aspasia_state_consistency`, `test_audit_regression`,
  `test_aspasia_promotion`, `test_aspasia_depth_hukmu`, `test_authenticity_auditor`)
  geri yüklendi ve bugünkü sözleşmeye (rıza alanları, deterministik URL geri düşüşü,
  kokpit dosya adı) hizalandı; `analyzer.media.similarity` yeteneği, `python -m
  agent_core.mcp` giriş noktası ve `NeuralTelemetryBoard.svelte` için ilk testler yazıldı.
- **Katalog bekçisi:** `deepseek/deepseek-v4-flash` canlı fiyatı iki sabit durum
  arasında gidip geliyor ($0.09/$0.18 ↔ $0.12/$0.17; CI 47017501022). İkisi de
  EXACT_ONLY ölçülmüş durum olarak kaydedildi (bant/enterpolasyon yok); bütün
  durumları EXACT_ONLY olan modelde üçüncü bir fiyat artık çökmeden `FAIL:` verir.

## Unreleased — 2026-12-01 — PR #205: EPİSTEMİK MİMARİ P0 → P1 → P2 (+ main/PR #204 ile kayıpsız birleşme)

- **P0 — CI, maliyet tavanı, epistemik kapı:** `depth_analyst` jüri notunu
  (`contradiction_detail`) asla `evidence_quote`'a sızdırmaz; `llm_gateway`
  çağrı/görev başına token + maliyet ön kontrolü (main'in prompt-bayt tavanıyla
  birleşik); kanonik `Claim` / `SamplingWindow` / `EvidenceTimelineEntry`
  sözleşmesi; kaynaksız LLM çıktısı hiçbir katmanda `[GÖZLEM]`'e terfi etmez
  (tier2 adaptörü, rapor rozetleri KAYNAKSIZ/BELİRSİZ, Svelte rozetleri,
  `data_score`, tek kelimelik meslek iddiası kapısı). `status="UNVERIFIED"`
  hiçbir zaman güven taşımaz.
- **P1:** çok-kipli gönderi kartları (PostUnit + görsel rolleri),
  IdentityContext bio-kopya tekilleştirme (shingle Jaccard ≥ 0.60) ve adaş
  derecesi, beyan edilen meslek/kategorinin ("Oyuncu") açık webde aktif
  doğrulanması, `upstream_findings` doğrulama kanalı, `claim_aggregator`
  (`independent_source_count`, `conflict_ids`, `do_not_promote`).
- **P2:** strata üç tertil + sıfır taban koruması + tam Unicode emoji +
  `LOW_POWER`; void Türkçe gövde/ek + olumsuzluk + `NOT_OBSERVED_IN_SAMPLE`;
  kanıt defteri (`build_evidence_ledger`) ile zorunlu `evidence_ids` sentez
  denetimi (`validate_synthesis`) ayrımı; hafıza kristaline yalnız
  doğrulanmış/gözlenmiş, kaynaklı kayıt girer (`admission_reason`).
- **Birleşme:** main'in FAZ 1.5 sertleştirmesiyle 25 çakışma dosya dosya
  uzlaştırıldı; iki tarafın kapıları birlikte çalışır (ayrıntı PR #205 gövdesinde).
- **Canlı fiyat hizalaması:** `deepseek/deepseek-v4-flash` $0.09/$0.18 → $0.12/$0.17
  (CI canlı OpenRouter ölçümü; sayaç, katalog ve doğrulayıcı birlikte).

## Unreleased — 2026-11-23 — SAF ÇÖP TEMİZLİĞİ (hiçbir özellik değişmedi)

- **21 ölü dosya silindi** (hiçbir kod, test ya da CI adımı onları kullanmıyordu):
  - Ön yüz varlıkları: `frontend/public/atlas_epifiz_observatory.jpg`,
    `frontend/public/icons.svg`, `frontend/src/assets/cockpit-v10-reference.webp`,
    `frontend/README.md` (Vite şablonunun varsayılan dosyası).
  - Eski raporlar: `UX_Kullanılabilirlik_Raporu.md`, `docs/smoke-2026-11-11/`,
    `docs/reports/DENETIM_2026-10-16.md`, `DUZELTME_FAZ2_KAPANIS_2026-10-18.md`,
    `UC_REPO_KARSILASTIRMA_2026-11-08.md`, `RESEARCH/` (5 dosya).
  - Eski dönem doğrulama betikleri: `scripts/revert_verification_p0…p4.py`, `p8.py`,
    `scripts/apply_p1_fixes.py`.
- **Bırakıldı (bir teste ya da çalışan koda bağlı):** `living_pineal_disk.png`
  (envanter testi sabit yolu), `revert_verification_p9.py` (sözleşme testi),
  `docs/reports/API_MONOLITH_SPLIT_PLAN.md` (ratchet testi okuyor),
  `JULES_DENETIM_2026-10-06.md` (`audit_regression.py` okuyor, CI'da koşuyor),
  `RELEASE_EVIDENCE.md` (release-gates.yml geçiş kriteri), `REMEDIYASYON.md`
  (`requirements-blocked.txt` yönlendiriyor), kök `scraper.py` (B4 sözleşme testi).
- `scripts/generate_inventory_page.py`: B listesindeki `revert_verification_p8.py`
  satırı, aynı işin yaşayan temsilcisi `revert_verification_p9.py` ile değiştirildi
  (`test_inventory_page.py` bu listeyi en az 26 dosyaya kilitliyor); README'deki
  envanter sayısı ve rapor sayısı güncellendi.

## Unreleased — 2026-10-24 — P10: GÖLGE DENETİMİ (hiçbir şey gölgede kalmasın)

- **Yeni betik: `scripts/golge_denetimi.py`** — ürünün TAMAMINI tek koşuda
  ölçer ve iki kanıt dosyası üretir: `reports/golge_denetimi.json` (makine
  okunur) + `docs/reports/GOLGE_DENETIMI.md` (insan okunur). Rapordaki hiçbir
  sayı elle yazılmaz.
- **Ölçülen 8 boyut:** (1) yetenek defteri + iki senaryo (şalterler kapalı /
  hepsi açık), (2) yetenek → HTTP ucu → MCP aracı → SKILL.md → arayüz zinciri,
  (3) ajan modülü → yürütücü anahtarı → Agent Rack slotu → rota → arayüz,
  (4) backend'deki her uç + kapısı + arayüz referansı, (5) env kapıları ↔
  kodda okunan ↔ `.env.example` üç yönlü fark, (6) giriş noktalarından AST ile
  **erişilemeyen modüller**, (7) sebebe göre **uyanma planı**, (8) depoda durup
  ürüne bağlanmayan gömülü varlıklar.
- **Kritik ayrım ölçüldü:** "şalter kapalı" ile "şalter açık ama bağımlılık/
  motor/uç yok" artık AYRI raporlanır (`gate_disabled` / `dependency_missing` /
  `no_engine` / `no_local_endpoint` / `no_local_models` / `config_missing`).
  Böylece "hepsini açalım" cümlesi, açıldığında gerçekten çalışacak yeteneklerle
  kurulum isteyenleri karıştırmaz.
- **Kilitleyen test:** `tests/unit/test_golge_denetimi.py` — her yetenek bir
  uyanma sınıfı taşımak zorunda; şalterler açıkken hazır olan bir yetenek
  "kurulum gerekli" diye sınıflanamaz; CLI aracı `run_lilith.py` beyanlı giriş
  noktası olduğu için `lilith_growth` yanlışlıkla "ölü kod" damgası yemez.
- **Beyan edilmiş zayıflık:** giriş noktası listesi betiğin içinde açıkça
  yazılıdır (8 adet). Yeni bir CLI eklenip listeye yazılmazsa betik onu ölü kod
  sanar — bu, raporun tek kör noktasıdır ve raporda da böyle yazılıdır.
- **CLI aracı tespiti (§9):** `scripts/golge_denetimi.py` artık `shutil.which`
  + `importlib.util.find_spec` ile ffmpeg, theHarvester, piper, node, npm,
  cargo gibi CLI araçlarının PATH'teki varlığını raporlar. Denetim makinesine
  özeldir; Windows'ta farklı sonuç çıkarabilir.
- **Uyandır betiği (`scripts/uyandir.py`):** kur-önce plan (hazır /
  sadece_kapi / kurulum_gerekli), `--uygula guvenli|hepsi|ENABLE_X,ENABLE_Y`,
  `.env` yedekli yazma, bilinmeyen kapıda gürültülü hata, mevcut satırları ve
  hizalı yorumları korur. `--uygula hepsi` tüm 17 yönetilen kapıyı açar.
- **Windows çalıştırıcılar:** `scripts/calistir_windows.ps1` +
  `scripts/calistir_windows.bat` — `.venv\Scripts\python.exe` ile denetimi
  çalıştırır, eksik paket/CLI kurulum rehberi içerir.
- **REMEDIYASYON kılavuzu (`docs/reports/REMEDIYASYON.md`):** 10 engeli (9 yetenek + LLM motoru) için tek tek gerçek neden, gereken kurulum ve doğrulama komutu. ffmpeg, theHarvester, Instagram şifresi, SearXNG, agent-reach, ses uçları ve LLM API anahtarı / `LIVE_LLM_E2E` gibi sistem-seviye bağımlılıklar ayrıntılı olarak açıklanmıştır.
- **LLM motoru tespiti (§10):** `scripts/golge_denetimi.py` artık `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`, `NINEROUTER_API_KEY` gibi LLM API anahtarlarını, `LIVE_LLM_E2E` / `PINEAL_ROUTER_LIVE` canlı çağrı bayrağını ve `NINEROUTER_BASE_URL` yerel 9Router uç noktasını kontrol eder. `TargetPsycheProfiler` (`PassionMapper`, `FrictionDetector`, `CognitiveProfiler`) ve diğer LLM-güvenli ajanların (`authenticity_auditor`, `depth_analyst`, `human_behavior`, `mirror_truth`, `resonance_synthesizer`) `llm_unavailable` durumu raporlanır. Yerel 9Router (`http://127.0.0.1:20128`) ile `NINEROUTER_API_KEY` + `LIVE_LLM_E2E=1` yeterlidir.
- **requirements-blocked.txt:** 9 kapalı yeteneğin pip-kurulabilir Python bağımlılıkları (openai-whisper, translate-cli, ffmpeg-python). Sistem binary'leri (ffmpeg, piper, theHarvester, agent-reach, SearXNG) burada yok, REMEDIYASYON.md'ye yönlendirme var.

## Unreleased — 2026-10-18 — P9: README yenilemesi + sistemin yeni haritası

- **README baştan yazıldı — "herkesin anlayabileceği" bir dilde** (15 bölüm,
  360 satır): eski ve yeni **her** özellik tek yerde toplandı. Eski sürümün
  ağır metaforları ve teknik tabloları yerine: *sistem ne işe yarar* (2) ·
  *nasıl çalışıyor* (3) · *ekranda ne görürsün* (4) · *7 dalga motoru* (5) ·
  *13 görev ajanı* (6) · *26 yetenek* (7) · *dört güvenlik kilidi* (8) ·
  *nasıl kurulur/çalıştırılır* (9) · *Aspasia'ya neler sorulur* (10) ·
  *68 API ucu* (11) · *P0→P8 yenilikleri* (12) · *ölçülen ↔ DOĞRULANMADI* (13) ·
  *depo haritası* (14) · *test ve kalite kapıları* (15).
  Her iddia **kod yoluyla** doğrulanır; ölçülemeyen hiçbir şey "çalışıyor" yazılmaz.
- **README artık kendi kendini doğrular:** yeni
  `tests/unit/test_readme_claims.py` (10 test) README'deki SAYILARI canlı
  koddan ölçer ve eşleştirir — ajan sayısı (`task_executor.py`), yetenek sayısı
  (`capabilities.registry.bootstrap()`), dalga motoru sayısı (`engines/`),
  API ucu sayısı (`backend.api.app.routes`) ve envanter dosya sayısı
  (`scripts/generate_inventory_page.build_entries()` — haritanın **kendi**
  ölçümü). Kod değişirse README sessizce geride kalamaz; her ajan ve her
  yetenek **adıyla** anılmalıdır.
- **Sistemin yeni haritasına kondu:** `docs/envanter.html` (745 dosya)
  yeniden üretildi; kök `README.md` artık haritada **elle kürasyon** açıklamasıyla
  görünür ("Sistemin ANA KAPISI…"), `backend/services/aspasia_state.py`,
  `scripts/verify_command_loop.py` ve `scripts/revert_verification_p8.py` de
  haritada etiketli olarak yer alır.
- **Revert-doğrulama kalıcılaştırıldı:** P8'in 10 vakası artık depoda
  `scripts/revert_verification_p8.py` (10/10 PASS) ve P9'un 8 vakası
  `scripts/revert_verification_p9.py` (8/8 PASS) — kanıt artık `/tmp`de değil,
  depoda ve tekrarlanabilir.
- **P4 doküman sözleşmesi korundu:** README'nin "ölçülen ↔ DOĞRULANMADI"
  tablosu yeni başlıkla (`## 13 · Durum tablosu: …`) aynı yerde duruyor;
  `scripts/revert_verification_p4.py` işaretçileri yeni belgeye uyarlandı.
- **Ölçüm:** `pytest tests/unit/test_readme_claims.py -q` → **10 passed** ·
  `pytest tests/unit/test_p4_documentation.py` → **9 passed** ·
  `ruff check .` → **All checks passed!** · `npm run check` → **0/0** ·
  revert P8 **10/10** · revert P9 **8/8**.

## Unreleased — 2026-10-18 — P8: "en donanımlı" canlı kontrol paneli

- **Panel yeniden yazıldı (6 blok, 920 satır):**
  `frontend/src/components/LiveControlPanel.svelte` →
  1) AJAN HATTI (kuyruk + anlık ajan) · 2) ANLIK KANAL (**SIRADAKİ AJAN** +
  **NE KAZILIYOR**) · 3) MUHAKEME (karar/güven/model/sorumluluk/çağrı kimlikleri +
  **ÇIKTI `output_summary` satır satır**) · 4) TOPLANAN BİLGİ (**kanıt zinciri
  ajan→kanıt GRUPLU** + kanal yapısı) · 5) ÇAĞRI İZİ (sayfalı) · 6) AJAN DETAYI
  (seçili ajanın tam dökümü). Ölçüm yoksa `YETERSİZ KANIT` + **sebep**;
  örnek/mock veri yok.
- **Filtre + ajan seçimi (P8-C):** metin (`filterText`: ajan/model/via/kaynak/hata
  kodu/URL/uyarı) ve durum (`statusFilter`) filtresi; `selectedAgent` ile ajan
  detayı açma (seçili ajan → canlı ajan → kuyruğun ilk ajanı fallback zinciri).
  Filtre boş sonucu **sebeple** yazılır (sessiz boş kalmaz).
- **Çağrı izi geçmişi sayfalaması (P8-D):** `TelemetryReader.window(offset, limit)`
  + `CallBinder.bind(run_view, offset, limit)` → `GET /api/aspasia/state?
  client_id=…&offset=…&limit=…` → `call_window` (`offset`/`limit`/`total`) ve
  `call_binding` ( **`bound_call_count` (günlükte var mı) / `page_call_count` (bu
  sayfada) / `page_missing_call_ids` (başka sayfada) / `missing_call_ids` (günlükte
  HİÇ yok → gerçek kopukluk + sebep)** ayrımı). Panelde `← DAHA ESKİ` ·
  `DAHA YENİ →` · `CANLIYA DÖN`. Kayıt uydurulmaz — pencere kayar.
- **Yeni doğrulama komutu (P8-B):** `scripts/verify_command_loop.py` — canlı
  `komut → görev → ajan → kanıt → çağrı izi` döngüsünü **gerçek API'ye karşı**
  koşturur, **ham çıktıyı** basar ve dürüstçe hüküm verir: `0` kanıtlandı ·
  `1` döngü kırık (sebeple) · `2` ön koşul sağlanmadı (API'ye ulaşılamadı) ·
  `Ctrl-C` → `DOĞRULANMADI`. WS kanıt zinciri yakalama **isteğe bağlı**
  (`websockets`; prod imajında kurulu, CI'da değil → betik bunu **açıkça** yazar).
- **[API-BÖLME 6] api.py tavanı yükseltilmedi, DÜŞÜRÜLDÜ:** `/api/aspasia/state`
  gövdesi `backend/services/aspasia_state.py` modülüne taşındı
  (`build_state_payload`; bağımlılıklar enjekte edilir, dairesel bağımlılık yok) →
  **5772 → 5760** satır, ratchet tavanı **5760'a düşürüldü**
  (`tests/unit/test_api_monolith_ratchet.py`).
- **Yeni testler:** `tests/unit/test_live_control_panel.py` 17 → **29**
  (+12 P8; backend'de **gerçekten çalıştırılan** sayfalama/bağ testleri, frontend
  kontrat testleri, betiğin **subprocess** ile koştuğu hata-yolu testi) ·
  `tests/unit/test_api_monolith_ratchet.py` 16 → **18**.
  **Revert-doğrulama 10/10 kırmızıya döndü.**
- **Canlı ölçüm (bu sandbox'ta gerçekten koşturuldu):** betik erişilemeyen API'de
  `rc=2` + "ulaşılamadı" sebebi; canlı API'de (uvicorn :8000) komut ucu
  `accepted:false / reason:"intent_unavailable"` döndü (9Router erişilemiyor →
  `fallbacks: RUNTIMEERROR`) ve betik **"DÖNGÜ KIRILDI"** diyerek görev/`task_id`
  **uydurmadı**; WS yakalama gerçek kare biçimiyle doğrulandı (1 snapshot + 1
  result + 2 kanıt zinciri satırı).
- **DOĞRULANMADI:** panelin **görsel** doğrulaması (headless tarayıcı yok) ·
  canlı 9Router niyet çıkarımı ve canlı görevden gelen kanıt zinciri (egress) ·
  `websockets` paketinin CI'da kurulu olması (`requirements.lock`'ta yok).
- **Ölçüm:** `pytest tests -q` → **2840 passed, 8 skipped** (kapsam %92.58) · `ruff check .` → **All checks
  passed!** · `npm run check` → **0/0** · `npm run build` → ✓ (index 180.53 kB) ·
  `audit_regression.py` → **✓ BEKÇİ GEÇTİ** · `backend/api.py` **5760** satır
  (ratchet tavanı 5760 ✓) · envanter **742 dosya**.
- **Rapor:** `docs/reports/P8_CANLI_PANEL_2026-10-18.md`.

## Unreleased — 2026-10-18 — P7: canlı kontrol paneli + Aspasia komut döngüsü

- **Aspasia komuta-kontrol döngüsü omurgası:** canlı arayüz artık
  `POST /api/aspasia/command` ucunu **çağırıyor** (`AtlasPinealCockpit.svelte:729`
  → `:791 tryAspasiaCommand`). `accepted && task_id` → görev başlar (WS akışı
  devralır); red/hata/`task_id` yok → **sahte "emir alındı" üretilmez**, sebep
  loglanır ve sohbet ucuna düşülür. (Böylece `RUNBOOK.md:286`'daki **yalan
  iddia** artık doğru: belge bu davranışı vaat ediyordu, kod yapmıyordu.)
- **Sahte onay yedeği kaldırıldı:** sohbet yanıt gövdesi boşsa UI artık
  `"Emir alındı Mösyö."` yazmıyor; **sebep yazan dürüst** metni gösteriyor.
- **Yeni canlı kontrol paneli** (`frontend/src/components/LiveControlPanel.svelte`,
  yeni — 551 satır): 1) AJAN HATTI (kuyruk + anlık ajan) · 2) ANLIK KANAL
  (hangi modül nerede + canlı ajan **hangi URL'yi kazıyor**) · 3) MUHAKEME
  (karar var mı, güven, gerçek model, sorumluluk, çağrı kimlikleri) ·
  4) TOPLANAN BİLGİ (kanıt akışı) · 5) ÇAĞRI İZİ (`call_id → ajan → model →
  sağlayıcı → süre → maliyet` + bütçe/kota/anomali). `App.svelte:15/:440`
  ile bağlı → **ölü bileşen değil** (`dead_code_audit.py` C5=0). Ölçüm yoksa
  `YETERSİZ KANIT` + **sebep**; örnek/elle veri yok.
- **Çağrı izi ucu:** `GET /api/aspasia/state` artık `calls` (gateway `call_log`)
  ve `call_binding` yayınlıyor. Kaynak TEK (paralel telemetri deposu yok).
- **Çağrı kimliği bağlayıcısı `run.call_ids` şemasına hizalandı:**
  `agent_core/aspasia/interface.py:207 CallBinder` — `run.call_ids` ile
  `call_log` AYNI kimlik uzayını (gateway `call_id`) paylaşır; her çağrı
  satırına `bound_agents` yazılır; pencere dışındaki koşu çağrıları **sayılır**
  ve sebebi yazılır (kopukluk sessizce yutulmaz).
- **Veri düşüren iki yer düzeltildi:** `AgentRun` alanları (`input_summary`,
  `evidence_ids`, `responsibility`, `decision_grade`, `warnings`, `error_code`)
  artık WS'e serileştiriliyor (War Room'un okuduğu `input_summary` **düşüyordu**);
  WS `snapshot_update` artık `channel_status` taşıyor (veri snapshot'ta **zaten
  vardı**, sadece serileştirilmiyordu) → "hangi modül nerede çalışıyor" anlık
  görünür. `_summarize_input` artık `urls`/`url_count` veriyor (profil içeriği
  YOK).
- **Canlı ölçüm (bu sandbox'ta gerçekten koşturuldu):** komut ucu LLM kapalıyken
  `reason:"intent_unavailable"` döndü (görev uydurmadı); niyet çıkarımı
  sahtelenince `accepted:true` + gerçek `task_id` (`op_…`) üretildi ve yaşam
  döngüsü `runs:1` kaydı; 9 ajan gerçekten koştu → `input_summary.urls`,
  `call_ids`, `responsibility.blockers/next_action` dolu; çağrı bağı **6/6**
  (`bound_call_count:6`, `missing_call_ids:[]`); WS `snapshot_update` karesi
  `channel_status` (4 kanal, `not_run` + sebep) ve `runs` alanlarıyla geldi.
- **Yeni test:** `tests/unit/test_live_control_panel.py` (**17 test**).
  **Revert-doğrulama 9/9 kırmızıya döndü** (her düzeltme geri alınınca ilgili
  test kırmızı).
- **[API-BÖLME 5] api.py tavanı yükseltilmedi, DÜŞÜRÜLDÜ:** `main`'e PR #145
  birleşince `api.py` 5840 satıra çıktı (tavan 5805). Kural işletildi: koşu
  kaydı (AgentRun) serileştiricisi `backend/services/run_entries.py` modülüne
  taşındı (`_run_display_fields` + `_serialize_run_entry`; dış sözleşme
  `backend.api` üzerinden yeniden ihraç) → **5772** satır, ratchet tavanı
  **5772'ye düşürüldü** (gerekçe: `docs/reports/API_MONOLITH_SPLIT_PLAN.md` §2.5).
- **Ölçüm:** `pytest tests -q` → **2826 passed, 8 skipped** · `ruff check .` →
  **All checks passed!** · `npm run check` → **0/0** · `npm run build` → ✓ ·
  `dead_code_audit.py` → **0/0/0/0/0/0** · `audit_regression.py` → **✓ BEKÇİ
  GEÇTİ** · `backend/api.py` **5772** satır (ratchet tavanı 5772 ✓).
- **Rapor:** `docs/reports/CANLI_KONTROL_PANELI_2026-10-18.md`.

## Unreleased — 2026-10-18 — P6: ölü kod / "çalışır gibi yapan" tespiti + düzeltmesi

- **Yeni dedektör (gece bekçisi):** `scripts/dead_code_audit.py` — beş AST tabanlı
  denetim: **C1** hiç import edilmemiş modül · **C1b** yalnız testlerden import
  edilen modül · **C2** kendi gövdesi dışında referanssız ≥12 satırlık fonksiyon ·
  **C3** kayıtlı ama çağrılmayan ajan · **C4** kayıtlı ama **düşürülemeyen**
  yetenek · **C5** giriş noktalarından **ulaşılamayan** frontend dosyası.
  CI'ya adım olarak eklendi (`ci.yml` → "Dead code guard"): bulgu varsa **exit 1**.
- **Ölü P0 kopyası silindi:** `DeepScanResult.summary_row`
  (`agent_core/services/profile_deep_scan.py:266`, 26 satır) hiç çağrılmıyordu;
  canlı karşılığı `deep_profile_resolver._summary_row()` (P1'de değiştirilmiş).
- **12 ölü frontend bileşeni silindi (4779 satır):** `UnifiedCompactPanel` (1990),
  `CockpitEntry` (685), `PinealEye` (440), `LcdLogin` (501), `OrganikIrisCanvas` (228),
  `irisRenderer.ts` (251) ve `diesel/*` + `PillarFeed` — PR #143'te yenilen
  arayüzde **hiç import edilmiyordu** (ekranda asla görünmüyordu).
  `svelte-check` 0/0 + `vite build` ✓ + paket hash'i **değişmedi** (kod zaten
  pakette değildi).
- **En kritik bulgu — testler de "çalışır gibi"ydi:** **6 test dosyası** ölü paneli
  koruyordu (yeşil test, üretimde hiçbir şey garantisi yok). Hepsi **canlı yüzeye**
  bağlandı: `test_ui_honesty_contract.py`, `test_frontend_agent_model_contract.py`,
  `test_wiring_frontend.py`, `test_routing_shadows.py`, `test_aspasia_chief_layer.py`,
  `test_p1_profile_routing.py`, `tests/e2e/test_cross_stack_runtime.py`.
- **`generate_routing_shadows.py`:** Svelte hedefi (ölü panel) **opsiyonel** hâle
  geldi — dosya yoksa üretici çökmez, RUNBOOK gölgesi (canlı) üretilmeye devam eder.
- **AJAN KATMANI ÖLÇÜMÜ (kullanıcının sorusu):** `agent_core/agents/` içinde
  **ölü ajan dosyası YOK** — 13 ajanın 13'ü de kayıtlı ve çağrılabilir
  (10'u router üzerinden dinamik, 3'ü doğrudan). Kayıt defterindeki **26
  yeteneğin 26'sı** da düşürülebilir. Kanıt: `scripts/dead_code_audit.py` → C3=0, C4=0.
- **Yeni test:** `tests/unit/test_dead_code_audit.py` (**11 test**) — durumu kilitler
  ve **revert-doğrulaması** içerir (geçici ölü modül/bileşen geri konunca
  dedektör kırmızıya döner; silinen 12 bileşen geri gelirse test kırmızı).
- **Ölçüm:** `pytest tests -q` → **2798 passed, 6 skipped** · `ruff check .` →
  **All checks passed!** · `audit_regression.py` → **✓ BEKÇİ GEÇTİ** ·
  `dead_code_audit.py` → **modül=0 test-only=0 fonksiyon=0 ajan=0 yetenek=0
  frontend=0** · `npm run check` → 0/0 · `npm run build` → ✓ · envanter **742 → 732**
  dosya.
- ~~**Kullanıcı kararına bırakılan iki ürün boşluğu**~~ → **P7'de KAPANDI**:
  canlı arayüz artık `/api/aspasia/command` ucunu çağırıyor ve çağrı kimliği
  bağlayıcısı `run.call_ids` üzerinden kuruluyor
  (`docs/reports/CANLI_KONTROL_PANELI_2026-10-18.md`).
- **Rapor:** `docs/reports/OLU_KOD_DENETIMI_2026-10-18.md`.

## Unreleased — 2026-10-18 — P5: Faz 2 kapanış denetimi (18 bulgunun kilidi)

- **Yeni düzeltme yok:** Denetimin (2026-10-16) **18** bulgusunun tamamı P0→P4'te
  kapatılmıştı ve **bugün de** kapalı — her biri güncel kodda dosya:satır kanıtıyla
  yeniden doğrulandı (`docs/reports/DUZELTME_FAZ2_KAPANIS_2026-10-18.md`).
- **Yeni teslim — bulgu kilidi:** `tests/unit/test_p5_closing_audit.py` (**17 test**).
  Her test bir **kod değişmezi** korur: 1 kopuk kablo · 2 snippet≠gönderi ·
  3/3b socid omurgada · 4/4b maigret+holehe omurgada (reddedilen tarama mühürlü) ·
  5b X sensörü boş havuzda `no_session_pool` · 6 Lilith CLI-only + ana hat gateway'i ·
  7 çapraz profil deterministik (ağırlık toplamı 1.0, "kapsam") · 8/9/10 kapılar dürüst ·
  11 UI'da "profil bağlandı" yok · 12/12b model matrisi + M-1 · 14/B-3 telemetri sebebi ·
  B-4 `accounts.db` depo kökünü kirletmiyor.
- **Ölçüm (PR #143 sonrası, `main` @ `7212657`):** `pytest tests -q` → **2765 passed,
  6 skipped** · `ruff check .` → **All checks passed!** · `audit_regression.py` →
  **✓ BEKÇİ GEÇTİ** · revert-doğrulama **P0 7/7 · P1 6/6 · P2 3/3 · P3 4/4 · P4 5/5 = 25/25**.
- **Kapı tablosu ölçümü (mock'suz):** kasa kilitliyken 26/26 yetenek
  `policy_allowed=False · vault_locked`; kasa açıkken 22 `gate_disabled` + 4 izinli →
  **"kapalı"nın sebebi kaybolmuyor**.
- **CI'da ölçülen fiyat salınımı:** PR #144'ün ilk `backend` koşusu **fiyat drift
  bekçisi** yüzünden kırıldı (`deepseek-v4-pro` canlı $0.2088/$0.4176 — ölçülmüş
  durum değil). Bekçi doğru davrandı; yeni okuma **ölçüldüğü** için
  `OBSERVED_OPENROUTER_STATES` kümesine koşu kimliğiyle eklendi
  (`39081581447`). Bilinmeyen fiyat hâlâ `FAIL` eder.
- **Ortam notu:** platform çalışma ağacını sıfırladı (`.venv`/`node_modules` silindi) →
  venv yeniden kuruldu (`ruff 0.17.1` doğrulandı).

## Unreleased — 2026-10-16 — P4: dokümantasyon = kod (ölçülen ↔ DOĞRULANMADI)

- **Denetim tespiti güncellendi:** "holehe ana hattan erişilemez" tespiti **P1
  kablo düzeltmesiyle geçersizleşti**. Ölçüm (mock'suz prob): biyografideki
  e-posta → `connected_emails` dolu → `sensor.identity.holehe` çağrılıyor →
  kasa kilitliyken `policy:vault_locked` ile **dürüstçe** duruyor. Canlı tarama
  **DOĞRULANMADI** (egress kapalı).
- **Kod düzeltmesi (1 satır):** reddedilen holehe taraması artık **mühürlü
  kayda** bağlanıyor (maigret ile simetri). Öncesinde profil yalnız
  `email_scan.reason` taşıyordu; reddedilen tarama zincirde iz bırakmıyordu.
  Reddedilen tarama kanıt **uydurmuyor** (giriş sayısı 0).
- **README (md.13):** "ölçülen çalışma ↔ DOĞRULANMADI" durum tablosu eklendi —
  11 ölçülebilir satır, 9 **sebebiyle** DOĞRULANMADI satırı.
- **README_TECHNICAL (md.14):** OSINT bölümüne holehe'nin ölçülmüş durumu +
  kapı listesi; Lilith başlığı **CLI-ONLY** olarak işaretlendi.
- **RUNBOOK (md.15):** M-3 (9Router kasa anahtarında **`sk-pineal` önek şartı**)
  ve M-1 (9Router kipinde **`dialogue_manager` kanonik zinciri yok** → bulut
  model-id'lerine düşer) notları eklendi.
- **Doğrulanan (düzeltme yok) README iddiaları:** 12 `beacon-*` servisi ✓ ·
  13 görev ajanı ✓ · `localhost:8000` ✓ · tüm dosya yolu referansları ✓.
- **Test:** 13 yeni test (12 doküman-kod kilidi + 1 kanıt) · **5/5
  revert-doğrulama PASS** (`scripts/revert_verification_p4.py`).
- **Ölçüm:** `pytest tests -q` → **2753 passed, 6 skipped** · `ruff check .` →
  **All checks passed!** · `audit_regression.py` → **✓ BEKÇİ GEÇTİ**.

## Unreleased — 2026-10-16 — P3: Lilith kararı (CLI-only) + ana hat kapıları (M-2)

- **Bulgu (M-2):** Lilith CLI kendi `httpx` adaptörünü kullanıyordu
  (`lilith_growth.py:254`), ana hattın `LLMGateway`'ini **bypass** ediyordu:
  `NINEROUTER_*` taşıması yok, canlı çağrı kapısı yok, ölçülen maliyet
  ana hattın spend sayacına **yazılmıyordu**.
- **Bulgu (doküman):** `README_TECHNICAL.md:161` "ham profil metni prompt
  bağlamına doğrudan eklenmez" diyordu; kod (`lilith_growth.py:586-593`) hedef
  biyografiyi ve ilk 10 gönderiyi **düz metin olarak ekliyordu** → iddia yanlıştı.
  `README.md:183` de dosyayı `scripts/run_lilith.py` diye gösteriyordu; dosya
  **depo kökünde**.
- **Karar:** Lilith **CLI-only** kalır (çıktısı *kanıt* değil *üretim*; kanıt
  zincirine karışmamalı) — ancak çağrı yolu **ana hattın `LLMGateway`'ine**
  bağlandı: taşıma sırası `NINEROUTER_* > PINEAL_LLM_* > OPENROUTER_*`, canlı
  kapı (`LIVE_LLM_E2E=1` / `PINEAL_ROUTER_LIVE=1`), bütçe/spend sayacı ve
  çağrı kaydı Lilith için de geçerli. Anahtar yoksa anahtar gerektirmeyen
  `FreeTextGateway` kullanılır.
- **Dürüstlük:** ana hattın kapısı reddederse CLI "başarılı" diye sunmaz —
  `stderr`'e `[LILITH] ÇALIŞMADI: <hüküm>` yazar, **çıkış kodu 2** ile çıkar.
- **Doküman:** README + README_TECHNICAL kararı, gerekçeyi ve kapı kurallarını
  yazıyor; çelişen iddia ve yanlış yol düzeltildi.
- **Test:** 10 yeni sözleşme testi (`tests/unit/test_p3_lilith_cli.py`); Lilith
  gateway testi yeni sözleşmeye güncellendi; **4/4 revert-doğrulama PASS**
  (`scripts/revert_verification_p3.py`).
- **Ölçüm:** `pytest tests -q` → **2740 passed, 6 skipped** · `ruff check .` →
  **All checks passed!** · `audit_regression.py` → **✓ BEKÇİ GEÇTİ**.

## Unreleased — 2026-10-16 — Canlı fiyat: üçüncü ölçüm + salınım dayanıklı bekçi

- **Üçüncü ölçüm:** canlı katalog `z-ai/glm-5.2` için çıktı $7.00 → **$9.00/1M**
  okundu (girdi $0.037). İki günde dört ayrı fiyat ölçüldü → teşhis: ölçümün
  kendisi değil, **tek pinli bekçinin tasarımı** sorunluydu (katalog adımı
  art arda kırmızı; her seferinde yeni pin yazmak gerekti).
- **Düzeltme (kapı zayıflatılmadan):** `scripts/verify_openrouter_catalog.py`
  → `OBSERVED_OPENROUTER_STATES` (her model için **ölçülmüş** fiyat durumları,
  her biri CI koşu kimliğiyle kayıtlı). Canlı fiyat bilinen bir durum ise
  `PASS` + hangi durumun okunduğu `WARNING` olarak yazılır; **bilinmeyen yeni
  fiyat yine `FAIL:`** eder. Girdi ve çıktı AYRI ayrı eşleşemez.
- **Hizalama (ölçümle):** pin `(0.037, 9.0)` · `config/provider_catalog.json`
  `0.037/9.0` · `llm_gateway.MODEL_PRICING` `{"in": 0.037, "out": 9.0}`.
- **Test:** 5 yeni sözleşme testi (durum kümesi pini içerir · durumlar pozitif ·
  bilinen durum geçer · bilinmeyen durum FAIL · karışık eşleşme geçmez).
- **Kapsam sınırı:** harcama sayacı TEK değer taşır (son ölçülen durum);
  canlı fiyatın periyodik tabloya alınması ayrı bir iş kalemi olarak açık.

## Unreleased — 2026-10-16 — P2: çapraz profilleme deterministik ve dürüst

- **Bulgu:** denetimde çapraz profilleme kodu **yoktu**; PR #138 ile `main`'e gelen
  uygulama üç gerçek kusur taşıyordu: (a) biyografideki **alt dize** eşleşmesi
  yanlış pozitif üretiyordu (en güçlü sinyalle!), (b) socid'in `user_id` alanı
  **kullanıcı adı gibi** eşleştiriliyordu (rastgele sayı çakışması), (c) skor
  "olasılık" gibi sunuluyordu ve `EvidenceItem.confidence` alanına yazılıyordu
  (alan sözleşmesi ihlali: "source scores must remain in source_metrics").
- **Düzeltme:** `agent_core/services/cross_profiler.py` yeniden yazıldı.
  Sinyaller: `self_declared_link` (birebir bağlantı) · `exact_handle` ·
  `normalized_handle` · `shared_platform_id` (socid ortak kimlik). Aynı platform
  eşleşmesi, jenerik kullanıcı adları ve kısa adlar eşleşme üretmez.
- **Skor artık "kapsam":** `coverage = Σ(yanan sinyallerin belgelenmiş
  ağırlıkları)`; kanıtta `confidence=None`, `source_metrics.coverage_label="kapsam"`,
  `scope.confidence_label="kapsam"`, metinde yüzde dili yok.
- **UI:** profil kartında "ÇAPRAZ PROFİL (çıkarım · kapsam)" listesi.
- **Test:** 13 yeni P2 sözleşme testi · revert-doğrulama **3/3** · tam koşu
  `2730 passed, 6 skipped` · ruff temiz · svelte-check 0 hata.
  Rapor: `docs/reports/DUZELTME_FAZ2_P2_2026-10-16.md`.

## Unreleased — 2026-10-16 — P1: bulunan profiller artık gerçekten taranıyor (konsolide)

- **Kopuk kablo kapatıldı (Bulgu 1):** `detected_urls` → `agent_core/services/profile_router.py`
  (saf URL→yetenek sınıflandırması) → `agent_core/services/profile_deep_scan.py`
  (tek geçit: `CapabilityRunner`) → kanal durumu + kanıt + kazanılan alan.
  Instagram → `sensor.ig.instagrapi`, X/Twitter → `sensor.x.twscrape`,
  LinkedIn/Facebook → `extractor.identity.socid`; diğer profil adresleri genel
  kimlik çıkarıcıya (`socid`) gider. Profil OLMAYAN adres (gönderi/etiket/giriş/
  rezerv yol) yola bağlanmaz; sebebiyle bildirilir.
- **Konsolidasyon (main'de paralel bir P1 vardı):** PR #138 `main`'e merge
  edilmişti (tek squash commit `d83c67b` → "unrelated histories"). İki ayrı
  uygulama bırakılmadı: sınıflandırma `profile_router`'da TEK,
  koşum `profile_deep_scan`'de TEK, giriş noktası
  `deep_profile_resolver.resolve_deep_profiles` (üçlü sözleşmesi korundu),
  **koşum yeri görev yürütücüsü** (API + CLI). PR #138'in P2 çapraz profillemesi
  değiştirilmedi; kanıt zincirine `extra_items` ile bağlandı.
- **Gerçek kusur düzeltildi:** API katmanı `payload["policy"]` içine
  `rate_ok` yazmıyordu → hız kapısı "bilinmiyor" diye RET ediyor, sensörler
  hiç koşamıyordu. Artık `rate_ok=True` taşınıyor (kasa/çocuk kilidi/`ENABLE_*`
  bayrakları **dokunulmadan** aynı yerde).
- **`socid` ölü kod değil (Bulgu 3):** yetenek artık gerçekten çağrılıyor; ölçüldü —
  kasa kilitliyken `policy:vault_locked`, kapı kapalıyken `policy:gate_disabled`,
  ağ yoksa `extract_unavailable:network_error`; hiçbir durumda kanıt uydurmuyor.
  Ürettiği kanıt `forensic_evidence` / `evidence_timeline` zincirine giriyor.
- **Dürüstlük korundu:** kapalı kapı `not_run` + makine-okunur sebep; snippet'a
  sessiz düşüş yok; **bulunan profilin gönderileri hedefin `posts` alanına
  yazılmaz** (kimlik karıştırması) — `scanned_urls`/`scanned_profiles` altında
  ayrı durur.
- **API-BÖLME 4:** public-web araştırma gövdesi `backend/services/web_research.py`
  modülüne taşındı; `backend/api.py` 5908 → **5758 satır**; tavan **düşürüldü**.
  Dış sözleşme (adlar, yollar, yanıt anahtarları) değişmedi.
- **Ölçüm:** `2707 passed, 6 skipped` (0 failed) · P1 sözleşmeleri 37 + PR #138
  sözleşmeleri 15 = **52 passed** · ruff `All checks passed!` · svelte-check
  0 hata · revert-doğrulama **6/6** · envanter/audit/routing/skills taze.
  Rapor: `docs/reports/DUZELTME_FAZ2_P1_2026-10-16.md`.
- **DOĞRULANMADI:** canlı X/IG kazıma, canlı socid çıkarımı ve canlı
  arama→derin tarama zinciri (bu ortamda dış ağ erişimi yok; sebepleri raporda).


## Unreleased — 2026-10-16 — Canlı fiyat hizalaması: CI'ın üç kez birebir ölçtüğü değer

- **Ölçüm (üç bağımsız CI koşusu, birebir aynı):**
  [38833598719](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38833598719)
  (Faz 1 denetim commit'i — katalog kodu YOK),
  [38840573018](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38840573018)
  (Faz 2 · P0) ve
  [38843226709](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38843226709)
  (`main`, PR #135 birleşimi) → `GET https://openrouter.ai/api/v1/models` yanıtında
  `deepseek/deepseek-v4-pro` için **$0.95526/$1.91052**, `z-ai/glm-5.2` için
  **$0.62/$2.42** per 1M okundu. Üç koşuda da dört `FAIL:` satırı birebir aynıydı.
- **Hizalandı (tahminle değil, ölçümle):** `scripts/verify_openrouter_catalog.py`
  pinleri, `config/provider_catalog.json` (`openrouter` bölümü) ve
  `agent_core/services/llm_gateway.py` `MODEL_PRICING` (harcama sayacı) üçü birden
  ölçülen değere alındı. `deepseek-v4-pro` girdi 2,76× YÜKSELDİ ($0.346434 → $0.95526);
  `glm-5.2` girdi 16,8× yükseldi ($0.037 → $0.62), çıktı 2,9× düştü ($7.00 → $2.42) —
  eski sayaç her iki yönde de yanlış sayıyordu.
- **Kapsam notu:** bu düzeltme P0 "dürüst durum" değişikliğinin **devamı değil**,
  ayrı bir canlı-veri hizalamasıdır (PR #135 birleşikti; katalog adımı o PR'da da
  kırmızıydı ve PR'ın diff'i fiyat dosyalarına hiç dokunmuyordu).
- **Kanıt sınırı:** ölçüm CI'ın canlı `/models` çağrısından gelir; bu ortamdan
  `openrouter.ai` erişilemediği için canlı katalog **yerelde yeniden okunamadı**.
  Fiyat snapshot'ı oynaktır; bir sonraki koşu yeni bir salınım ölçebilir.

## Unreleased — 2026-10-15 — Geniş kaynak/test sözleşmesi denetimi

- Güven skorları: ortak `normalize_confidence` sözleşmesi yalnız sonlu `[0,1]`
  sayıları kabul eder; bool, aralık dışı ve bozuk değerler kırpılmaz.
  Kanıt yokluğu, gerçek ölçüm ve modelden gelen iddia ayrı tutulur.
- Ajanlar/motorlar/araçlar: upstream bulgular prompt'a doğrulama kökeniyle
  taşınır; Shadow ölçülmemiş depth/trade sinyallerinde fail-closed kalır.
  X profil verisi `posts`/`post_times` hizasını korur; takipçi alias'ları
  açık `0` ölçümünü koruyup eksik değerde fallback yapar. Sensör, arama,
  crawl, URL güvenliği, UI oturumu ve diyalog saklama sözleşmeleri için
  deterministik testler eklendi/güncellendi.
- Sağlayıcı/yürütme: `docs/PROVIDER_EXECUTION_BOUNDARIES.md` katalog,
  yapılandırma ve yürütmeyi ayırır. 27 katalog girdisinin tamamı
  `catalog_only`; runtime yalnız `openai_chat` + `api_key`/`local` yolunu
  yürütür. Normal tool çağrıları taşınır ve yanıtı döner, fakat Pineal tool'u
  çalıştırmaz; Fusion/Pipeline/Context Relay tool kabul etmez. JSON/audio
  route kapıları request şeklinden türetilir. SDK iç tekrarları kapalıdır;
  gateway sınıflandırılmamış ValueError'ı yeniden ücretli çağrıya çevirmeden
  ve rezervi koruyarak sonuçlandırır.
- Ses: `speak()` eski kesinti izini temizler; STT ham sesi/Whisper yan
  dosyasını işlem sonunda siler ve yalnız SHA-256 referansı tutar. TTS cache
  TTL/boyut sınırı, crash artığı temizliği ve yalnız tamamlanmış WAV sunan
  ses rotası tanımlı. Speech API `backend/routes/speech.py` ve audio route
  `backend/routes/speech_audio.py` modüllerindedir; `backend/api.py` 5.874
  satıra düşerek 5.916 satırlık ratchet sınırının altındadır.
- Canlı fiyat sapması: PR CI [38787820334](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38787820334)
  `GET /api/v1/models` yanıtında `deepseek-v4-pro` için $0.395328/$0.790656,
  `glm-5.2` için $0.65/$10.00 per 1M ölçtü. Sonraki live-check run'ları
  [38789947274](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38789947274),
  [38794722007](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38794722007),
  [38821301808](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38821301808)
  ve [38822647324](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38822647324)
  deepseek fiyatını $0.392022/$0.784044, $0.386976/$0.773952, $0.348174/$0.696348 ve son canlı okumada $0.346434/$0.692868;
  glm-5.2'yi $0.037/$7.00 per 1M ölçtü.
  Gateway, katalog ve verifier son canlı ölçüme hizalandı. Bu kısa aralıklı fark,
  fiyat snapshot'ının oynaklığını gösterir; katalog sorgusu inference/hesap
  erişimini veya sonraki fiyat kararlılığını kanıtlamaz.
- **Doğrulama:** Python **2.626 geçti, 6 atlandı, 0 başarısız**; frontend
  `svelte-check` 0 hata/uyarı ve Vite production build başarılı. Envanter,
  skill paketi ve audit raporu tazelik testleri ile `git diff --check` geçti.
  Audit regresyon özeti: 20 kapalı, 1 kapalı-tasarım, 0 açık, 3 doğrulanamaz.
- **Kanıt sınırı:** kaynak ve mock/yerel testler canlı çalışma kanıtı değildir.
  Canlı LLM inference, X, SearXNG/uzak crawl, Piper/Whisper ve tarayıcıda ses
  oynatma bu turda çalıştırılmadı; CI'nin OpenRouter `/models` sorgusu yalnızca
  katalog/fiyat kanıtıdır. Bu sandbox'ta `cargo`/`rustc` yok; buna karşılık PR
  CI [38789102103](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38789102103)
  `cargo check` ve `cargo test` adımlarını geçti. Makine audit raporu üç eski
  maddeyi hâlâ muhafazakâr biçimde “doğrulanamaz” sınıflandırır; özellikle
  E-GÖZ3-8'in gerçek Redis/dosya sistemi/ağ dayanıklılığı bu CI ile ölçülmedi.

## Unreleased — 2026-10-15 — Fiyat doğrulaması: kapsam, son ölçüm ve açıklar

- OpenRouter katalog bölümündeki **9 fiyatlı modelin tamamı** pinli. Önceki
  5 modele solar-pro4, ling-3.0-flash, glm-5.2 ve grok-4.6 eklendi.
- Canlı kanıt: CI [38660006254](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38660006254)
  deepseek-v4-pro **$0.95526/$1.91052**, solar-pro4 **$0.09/$0.36**,
  glm-5.2 **$0.04/$7.00** okudu. CI
  [38662205946](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38662205946)
  GLM çıktısını **$4.40/1M** okudu; ardından CI
  [38664381599](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38664381599)
  girdiyi **$0.037/1M** okudu; ardından iki koşu
  [38665669314](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38665669314)
  ve [38665674379](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38665674379)
  çıktıyı yeniden **$7/1M** okudu; son kayıt **$0.037/$7.00**.
  Statik tablo, ölçümler arasındaki fiyat değişimini gerçek zamanlı izlemiyor;
  her çağrının gerçek faturasıyla eşleştiği bu bekçiyle kanıtlanamaz.
  Pin, OpenRouter katalog kaydı ve gateway harcama tablosu hizalandı.
  Bu ölçümler fiyat farklılığını kanıtlar; kampanyanın bittiğini veya fiyatın
  neden değiştiğini tek başına kanıtlamaz. Önceki açıklamalardaki nedensellik
  iddiaları bu nedenle kesin hüküm değildir.
- Hata mesajında token başına API değeri ile /1M değeri karıştırılıyordu:
  artık iki taraf da **$/1M** gösterilir; karşılaştırma hesabı değişmedi.
- Maliyet/atomik rezervasyon testlerindeki gömülü solar-pro4 fiyatları
  `MODEL_PRICING`'ten türetilir; mekanizma testi fiyat kopyası taşımaz.
- Yeni `catalog-drift.yml`: her gün **03:17 UTC / 06:17 İstanbul** ve elle
  tetikleme. Anahtar yokluğu ve erişim kesintisi bu workflow'da başarısızdır;
  kesinti "fiyat kayması" diye sunulmaz. Zamanlama main'e birleşince etkinleşir.
  Shell davranışı başarı/anahtar yok/kesinti/kayma/beklenmeyen hata ile sınandı.
  PR #130 birleşti (`5547cd2`). Elle tetikleme 403 (integration yetkisi yok)
  döndü; aynı job artık fiyat dosyası değişikliklerinde push ile de çalışır.
  Gecelik tetiklemenin gelecekteki sonucu ve elle başlatma yetkisi kanıtlanmadı.
- Gerçek bekçi jobu [38665260977](https://github.com/AppleCurse/pineal-epifiz/actions/runs/38665260977)
  push ile çalıştı ve canlı 9-pin karşılaştırması geçti; SKIP/UNVERIFIED yeşil
  dönemez. Bu sonuç yalnız o koşudaki OR fiyat eşleşmesini kanıtlar.
- **Açık:** `openai/gpt-5.6-luna` ve `openai/gpt-oss-120b` ücretli legacy
  muhasebesinde var, OR katalog/pin kapsamı dışında. İsimleri kilit testiyle
  sabitlendi; canlı fiyatları doğrulanmış değildir.
- **Açık:** Nous kanal fiyatları bu turda canlı doğrulanmadı. Sonnet-5
  $1.60/$8.00 ve solar-pro4 $0.03/$0.12 tutuldu; OR fiyatı bu kanala kanıt
  değildir. İndirimin hâlen geçerli olduğu da bu ölçümle kanıtlanmaz.
- **Açık:** fiyat kopyaları hâlâ elle senkron. Tutarlılık testleri var ama tek
  kaynaktan türetme yapılmadı. Bu çalışma tüm yeteneklerin çalıştığının kanıtı
  değildir; kalan yetenek/ortam engelleri raporun §2 bölümünde duruyor.

## Unreleased — 2026-10-14 — Katalog bekçisinin yakaladığı GERÇEK fiyat kayması

Bekçi kırmızıyı hak ediyordu: düşüşün sebebi kesinti değil, **gerçek fiyat
değişimi**. Teşhis mekanizması kurulur kurulmaz sebep makine-okunur hâle geldi:

```
FAIL: openai/gpt-5.6-sol-pro: live input price 4e-06 != 2.0/1M
FAIL: openai/gpt-5.6-sol-pro: live output price 2e-05 != 10.0/1M
```

- **Ölçüm:** aynı ağaçta 18:2x koşusu GEÇTİ (SKIP uyarısı yok → canlı kontrol
  gerçekten koştu ve eşleşti), 19:13 (main) ve 19:5x (dal) koşuları $4/$20
  okudu. Yani fiyat o aralıkta gerçekten değişti; deponun pinlediği $2/$10
  promosyon dönemine aitti (depoda bu desenin kaydı zaten var: "archived
  $2/$10 promo").
- **Etki:** aynı fiyat BEŞ yerde kopyalıydı (pin · `config/provider_catalog.json`
  · `LLMGateway.MODEL_PRICING` · `ROUTES[<id>@openrouter]` · karar matrisi
  testi) ve aralarında tutarlılık kilidi YOKTU. Harcama sayacı `MODEL_PRICING`'e
  baktığı için, tablo güncellenmeden kalsaydı spend cap gerçek maliyeti **yarı
  yarıya** sayardı.
- **Onarım:** beş kopyanın tamamı canlı doğrulanan değere ($4/$20) hizalandı +
  `test_pinned_prices_agree_in_every_copy` (kopyalar ayrışırsa kırmızı) ve
  `test_pinned_live_coverage_includes_the_spend_cap_models` (kapsam sessizce
  daraltılamaz) kilitleri eklendi.
- **Kapsam genişletilince İKİ sapma daha çıktı:** `deepseek/deepseek-v4-flash`
  (TIER_2 varsayılanı) depoda $0.09/$0.18 iken canlıda **$0.091/$0.182** (%1,1
  eksik sayım); `deepseek/deepseek-v4-pro` $0.4679/$0.9358 iken **$0.386976/$0.773952**
  (%17,3 fazla sayım). İkisi de pin + katalog + harcama tablosunda düzeltildi.
  `anthropic/claude-sonnet-5` canlıda $2/$10 ile EŞLEŞTİ — depo değeri doğruydu
  ve önden değiştirilmedi (ölçüm şartı).
- **Kapsam genişletildi (inanç → doğrulama):** `deepseek/deepseek-v4-flash`
  (TIER_2 varsayılanı), `deepseek/deepseek-v4-pro` ve `anthropic/claude-sonnet-5`
  harcama tablosunda fiyatlıydı ama hiç canlı kontrol edilmiyordu; artık pinli
  ve her CI koşusunda canlı katalogla karşılaştırılıyor. Bayat kopya da
  düzeltildi: `openrouter/deepseek/deepseek-v4-flash` katalogda $0.0679/$0.168
  kalmıştı, gateway 2026-09-08'de $0.09/$0.18'e düzeltmişti.
- **AÇIK KALAN (doğrulanamaz burada):** `ROUTES[anthropic/claude-sonnet-5@nous-research]`
  etkin fiyatı (1.60/8.00) $2/$10 promosuna göre hesaplanmıştı; promo bitti.
  Nous kanalının kendi fiyat listesi olmadan güncellenemez — OpenRouter
  kataloğu Nous'un kanıtı DEĞİLDİR (deponun kendi kuralı). Operatör teyidi
  gerekir; sayılar raporda açık kalem olarak yazılı.
- Sağlamlık: canlı kontrol artık 5 modeli doğrular; sahte test gövdesi pinlerden
  TÜRETİLİR (kapsam büyüyünce yanlış kırmızı üretmez).

## Unreleased — 2026-10-14 — Merge sonrası main kırmızısı: katalog adımı kör kaldı

Kök neden ve onarım — "testler geçti" demek "iş bitti" değil, üçüncü kanıt:

- **Olay:** PR #128 merge edildi; PR koşusunda backend yeşildi, merge sonrası
  `main` koşusunda **adım 7–10 geçti, adım 11 ("Verify provider catalog
  contract") düştü**. Aynı ağaç (`7f2c634…`), aynı adımlar, 15 dakika arayla
  farklı sonuç → sebep kod değil dış bağımlılık. Ama sebep **hiçbir yerde
  okunamadı**.
- **Körlük (gerçek kusur 1):** betik hata satırlarını **stderr**'e yazıyordu
  (`print(..., file=sys.stderr)`), CI adımı ise yalnız **stdout**'u yakalıyordu
  (`OUT="$(python …)"`). Üstelik Actions logları Azure blob'da ve bu ortamdan
  okunamıyor → "exit 1" dışında hiçbir iz yoktu. Düzeltme: adım `2>&1` ile
  birleşik yakalar ve kırılma SEBEBİNİ `::error title=catalog-contract`
  annotation'ı olarak yayınlar (denetim adımındaki desenin aynısı).
- **Yanlış alarm (gerçek kusur 2):** dış servis kesintisi (ağ/5xx/429) bizim
  kataloğumuz hakkında hiçbir şey söylemez, ama adım onu "FAIL" sayıp main'i
  kırmızıya boyuyordu. Artık üç hüküm ayrı: `FAIL:` (canlı katalog okundu ve
  pinlerle çelişiyor → exit 1) · `UNVERIFIED:` (ulaşılamadı → doğrulama
  YAPILMADI, exit 0 + yüksek sesli `::warning`; asla "doğrulandı" denmez) ·
  `SKIP:` (anahtar yok). Ayrıca tek DNS sarsıntısı için sınırlı yeniden deneme
  (3 deneme, artan bekleme).
- **Testsiz bekçi (gerçek kusur 3):** bu betiğin **hiç testi yoktu** — yalnız
  CI'da koşuyordu, kırılınca yerelde kimse görmedi. Yeni kilit:
  `tests/unit/test_openrouter_catalog_contract.py` (13 test): yerel kontrat
  ısırıyor mu (fiyat kayması / model düşmesi / `:free` rotası $0'dan farklı /
  yasaklı ölü kayıt), üç hüküm ayrı mı, geçici arıza yeniden deneniyor mu,
  CI adımı sebebi yayınlıyor mu. Mutasyonla doğrulandı: eski davranış geri
  konunca 3 test + workflow testi kırmızı oldu.
- **Kalan zayıflık (açıkça):** canlı çapraz kontrol anahtara ve dış servise
  bağlıdır; kesintide katalog kayması TESPİT EDİLEMEZ — "doğrulanamadı" bunu
  gizlemez ama kapatmaz. Kalıcı çözüm canlı katalogun CI dışında düzenli
  toplanıp commit edilmesidir (depo dışı artefakt); bu turda yapılmadı.
- Envanter: o tarihteki tüm dosya evreni ölçümü yeni test dosyasıyla 234 → **235 test modülü** oldu
  (CHANGELOG deyimi ve `docs/envanter.html` o sürüm için güncellendi).

## Unreleased — 2026-10-14 — Kalan eksikler turu: yetenekler gerçekten koşturuldu

Mutlak liste: `docs/reports/KALAN_EKSIKLER_2026-10-14.md` (kapananlar +
KAPANMAYAN 9 yetenek + 2 kanıt kalemi; her satır ölçümle).

### 1 · Kapatılan gerçek kusurlar (kod)
- `extractor.web.trafilatura`: indirme tavanı (`DOWNLOAD_TIMEOUT`) yeteneğin
  KENDİ bütçesiyle yarışıyordu → yavaş sayfada "timeout" dönüyordu (ölçüm:
  indirme 6,5 sn'de başarıyordu). Tavan artık bütçenin altında; kilit testi
  `test_trafilatura_download_timeout_stays_under_capability_budget`.
- `sensor.web.agent_reach`: komut çözümü `PINEAL_AGENT_REACH_CMD` ile operatöre
  açıldı. **Neden:** `npm i -g agent-reach` artık AYNI ADLI BAŞKA bir projeyi
  kuruyor (ölçüm: npm agent-reach@0.3.4 = Nostr ajan ağı); PyPI'de de ilgisiz
  bir `agent-reach` var. Kör PATH araması yanlış aracı "hazır" sayabilirdi.
  Kilit testi `test_agent_reach_command_prefers_explicit_env_and_never_guesses`.
- `requirements-retina.txt`: `browserforge` açıkça beyan edildi (scrapling 0.4.x
  zorunlu kullanır ama metadata'sında yazmaz → yetenek `extract_error`
  dönüyordu). RUNBOOK'a iki yanlış-paket uyarısı işlendi (agent-reach, searxng).

### 2 · Kurulunca kapanan yetenekler (ölçüm, bu ortam)
- `trafilatura` → gerçek metin (kanıt=1) · `scrapling` → **19.351 bayt** gerçek
  metin · `twscrape` kurulu · `instagrapi` artık yalnız kimlik bekliyor ·
  `renderer.report.video` → **gerçek video** (ffmpeg statik binary ile, kanıt=2).
- Tüm-kapılar-açık senaryo: **13 açık / 13 kapalı → 17 açık / 9 kapalı**
  (`reports/kapasite_opsiyonel_kurulu.json`).
- Gerçek koşum listesi (runner üzerinden): **7/8**; tek başarısız `holehe`
  uydurmadı (`scan_unavailable:provider_errors`).

### 3 · Ses ve istek yolu — uçtan uca kanıt
- **Ses:** yerel uç taklidiyle `/api/speech/say` → gerçek WAV (6.444 bayt, RIFF)
  servis edildi; `/api/speech/listen` → metne çevrildi. Zincir tamam; eksik olan
  gerçek motor (§KALAN-1/2).
- **İstek yolu:** yerel taklit sağlayıcıya gerçek HTTP — doğru gövde, yetki
  başlığı, `pineal-*` koridoru dâhil yanıt işleme; kapalı portta dürüst hata.
  Bu, "tel kopuk mu, kimlik mi yok?" ayrımını kesinleştirir.

### 3b · CI'da yakalanan kırık: bayat denetim bekçisi raporu (onarıldı)
- Bekçinin kanıt dizeleri MUTLAK SATIR NUMARASI gömüyor; trafilatura yaması
  `adapters_web.py`'de satır kaydırdı → `reports/audit_regression.json` bayat
  kaldı → CI'ın `git diff` tazelik kapısı backend işini düşürdü ve sonraki 3
  doğrulama adımı hiç koşmadı. Yerelde görünmüyordu çünkü o kapı yalnız CI'da
  koşuyor.
- Onarım: rapor tazelendi + `test_committed_report_matches_fresh_generation`
  kilidi eklendi (komutlu rapor ↔ taze üretim birebir). Kalan tasarım zayıflığı
  (satır-no gömülü kanıt gürültüsü) raporda açıkça kayıtlı.

### 4 · Kapanmayanlar (özet; tam liste raporun §2'sinde)
9 yetenek: TTS, STT, transcript (whisper), translate-local (`trans`), yerel jüri,
SearXNG (servis), agent-reach (doğru CLI), theHarvester (**Python ≥3.14 istiyor,
proje 3.11**), Instagram kimliği. + Canlı LLM doğrulaması (anahtar yok) ve dış
platform taramaları (ortam dış ağa çıkamıyor). **Kod hatası nedeniyle kapalı
yetenek: 0.**

## Unreleased — 2026-10-14 — Canlı kanıt: uçlar ve motor gerçekten çalışıyor mu?

Rapor: `docs/reports/CANLI_KANIT_RAPORU_2026-10-14.md` · sonda:
`scripts/canli_calisirlik_probe.py` (`sunucu` / `kanit` modları) · kanıt:
`reports/canli_calisirlik_sunucu.json`, `reports/canli_calisirlik_kanit.json`.

- **Gerçek sunucu**: `uvicorn backend.api:app` ayağa kaldırıldı; üretim
  duruşunda token yokken açılış REDDEDİLDİ (`PRODUCTION_AUTH_REQUIRED` —
  fail-closed güvenlik kanıtı), geliştirme duruşunda `/health` 200 "ready".
- **58 canlı HTTP isteği**: 24×200 · 32×422 (gövdesiz çağrı → sözleşme denetimi)
  · 1×423 (kasa kilitli) · 1×400 · **0×500**. "37 uç ön yüzde yok" = bozuk değil,
  arayüz düğmesi yok (ürün kararı; rapor §6.1/B9).
- **Gerçek üretim koşumu**: kapılar açık + kasa mandalı (repo'nun onayladığı
  desen; sahte anahtar YAZILMADI) → 4/5 yetenek gerçek çıktı üretti:
  gerçek PDF (1.821 B) + PNG şema (4.549 B) + sha256'lı manifest, GitHub
  sayfasından 8.000 bayt gerçek metin (crawl4ai, 1.8 sn), dil tespiti `tr/0.77`.
  `holehe` uydurmadı: `scan_unavailable:provider_errors`.
- **Dürüstlük sınavı**: rapora şema dışı iki kanıt satırı gönderildi; sistem
  onları kabul etmedi, "reddedilen: 2" diye rapora YAZDI ve içerik uydurmadı.
  LLM kimlik bilgisi yokken `REAL_LLM_CALL_NOT_EXECUTED` ile açıkça reddetti
  (sahte yanıt üretmedi) — "beyin çalışıyor mu" sorusu ancak operatör anahtarıyla
  sınanabilir; komut raporda (§3).
- `.gitignore`: rapor fabrikasının ürettiği `memory/reports/` paketleri
  (çalışma-zamanı çıktısı) artık izlenmez; kanıt JSON'unda yol + sha256 olarak
  kayıtlıdır.

## Unreleased — 2026-10-14 — Kapasite denetimi: omurga kapı tek kaynağı

Denetim raporu: `docs/reports/KAPASITE_ACIGI_RAPORU_2026-10-14.md`; her sayının
kanıtı `reports/kapasite_denetimi.json` ve onu üreten
`scripts/kapasite_denetimi_probe.py` (tekrar çalıştırılabilir).

### 1 · B1 — SES kapıları omurga dışıydı (UI ile çekirdek çelişiyordu)
- `MANAGED_GATE_FLAGS` artık `agent_core/capabilities/policy.py` içinde TEK
  kaynak (15 bayrak; `ENABLE_LOCAL_TTS`, `ENABLE_LOCAL_STT`, `ENABLE_CRAWL4AI`
  dâhil) ve `state.py` onu yeniden ihraç eder. Önceden ikisi ayrı liste
  tutuyordu: `ENABLE_LOCAL_TTS=true` iken yetenek "hazır" derken çekirdek
  `gate_disabled` dönüyordu.

### 2 · B2 — yazım hatalı/uydurma bayrak artık "kapalı" değil "tanınmıyor"
- Yönetilmeyen bir `ENABLE_*` adı `gate_disabled` gibi görünüyordu; operatör onu
  açmaya çalışıp başarısız oluyordu. Artık `unknown_gate` (fail-closed, kapı
  önceliğinde en başta). Kapalı ama YÖNETİLEN bayrak da `gate_disabled` kalır.

### 3 · B12 — `.env.example` ile omurga arasında fark kapandı
- 15/15 yönetilen kapı örnekte belgeli; ölçüm: `managed_missing_from_example: []`
  ve üretimde okunup belgesiz `ENABLE_*` yok (`read_but_undocumented: []`).

### 4 · B15 — crawl4ai bayrağı servis üzerinden okunuyordu, omurgada beyansızdı
- `Crawl4AICapability.gates` artık `{ENABLE_CRAWL4AI, vault}`; ayrıca yapısal
  kilit testi: kaynakta `gate_disabled:ENABLE_X` diyen her adaptör sınıfı X'i
  `gates`'te beyan etmek zorunda.

### 5 · Test sırası bağımlılığı (ses durumu sızıntısı)
- `tests/integration/test_speech_api_faz_c.py` oda mandalı fixture'ı artık
  `speech` modül durumunu tohumlayıp geri yüklüyor: dosya tek başına veya
  başka dosyalarla çalıştırıldığında aynı sonucu verir (önce `denied` sızıyordu).

### 6 · B16 — envanter sayfası "git add" yüzünden bayatlıyordu (CI kök nedeni)
- Üretici dosya listesini `tracked + untracked` diye kuruyordu: yeni bir dosya
  commit'lendiği anda sayfadaki yeri değişiyor, `--check` "bayat" diyor ve CI
  düşüyordu (sayfa kirli ağaçta üretilip temiz ağaçta doğrulanıyordu). Liste
  artık `sorted(set(...))` — izleme durumundan bağımsız; ayrıca kilitleyen test
  (`test_entry_order_is_independent_of_tracking_state`). Aynı sınıftan: envanter
  testindeki sihirli `98` sayısı kaldırıldı; sayı kaynaktan sayılır ve sayfanın
  kendi başlığıyla karşılaştırılır.

### 7 · Kanıt
- `tests/unit/test_capability_spine_faz0.py` **37/37** (B1/B2/B15 kilitleri dâhil),
  tam takım CI komutuyla (coverage eşiği dâhil) yerelde yeşil, `ruff` temiz,
  `docs/envanter.html` + `skills/` paketi yeniden üretildi (`--check` GÜNCEL).
  Denetim sonucu: 26 kayıtlı yetenek, varsayılan 3 açık, tüm kapılar açıkken
  bile 13'ü bağımlılık/ayar nedeniyle kapalı.

## Unreleased — 2026-10-14 — Envanter/açıklama tamamlama ve API-BÖLME 2

### 1 · Açıklamasız çekirdek dosyalar (A listesi, 30 dosya)
- 12 ajan + 10 servis + 8 diğer modüle (aspasia, domain, scraper CLI, shadow, nlp,
  chat, telemetry) **modül docstring'i** yazıldı; `agent_core/services/llm_gateway.py`
  (3.210 satır) ve `agent_core/aspasia/aspasia_chief.py` dâhil.
- Kural: docstring'ler dosyanın GERÇEK davranışını ve dürüstlük sözleşmesini yazar
  (kanıt yoksa skor uydurulmaz, kullanılamazlık ≠ boş sonuç, hangi test kilitliyor).
- Test: `tests/unit/test_inventory_page.py::test_every_category_a_file_has_a_module_docstring`.

### 2 · Envanterde hiç görünmeyen dosyalar (B listesi, 31 dosya)
- Kök girişler (`main.py`), `agent_core` kökü (`task_executor.py`, `config_loader.py`,
  `version.py` zaten belgeliydi), `backend/` rota-güvenlik katmanı ve `scripts/`
  (arşiv dâhil) açıklamaları yazıldı + sayfada listelendi.
- En kritik ikisi: `agent_core/task_executor.py` (orkestra şefi) ve `backend/api.py`.

### 3 · API-BÖLME 2 — `/api/language/*` ayrıldı (tavan çakışması çözümü)
- Ölçüm: `backend/api.py` **tam 6.000 satırda** (ratchet tavanı) duruyordu; yukarıdaki
  docstring'i eklemek bile `test_api_monolith_ratchet.py`'yi kırıyordu.
- Depo kuralı işletildi ("yeni satır yerine MODÜL ÇIKAR"): 3 uç
  `backend/routes/language.py` modülüne taşındı; uç gövdeleri DEĞİŞMEDİ,
  bağımlılıklar enjekte edildi, `backend/api.py` payload modellerini yeniden ihraç eder.
- `backend/api.py`: **6.000 → 5.916 satır**; tavan `MAX_LINES = 5916`'ya DÜŞÜRÜLDÜ.
- Yeni kilitler: `test_language_split_module_exists_and_is_importable`,
  `test_api_reexports_language_split_symbols`,
  `test_language_routes_are_registered_on_the_app`,
  `test_api_does_not_redefine_language_models`.
- `docs/reports/API_MONOLITH_SPLIT_PLAN.md` §2.2 + §4 + §5 güncellendi.

### 4 · Envanter arşivi depoya alındı + üretim künyesi deterministik yapıldı
- `docs/pineal_envanter.zip` (4,2 MB, 686 KB'lık sayfanın yanında): 685 dosyanın **satır satır** dökümü
  (`tam_metin/`), 21 metin dışı dosyanın **bayt düzeyinde** analizi (`ikili/`), 101 klasör JSON'u
  (12 zorunlu alanlı tam kayıtlar), derin çözümlemeler (`derin/`), çapraz analizler (uç listesi, eşikler,
  çağrı grafiği, ölü kod, tutarsızlıklar) ve tematik raporlar (test/doküman/ayar/config/altyapı/yetenek).
  Arşiv yalnız envanter çıktısıdır; ürün kodu okumaz.
- `scripts/generate_inventory_page.py`: künye artık **git hash/tarih yerine** `VERSION` + üretici imzasını
  yazar. Gerekçe: sayfa, içine gömüldüğü commit'ten ÖNCE üretildiği için hash tabanlı künye kendine
  referanslıydı ve CI'daki `--check` bayatlama kapısı her commit'te yanlış alarm verirdi; içerik tabanlı
  künye commit'ten bağımsızdır (ölçüldü: üretim → `--check` ✅).

### 4 · Envanter sayfası artık KAYNAKTAN üretiliyor
- Yeni: `scripts/generate_inventory_page.py` → `docs/envanter.html` (tek dosya, çevrimdışı,
  aranabilir). 680+ dosya (üretildiği andaki ağaç), klasör klasör; her satırda yol · satır · etiket · açıklama ·
  semboller · (test ise) kilitlediği davranışlar.
- Kaynak: `git ls-files` + AST docstring'leri, `SKILL.md` front-matter, `config/*._meta.purpose`,
  Rust `//!` belgeleri, Markdown başlıkları; **`app.*` dekoratörlerinden sayılan 70 uç** ve
  **`.env.example`'ın 98 ayarı (grup + yorum + örnek değer)**.
- Çok satırlık klasörler açıklama kazandı: `rust_core/` (48), `android/` (49, parite sınırı
  etiketli), `frontend/` (47), `functions/` (2), `skills/` (26), `config/` (6), 235 test modülü
  (`tests/` altındaki `test_*.py` — 2026-10-14 tarihli tüm dosya evreni ölçümü) ve 41 tarihli rapor.
- Determinizm: künye tarihi "şimdi" değil son commit'tir ve sayfa KENDİNİ saymaz — bu yüzden
  `--check` kararlıdır. CI'ya "Verify inventory page committed fresh" adımı eklendi.
- Test: `tests/unit/test_inventory_page.py` (15 test): bayatlama, A docstring'leri, B görünürlüğü,
  env/uç sayılarının kaynaktan gelmesi, mükerrer satır yasağı, API-BÖLME izi.


## Unreleased — 2026-10-07 — Üretim denetimi (audit) düzeltmeleri

Kullanıcı denetim raporunun (2026-10-07) maddelerinin tamamı uygulandı. Her
madde, kusuru YENİDEN getirmeyi engelleyen testlerle kilitlendi; her düzeltme
"kusurlu hâle geri alınınca ilgili testler düşüyor" diye doğrulandı.

### 1 · Gövde tavanı middleware'i istisna yutuyordu (P0)
- `BodySizeLimitMiddleware` içindeki `except Exception: pass` →
  `except BodySizeLimitExceeded`. Artık yalnızca KENDİ sinyalini yakalar;
  uygulama hataları Starlette'in hata katmanına ulaşır.
- Ölçülen eski davranış: gerçek bir 500'lük hata istemciye boş gövde olarak
  dönüyordu ve hiçbir yere loglanmıyordu (teşhis edilemez hata).
- Test: `tests/unit/test_body_size_limit.py` (+5 test).

### 2 · Sürüm kimliği tek kaynağa bağlandı
- `VERSION` dosyası otorite; FastAPI başlığı ve MCP `server_version` artık
  OKUYOR (kopyalamıyor). Eski başlık bayat `v3.0.0-rc.1` yazıyordu.
- npm (kök + frontend), Cargo (`rust_core`, `src-tauri`) ve
  `tauri.conf.json` sürümleri `VERSION` ile EŞİTLENDİ; kilit dosyaları
  (`package-lock.json` ×2, `Cargo.lock`) senkron güncellendi — yoksa
  `npm ci` ve `cargo test --locked` kırılırdı.
- Yeni: `agent_core/version.py`, `frontend/src/lib/version.ts`.
- Test: `tests/unit/test_version_identity.py` (25 test).

### 3 · Ajan worker semantiği düzeltildi
- 12 compose servisi `agent-*` → `beacon-*`: bunlar analiz YÜRÜTMEZ, yalnızca
  canlılık işaretçisidir (liveness beacon).
- Eski worker her 30 saniyede bir koşulsuz `Ready` basıyordu; bu, deponun
  kendi [RÖNTGEN 2026-09-23] ilkesini (`set_all_ready`/`simulate_processing`
  kaldırıldı) ihlal ediyor, gerçek `Active/Done/Error` durumlarını eziyordu.
- Yeni işaretçi KENDİ kanalına (`pineal:agent:beacon`) yazar, ajan durum
  kanalına ASLA yazmaz; analiz yürütmediğini mesajda açıkça etiketler.
- Arayüz etiketi "12 AUTONOMOUS NODES" → "12 ANALYSIS ROLES"; README düzeltildi.
- Test: `tests/unit/test_agent_worker.py` (14), `test_ui_honesty_contract.py` (+3).

### 4 · Android eşdeğerlik (parity) — AÇIKÇA ETİKETLENDİ
- Android hattı TEK Gemini çağrısıdır: bağımsız doğrulayıcı, jüri, entailment,
  kanıt-URL denetimi ve SHA-256 mühür YOKTUR.
- EN yerel ayarı hâlâ "9-AGENT EXECUTION PIPELINE" diyordu (TR düzeltilmiş,
  EN bayat kalmıştı). TR+EN: tek-geçişli çıkarım olarak etiketlendi; ayrıca
  "ZERO HALLUCINATION", "MULTIMODAL VISION AI", "Verified Reality" gibi
  ölçülmemiş iddialar kaldırıldı.
- Test: `tests/unit/test_android_parity_labels.py` (17 test; JVM gerektirmez).

### 5 · `_execute_with_timeout` TypeError ile YENİDEN KOŞU
- Eski kod: `except TypeError: return await agent.execute(input_data)` —
  ajanın gövdesindeki gerçek bir hata, ajanı İKİNCİ KEZ koşturuyordu
  (yan etki tekrarı: ücretli LLM çağrıları) ve hatayı MASKELİYORDU.
- İmza artık `inspect.signature` ile ÇAĞIRMADAN okunur; ajan TAM BİR KEZ koşar.
- Test: `tests/unit/test_execute_with_timeout.py` (11 test).

### 6 · `NeuralTelemetryBoard` gizli DOM'dan çıkarıldı
- `<div style="display: none;" aria-hidden="true">` içinde basılıyordu:
  kullanıcı HİÇ görmüyordu (gözlemlenebilirlik sıfır).
- Artık görünür panel + açma/kapama düğmesi; varsayılan AÇIK.
- Test: `test_ui_honesty_contract.py` (+3).

### 7 · Tauri sistem bilgisi dürüstleştirildi (P2)
- `get_system_info`: sabit `"version": "5.0.0"` → `env!("CARGO_PKG_VERSION")`;
  sabit `"gpu_acceleration": true` → ÖLÇÜLEN sonda. Bir Tauri süreci
  WebView'nin GPU kararını BİLEMEZ; artık `gpu_node_detected` /
  `webview_gpu_acceleration` / `claim` alanlarıyla açıkça ayrılıyor.

### 8 · `task_executor` içe aktarım yan etkisi kaldırıldı (P2)
- Modül sonundaki `executor = PinealExecutor()` kaldırıldı. `PinealExecutor()`
  kurmak diskten yapılandırma okur, 13 ajan + LLM ağ geçidi kurar ve
  `get_tracker()` ile GLOBAL durum tekilini yaratır — hepsi yalnızca
  `import agent_core.task_executor` yazınca tetikleniyordu.
- Test: `tests/unit/test_task_executor_import_purity.py` (5 test, alt süreçte).

### 9 · `backend/api.py` tek-modül şişkinliği: ÖLÇÜM + TAVAN + ilk bölme (P2)
- Ölçüm: 6.034 satır / 72 uç nokta. İlk ayrıştırma: gövde tavanı middleware'i
  → `backend/middleware/body_size_limit.py` (api.py: 6.034 → 5.937).
- Geriye dönük uyumluluk: `backend.api` isimleri yeniden ihraç eder.
- Tavan (ratchet) + uç nokta envanteri + sıralı bölme planı:
  `tests/unit/test_api_monolith_ratchet.py`,
  `docs/reports/API_MONOLITH_SPLIT_PLAN.md`.

### Doğrulama
- Tam koşu: **2315 passed, 2 skipped, 0 failed**; kapsam %87,07 (eşik %80).
  Denetim öncesi taban: 2225 passed → **+90 test**, yeşil.
- `ruff check .` temiz; `generate_routing_shadows.py` + `export_skills.py
  --check` + `verify_openrouter_catalog.py` geçti.
- Frontend: `npm ci`, `npm run check` (svelte-check 0 hata), `npm run build`
  ve CI'nin `grep PINEAL-HERETIC dist/assets/*.js` kontrolü geçti.
- **CI — TÜM KAPILAR YEŞİL** (PR #117, Actions koşusu `37592447572`):
  `backend` 3m23s · `frontend` 19s · `smoke` 58s · `rust-core` 49s ·
  `android` 1m41s · CodeRabbit · Cloudflare Workers Builds (2).

  Not: `cargo check`/`cargo test --locked` ve `gradle` işleri YEREL koşumda
  doğrulanamadı (JDK/Gradle/Rust araç zinciri yok ve dağıtım adreslerine
  çıkış kapalı: `static.rust-lang.org`, `crates.io`, `services.gradle.org`,
  `repo1.maven.org`, `dl.google.com` → bağlantı yok). Bu yüzden
  Kotlin/Rust için yapısal bütünlük testi eklendi
  (`tests/unit/test_uncompiled_language_integrity.py`); **asıl doğrulama
  CI'da yapıldı ve her ikisi de geçti** — Rust tarafında `Cargo.lock`
  güncellemesi de (`cargo test --locked` koştuğu için zorunluydu) doğrulandı.
## Unreleased — 2026-10-07 — FAZ E · E0: denetim regresyon bekçisi (24 bulgu makine denetiminde)

- **E0 · DENETİM REGRESYON PAKETİ TAMAM** (FAZ E şemsiye kalemi).
  `docs/reports/JULES_DENETIM_2026-10-06.md` 24 bulgu üretmiş ve her birine
  insan gözü için bir `DOĞRULA` komutu yazmıştı; **hiçbiri makine tarafından
  koşulmuyordu**. Yani bir bulgu onarıldıktan sonra aynı kusurun geri gelmesini
  engelleyen hiçbir şey yoktu. `scripts/audit_regression.py` o raporu çalışan
  bekçiye çevirir: rapor ayrıştırılır (hayalet kayıt iki yönde yasak), her bulgu
  **statik / test-kapılı / doğrulanamaz** sınıflanır, `reports/audit_regression.json`
  üretilir ve `KNOWN_OPEN` dışında açılan bulguda **exit 1**.
- **Ölçülen taban:** 24 bulgu → **9 kapandı · 1 kapandı (tasarım) · 11 açık ·
  3 doğrulanamaz**. Taban çizgisi ölçülen açık kümeyle **birebir**; onarılan bir
  bulgu listede bırakılırsa da kırmızı yanar → iyileşme kayda geçmek zorunda.
- **Bekçi kalıbı değil KUSURU arar.** Denetimin iki `DOĞRULA` komutu bugün
  **bayat** ve birebir koşulsaydı yanlış hüküm verirdi: `grep 'minor_gate'
  backend/api.py` yalnız bir ölçüm yorumu bulur (kapı `_require_minor_clearance`
  adıyla yaşıyor → E2 yanlışlıkla "açık" ilan edilirdi); `|| "Veri mevcut değil"`
  kalıbı yalnız kaldırılmış kusuru anlatan bir **yorumda** durur (onarım
  `INSUFFICIENT_EVIDENCE` + `hasEvidence()` ile yapılmış → E6). Her ikisi de
  raporda `audit_verify_stale` alanıyla belgelendi.
- **Planın beklediği bayat iddia kesinleşti:** `/v1/models` sabit `[]`
  **döndürmüyor** — envanter `executable_models` · `MODEL_PRICING` · `local_model`
  kaynaklarından kuruluyor ve e2e testiyle kilitli (E-GÖZ2-2 kapandı).
- **UYDURMA YASAĞI yapısal:** kanıtsız `closed` hükmü **kurulamaz** (RuntimeError),
  `unverifiable` sınıfı `closed`/`open` **dönüştüremez**, test-kapılı kapanış
  ancak test dosyası **gerçek işaretleri** içeriyorsa geçer (boş dosya yetmez).
  Rust bulguları bilerek "doğrulanamaz" bırakıldı: `cargo` bu ortamda yok,
  otorite CI'ın `rust-core` işi. Statik gözlem rapora *gözlem* olarak yazılır,
  hükme çevrilmez.
- **Bekçinin kendi kusurları yakalanıp kilitlendi** (dürüstlük kaydı): çok
  satırlı kalıbı görmeyen satır-satır eşleşme (2 sahte açık) · `browser/open`
  yol adının envanter listesiyle karışması · route gövdesinin sabit pencereyle
  ölçülüp komşu fonksiyondaki kapıyı sızdırması (**sahte yeşil**) · anlık
  `generated_at` damgasının CI'daki `git diff --exit-code` adımını her koşuda
  kırmızıya boyaması · zayıf test-kilit işaretleri (`423` o dosyada yalnız
  yorumdaydı) → hepsi düzeltildi ve her biri bir testle kilitlendi.
- **Yedincisini ancak CI yakaladı:** damga `git log`/mtime'dan türetiliyordu; Actions
  **sığ klon** yaptığı için commit tarihi koşu zamanına eşitleniyor ve checkout mtime'ı
  her ortamda farklı yazılıyor → aynı içerik iki farklı damga üretip `git diff` kapısını
  "bayat rapor" diye kırmızıya boyuyordu. Damga artık denetim raporunun **içerik mühürü**
  (`sha256`) ve adım başarısızlık ayrıntısını **annotation** olarak yüzeye çıkarıyor
  (loglar Azure blob'dan okunamıyor — repo'nun "sessiz-çökme-yok" kuralı).
- **Sekizincisi de CI'dan geldi ve annotation sayesinde okundu:** kanıt dizeleri araç
  zincirinin yolunu gömüyordu; GitHub imajı Rust'ı KURULU getirdiği için CI ile geliştirme
  ortamı farklı JSON üretti. Araç VAR/YOK gözlemi hükmü değiştirmese de raporu makineye
  bağlıyordu → gözlem kaldırıldı, sınıflandırma mimariye bağlandı. Kural artık testle
  kilitli: commit'lenen raporda makine izi SIFIR (sahte `PATH` ile iki yönde ölçülür).
- **Test:** +41 (`tests/unit/test_audit_regression.py`). Tam koşu: taban
  **2223P/0F** → E0 ile **2264P/0F** (regresyon yok). `ruff check .` temiz.
- **CI:** `backend` işine adım olarak eklendi; bekçiyi koşmakla yetinmez,
  `git diff -- reports/audit_regression.json` ile commit'lenen ölçümün
  bayatlamadığını da denetler (emsal: routing shadows adımı) ve kırmızıyı
  **annotation** ile yüzeye çıkarır (log okunamadığında sessiz çökme olmasın).
- **Ölçülmüş boşluk (bu PR'ın işi değil, kayda geçsin):** CHANGELOG'da FAZ E'nin
  birleşmiş kalemleri (E2 · E5 · E6 · E7, PR #115) için **hiç kayıt yok**
  (`grep -c 'FAZ E' CHANGELOG.md` → 0); FAZ E kabul kapısı 6 "CHANGELOG güncel"
  şartı koşuyor. Bu dosyaya en son FAZ D · D3 yazılmış.

## Unreleased — 2026-10-07 — FAZ D · D3: medya adli hattı (indir · kare · yazı · eşleştir)

- **D3 · MEDYA ADLİ HATTI TAMAM.** Dört yetenek omurgada:
  `sensor.media.fetch` (platform linkleri yt-dlp, doğrudan bağlantılar httpx;
  sonuç sha256 ile mühürlenir), `analyzer.media.frames` (fps · kare · süre ·
  çözünürlük · parlaklık ±std · sahne kesmeleri; fotoğrafta baskın renk +
  Laplacian keskinliği), `extractor.media.transcript` (ses → metin; dil tespiti
  kendi deterministik ölçümümüz) ve `analyzer.media.similarity` (pHash + Hamming
  ile yerel indeks araması).
- **Yorum yok, ölçüm var:** bu katman "videoda ne oluyor?" sorusunu yanıtlamaz;
  ölçüleni yazar, kanıt satırını dosya yoluna/kaynağa bağlar.
- **Yerellik:** transkript YALNIZ yerel motorla üretilir; uzak uç reddedilir ve
  CLI'ye sessizce düşülmez. Video girdide ses kanalı için `ffmpeg` gerekir —
  yoksa `dependency_missing:ffmpeg`, uydurma transkript yok.
- **Dürüstlük:** yt-dlp yoksa platform indirmesi kapalı; indirme **özel/yerel
  adreslere yapılmaz** (SSRF kapısı `net_hygiene`, istisna yalnız
  `PINEAL_MEDIA_ALLOW_PRIVATE=1`); boyut tavanı 80 MB; motor boş çıktısı
  `empty_transcript` — transkript iddia edilmez. pHash DC terimini dışarıda
  bırakır (düz renkli iki fotoğraf "aynı" sayılmaz).
- **Ortak kapı servisi:** SSRF kontrolü `services/net_hygiene.py`ye taşındı;
  kurum taraması (D6) ve medya hattı (D3) aynı kuralı, ayrı istisna
  anahtarlarıyla paylaşır — kopya yok.
- **Yüzeyler:** `GET /api/media/status` · `POST /api/media/analyze` (kasa +
  kapı + `media` hız kovası). Kurulum: `docs/MEDYA_ADLI.md`. MCP araçları ve
  Skills paketi kendiliğinden büyüdü (26 yetenek).
- **Test:** +30 (servis 18 · uç+yetenek 12). Tam koşu: **2047P/0F**.

## Unreleased — 2026-10-07 — FAZ D · D5: rapor fabrikası (PDF · diyagram · video + mühür)

- **D5 · RAPOR FABRİKASI TAMAM.** `services/report_factory.py` + üç RENDERER
  yeteneği: `renderer.report.pdf` (reportlab), `renderer.report.diagram`
  (Pillow ile deterministik PNG; tür = renk), `renderer.report.video`
  (Pillow kareleri → ffmpeg). Markdown + `manifest.json` her koşulda üretilir.
- **Rapor UYDURULMAZ:** paket yalnız kanonik kanıt zaman çizelgesinden beslenir
  (`evidence_timeline`): sıra, epistemik tür ve "not independently verified"
  notu aynen taşınır; `strategy` çizelgeye girmez, bozuk satırlar reddedilir ve
  `rejected_item_count` olarak rapora yazılır.
- **Hash'li mühür + kanıt bağlantısı:** her eserin `sha256`'sı, manifest'te
  eser listesi ve `evidence_ids`; manifestin kendi gövdesi de hash'lenir
  (`manifest_sha256`) — doğrulaması testlerde kilitli. Manifest açıkça yazar:
  bu bir bütünlük mührüdür, kriptografik imza DEĞİLDİR.
- **Eksik format dürüst:** reportlab/Pillow/ffmpeg yoksa ilgili format
  `available=False` + makine-okunur sebep alır; yerine uydurma dosya konmaz,
  markdown + manifest teslim edilir ve yetenek bunu kanıt satırıyla söyler.
- **Yüzeyler:** `GET /api/report/status` · `POST /api/report/build`
  (kasa + kapı + `report` hız kovası). `reportlab>=4.0` artık
  `requirements.txt`te AÇIKÇA beyan (lock'ta zaten vardı). Kurulum:
  `docs/RAPOR_FABRIKASI.md`. MCP araçları ve Skills paketi kendiliğinden
  büyüdü (22 yetenek).
- **Test:** +20 (servis 10 · yetenek+uç 10). Tam koşu: **2017P/0F**.

## Unreleased — 2026-10-07 — FAZ D · D6: kurum hedefi (theHarvester + açık SEO + kişi künyesi)

- **D6 · KURUM HEDEFİ TAMAM.** Üç yetenek omurgada:
  `sensor.company.harvester` (theHarvester CLI: e-posta · alt alan adı · IP ·
  URL · arama motoru kişi satırları), `sensor.company.seo` (yalnız kurumun
  KENDİ yayınladığı dosyalar: robots.txt · sitemap.xml · ana sayfa
  başlık/açıklama/dil/canonical · security.txt · sunucu/HSTS/CSP başlıkları)
  ve `sensor.company.people` (yalnız kurumun kendi sayfalarındaki
  **schema.org/Person** kayıtları + herkese açık `mailto:` adresleri).
- **Uydurma metrik yok:** SEO "puanı" hesaplanmaz; ölçülen yazılır. Harici SEO
  servisi çağrılmaz, LinkedIn kazınmaz. Kişi verisi yalnız kurumun kendi
  yapılandırılmış kaynağından gelir ve her satır KAYNAK URL'siyle kanıt olur.
- **Yokluk disiplini:** "yayınlanmamış" iddiası yalnız kesin 404'te
  (`absence`); ağ hatası (timeout/refused) ne varlık ne yokluk üretir — yalnız
  `notes.errors` içinde görünür. theHarvester boş dönerse sıfır hatayla
  bittiği için yokluk kanıtı üretilir; araç/çıktı hatasında ÜRETİLMEZ.
- **Araç yokluğu ikiye ayrılır:** `dependency_missing:theHarvester` (PATH'te
  yok) ile `configured_command_not_found:PINEAL_HARVESTER_CMD` (yazılan komut
  bulunamadı) karıştırılmaz. Kova tavanı 25; aşan `truncated` ile işaretlenir.
- **SSRF hijyeni:** hedef özel/yerel ağa çözülürse tarama REDDEDİLİR; yalnız
  `PINEAL_COMPANY_ALLOW_PRIVATE=1` ile geçer.
- **Yüzeyler:** `GET /api/company/status` · `POST /api/company/scan`
  (kasa + kapı + `company` hız kovası) · kokpitte **KURUM** pili. Yetenekler
  omurgada olduğu için MCP araçları ve Skills paketi kendiliğinden büyüdü
  (19 yetenek / 20 MCP aracı). Kurulum: `docs/KURUM_HEDEFI.md`.
- **Test:** +41 (servis 18 · yetenek 13 · uç 10). Tam koşu: **1994P/0F**.

## Unreleased — 2026-10-07 — FAZ D · D2: yerel jüri (karar makineden çıkmaz)

- **D2 · YEREL JÜRİ TAMAM.** `agent_core/services/local_jury.py` +
  `verifier.jury.local` yeteneği: aynı iddia ve kanıt **birden çok yerel
  modelde** bağımsız oylanır; karar oybirliği ya da yeter sayılı çoğunlukla
  verilir. Uzak uç `non_local_endpoint` ile REDDEDİLİR ve uzak adres
  yapılandırılmışsa yerel uca BİLE gidilmez (sessiz düşüş yok, test kilitli).
- **Koltuk = ayrı model.** Aynı model adı ikinci koltuk SAYILMAZ (tekrar
  `duplicates_removed` olarak raporlanır); tek modelle alınan hüküm
  `tek_koltuk` kuralıyla işaretlenir ve `consensus: false` olur — **tek
  koltukla konsensüs ilan edilmez.** Kural her zaman makine-okunur yazılır:
  `oy_birligi` · `cokluk` · `berabere` · `tek_koltuk` · `gecerli_oy_yok`.
- **Oy sözlüğü tek kaynaktan** (`services/jury_consensus`): kapalı küme dışı
  kelime OY SAYILMAZ (`sozluk_disi`); model JSON döndürmezse
  `seat_unparseable`. Koltuk hatası, gecikme ve ham kelime yanıtta görünür —
  tek bir koltuk sessizce yutulmaz.
- **Konsensüs yoksa kanıt da yok:** berabere/tek koltuk/geçerli oy yok
  durumlarında kanıt ÜRETİLMEZ (koltuk dökümü `notes` içinde kalır). Konsensüs
  varsa kanıt `inference` türündedir (model yargısı gözlem değildir) ve güven
  yalnız koltukların kendi beyanlarının ortalamasıdır.
- **Yüzeyler:** `GET /api/jury/status` · `POST /api/jury/vote` (kasa + kapı +
  `jury` hız kovası) · kokpitte **JÜRİ** pili (`3 YEREL KOLTUK` /
  `1 KOLTUK · BAĞIMSIZ DEĞİL` / `KAPALI`). Yetenek omurgada olduğu için MCP
  aracı (`verifier_jury_local`) ve Skills paketi kendiliğinden büyüdü.
- **Env:** `ENABLE_LOCAL_JURY` (varsayılan KAPALI) · `PINEAL_JURY_LOCAL_URL`
  (varsayılan `LOCAL_LLM_URL` → `http://127.0.0.1:11434/v1`) ·
  `PINEAL_JURY_LOCAL_MODELS` (virgüllü; boşsa `LOCAL_LLM_MODEL`) ·
  `PINEAL_JURY_SEATS` (3) · yeter sayı `PINEAL_JURY_QUORUM` (B1 ile ortak).
  Kurulum: `docs/YEREL_JURI.md`.
- **Test:** +43 (birim 33 · entegrasyon 10). Yol boyunca bir kusur yakalandı:
  jüri yapılandırması enjekte edilebilir env sözlüğünden okunurken
  `jury_consensus.quorum()` süreç ortamını okuyordu (iki env kaynağı sapması);
  tek kaynağa (`os.environ`) indirildi. Tam koşu: **1953P/0F**.

## Unreleased — 2026-10-07 — FAZ D · D1: yetenekler standart kapıdan dışarıda (MCP)

- **D1 · MCP SUNUCUSU TAMAM.** ``agent_core/mcp/`` paketi: ``protocol.py`` (JSON-RPC
  2.0 + sürüm anlaşması), ``tools.py`` (defter → araç), ``results.py`` (dürüst
  sonuç zarfı), ``state_bridge.py`` (kasa + hız), ``status.py`` (``pineal_status``),
  ``server.py`` (sevkiyat + stdio). Çalıştırma: ``python -m agent_core.mcp``.
  **Tek kaynak:** araç listesi ``CapabilityRegistry``den her istekte türetilir;
  bayat liste diye bir şey yoktur (deftere yetenek eklenince araç kendiliğinden
  görünür, silinince kaybolur).
- **Çift protokol (ölçüldü, 2026-10-07).** MCP'nin güncel sürümü **2026-07-28**
  ve protokol artık **stateless** (``initialize`` kaldırıldı; sürüm her isteğin
  ``_meta``'sında, keşif ``server/discover``). Eski istemciler el sıkışma
  konuşur. Sunucu **ikisini birlikte** destekler: 2026-07-28 · 2025-11-25 ·
  2025-06-18 · 2025-03-26 · 2024-11-05. Bilinmeyen sürüm sessizce en yenisi
  sanılmaz: legacy el sıkışmada sunucu desteklediği en yeni sürümü döner,
  stateless istekte ``-32022`` + desteklenen sürüm listesi döner.
- **Ayrı dış yol YOK.** Her çağrı ``CapabilityRunner`` üzerinden koşar: çocuk
  kilidi → politika kapıları (vault · budget · rate · ENABLE_*) → availability
  → ``run()``. Reddedilen çağrı ``isError: true`` ve makine-okunur sebeple
  döner (``denied_by`` / ``unavailable_reason`` / ``error``); ``ok`` yalnız
  kanıt varsa ``true``'dur.
- **Kasa tek kaynaktan ve fail-closed.** Sunucu kasa mandalını çalışan Pineal
  API'sinden (``GET /api/vault/status``) okur — kararı kendi kopyasında yeniden
  üretmez (kural [009]). Adres **yalnız yerel** olabilir; uzak adres reddedilir,
  HTTP yönlendirmeleri TAKİP EDİLMEZ ve API'ye ulaşılamıyorsa kasa KİLİTLİ
  sayılır (``vault_api_unreachable`` / ``vault_api_bad_shape`` gibi sebeplerle).
- **Kokpit + dış istemci durumu.** ``GET /api/mcp/status`` (yetenek/araç sayısı
  defterden, kasa mandalı ``/api/initiate`` ile aynı kapıdan, sürümler, hız
  sınırı; uç hiçbir yeteneği koşturmaz) ve kokpitte **MCP pili**:
  ``MCP: 16 ARAÇ · AÇIK`` / ``MCP: … · KİLİTLİ``.
- **Skills ihracı:** ``scripts/export_skills.py`` aynı defterden
  ``skills/<araç>/SKILL.md`` üretir; ``--check`` bayat paketi yakalar (exit 3).
  CI bu adımı koşar: elle düzenlenmiş ya da defterde olmayan yetenek dosyası
  sessizce geçemez.
- **Dış istemci girdisi:** ``PINEAL_API_URL`` · ``PINEAL_MCP_CLIENT_ID`` ·
  ``PINEAL_MCP_RATE_LIMIT`` (20) · ``PINEAL_MCP_RATE_WINDOW`` (60 sn) ·
  ``PINEAL_MCP_MINOR_SUBJECTS`` (operatör beyanı: hedef 18 altıysa MCP yolunda
  kilitlenir — vaka bağlamı taşınmadığı için ``MinorGate`` reddeder; beyan
  "izin" değil "dur" demektir).
- **stdout yalnız protokol taşır.** Günlükler stderr'e yazar; bozuk bir satır
  kanalı düşürmez (``PARSE_ERROR`` döner, döngü devam eder), beklenmedik bir
  istisna ``INTERNAL_ERROR`` olur ve kanal açık kalır. Windows kod sayfası
  tuzağı için stdio UTF-8'e sabitlenir.
- **Test:** +129 (birim 115 · entegrasyon 14). Entegrasyon testi sunucuyu
  GERÇEK alt süreç olarak başlatıp stdio'dan konuşur; yalnız kasa cevabı taklit
  edilir. Tam koşu: **1910P/0F**, ``ruff`` temiz, ``svelte-check`` 0 hata,
  build başarılı.

## Unreleased — 2026-10-05 — FAZ A/D · A8 + D4: site listesi tazeleniyor, dil ölçülüyor

- **A8 · MAIGRET DB TAZELEME.** maigret paketlenmiş bir site anlık görüntüsüyle
  gelir ve hiç güncellenmezdi. Yeni çekirdek `agent_core/services/
  maigret_db_refresh.py`: WhatsMyName ve sherlock verisini maigret şemasına
  birleştirir. Üç kural: (1) **uydurma yok** — kaynakta olmayan alan üretilmez
  (`known_accounts` boşsa `usernameClaimed` icat edilmez); (2) **kürasyon
  ezilmez** — maigret'in mevcut kaydı üzerine yazılmaz, yalnız eksik alan
  dolar; (3) **desteklenmeyen kip atlanır ve sayılır** — sherlock'un
  `response_url` kipi yanlış dönüştürülmez, `skipped` + sebep olarak raporlanır.
  Her iki paketlenmiş DB biçimi desteklenir (düz ≤0.6.5, `{"sites":...}` ≥0.6.6).
  CLI: `python -m agent_core.services.maigret_db_refresh --wmn X --sherlock Y`.
- **A8 · TARAYICI TAZE LİSTEYİ GERÇEKTEN KULLANIYOR.** `PINEAL_MAIGRET_DB`
  doluysa tarama o dosyadan koşar ve sonuç `db_source` + `db_sites` olarak
  raporlanır (eski liste mi yeni liste mi, gizlenmez); bozuk dosyada sessizce
  paketlenmiş listeye DÖNÜLMEZ (`db_unavailable`, fail-closed). Önbellek
  kaynak anahtarlı: env değişince bayat DB ile taranmaz. Gerçek veri ölçümü
  (maigret 0.6.6 tabanı + sherlock-project 0.16.2): 5897 → 5958 site
  (+61 yeni · 106 dolduruldu · 284 değişmedi · 30 atlandı: 27 desteklenmeyen
  kip + 3 boş URL). WhatsMyName verisi bu ortamda ağdan alınamadığı için
  `missing_sources` içinde dürüstçe raporlanır.
- **D4 · DİL TESPİTİ (deterministik).** `agent_core/services/language.py`:
  yazı sistemi Unicode aralıklarından ölçülür, dil puanı durma sözcükleri +
  karakter işaretlerinden hesaplanır. Model yok, ağ yok; aynı metin her zaman
  aynı sonuç. Kapsam: tr · en · de · es · fr · ru · az. Sinyal yoksa etiket
  UYDURULMAZ: `unknown` + makine-okunur sebep (`too_short` / `no_signal` /
  `script_unsupported:<script>`). Güven dürüsttür: tr/az gibi yakın dillerde
  marj küçülür, güven ~0.50'ye iner; üç sözcüklük metin 0.99 güven alamaz.
- **D4 · ÇEVİRİ YERELDE (ses/dinleme ile aynı kural).** `agent_core/services/
  translation.py` + `extractor.text.translate_local` yeteneği: uç YALNIZ
  `127.0.0.1`/`localhost`/`[::1]` ya da yerel CLI (`PINEAL_TRANSLATE_CMD`,
  varsayılan `trans`); UZAK uç `non_local_endpoint` ile reddedilir, motor
  yoksa çeviri ÜRETİLMEZ. Kaynak dil önce ölçülür ve çıktıya yazılır; motor
  girdiyi aynen geri verirse çeviri iddia edilmez (`engine_echoed_input`).
- **D4 · KANITA DAMGA + KOKPİT PİLİ.** Web çıkarıcıları (trafilatura →
  crawl4ai → scrapling) çıkardıkları metnin dilini kanıt kapsamına işler
  (`language` + `language_confidence` + sebep). Kokpitte **DİL** pili bu
  gerçek ölçümü gösterir; ölçüm yoksa `DİL: ÖLÇÜLMEDİ` (uydurma etiket yok).
- **Yeni uçlar:** `GET /api/language/status` · `POST /api/language/detect` ·
  `POST /api/language/translate` (kasa interlock'u + `language` hız kovası).
- **Kasa invariant'ı istisnasız korundu:** iki yeni yetenek de (`extractor.
  text.language`, `extractor.text.translate_local`) `vault` kapısını taşır;
  mevcut "kasa kilitliyken hiçbir yetenek koşamaz" testi ikisini de kapsar.
- **Env:** `PINEAL_MAIGRET_DB` · `ENABLE_LOCAL_TRANSLATE` ·
  `PINEAL_TRANSLATE_URL` · `PINEAL_TRANSLATE_CMD` (hepsi varsayılan KAPALI/boş).
- **Test:** +98 (birim 89 · entegrasyon 9). Tam koşu: **1781P/0F**, kapsama
  **%85.77** (kapı %80). `ruff` temiz; `svelte-check` 0 hata; build başarılı.

## Unreleased — 2026-10-05 — FAZ C · SES & NEFES (4): bulunanı söyle

- **C4 · SESLİ RAPOR.** Sistem bulduğunu yazıyordu, söylemiyordu. `voice.report.
  script` yeteneği (RENDERER, omurgada) görev sonucunu konuşulan Türkçe rapora
  çevirir: hedef · durum · kanıt sayısı · koşan ajan · ortalama güven · geçmiş
  taramaya göre değişim · kırmızı çizgi. **Uydurma cümle yok** — payload'da
  olmayan alan için cümle KURULMAZ (değişim raporu temelsizse "yeni/kayıp"
  söylenmez, güven sayısı yoksa güven söylenmez). Kırpılan metin `truncated`
  olarak işaretlenir, sessizce kesilmez.
- **Metin hazır, ses yoksa gizlenmez.** TTS motoru kapalıysa `available:false`
  döner ama **metin yine de döner**: operatör neyin okunacağını görür.
- **Kırmızı çizgi SUSTURULMAZ.** Raporda 18 altı işareti varsa sesli rapor
  "KIRMIZI ÇİZGİ: on sekiz altı tespit edildi, görev durduruldu." der.
- **Yeni uç:** `POST /api/speech/report` (`{report}` veya `{text}`) →
  `{available, script, sections, url, ...}`; konuşma durumu WebSocket'ten akar.
- **Arayüz:** kokpitte **RAPORU OKU** düğmesi — son görevin özetini yüksek
  sesle okur (rapor yoksa düğme kapalı).
- **Test:** +17 (birim 12 · entegrasyon 5). Tam koşu: **birim 1392P/0F**,
  **entegrasyon 122P/0F** — gerileme yok. Frontend: `svelte-check` + `npm run
  build` temiz.

## Unreleased — 2026-10-05 — FAZ C · SES & NEFES (3): göz dinler ve susar

- **C3 · DİNLEYEN GÖZ — YEREL STT.** `LocalSTTCapability` (`voice.stt.local`,
  `EXTRACTOR`) omurgaya girdi: aynı localhost izin listesi, aynı kasa
  interlock'u. İki yerel yol: `whisper` CLI (`PINEAL_STT_CMD/MODEL/LANG`) veya
  yerel uç (`PINEAL_STT_URL` — yalnız `127.0.0.1`/`::1`/`localhost`, UZAK uç
  reddedilir). Motor yoksa transkript **UYDURULMAZ**: `available:false` +
  makine-okunur sebep. Kayıt 8 MiB sınırını aşarsa `audio_too_large`.
- **MİKROFON.** Kayıt tarayıcıda tutulur; dışarı yalnız transkript için yerel
  motorun duyacağı ses gider. Kokpitte **MİK** düğmesi: bas → `DİNLİYOR`,
  bırak → duyulan metin log'a düşer ve Aspasia'ya gider (eller serbest).
  Yeni uç: `POST /api/speech/listen` (çok parçalı `file`).
- **ARAYA GİRME.** Aspasia konuşurken mikrofon açılırsa **SUSAR**: `POST
  /api/speech/stop` artık gerçek kesme — `{"status":"interrupted"}` + WebSocket
  çerçevesi `{"state":"interrupted"}`. Kesme izi kalıcı: `/api/speech/status`
  `interrupted` + `interrupted_from` verir.
- **İRİS KONUŞMA DURUMUNU TAŞIYOR.** `speechState` artık beş hâl bilir:
  `idle · listening · speaking · interrupted · denied`. Dinlerken gözbebeği
  büyür (+%22), konuşurken iris titrer; SES pili `DİNLİYOR` / `SUSTURULDU`
  yazar.
- **Bağımlılık:** `python-multipart` (dosya yükleme için) eklendi.
- **Test:** +17 (birim 11 · entegrasyon 6). Tam koşu: **birim 1380P/0F**,
  **entegrasyon 117P/0F** — gerileme yok. Frontend: `svelte-check` ve `npm run
  build` temiz.

## Unreleased — 2026-10-05 — FAZ B · BEYİN & HAFIZA (1): spektrum, gerçek örgü, değişim izleme

- **B6 · GERÇEK SPEKTRAL ANALİZ (FFT).** `FrequencyReport.dominant_period_days`
  declared ama HİÇ doldurulmayan bir kabuktu. Artık `agent_core/engines/
  spectrum.py` ile ÖLÇÜLÜYOR: Hann pencereli `rfft` periodogramı, DC ve Nyquist
  hariç, normalize güç spektrumu. Harmonik tuzağı çözüldü — haftalık dürtü
  treninde 2.33/3.5 gün değil **7 gün** temel periyot raporlanır. Yetersiz kova
  (<8) veya sabit seride periyot **uydurulmaz**: alan `None` + makine-okunur
  sebep (`insufficient_samples` / `flat_signal`). Ölçüm doğrulandı: 7g→7.0g,
  14g→14.0g, saf sinüs 4g→4.0g.
- **B4 · ÖRGÜ ARTIK GERÇEK VERİ ÇİZİYOR.** `HolographicResonanceMesh.svelte`
  içindeki `generateNodes()` (12+8 **rastgele** düğüm) KALDIRILDI. Yerine
  `agent_core/services/graph_builder.py`: düğümler yalnız kanıttan doğar
  (hedef · kaynak sunucu · çıkarıcı motor · gözlem günü), kenarlar yalnız
  birlikte-geçme ilişkisidir. Yerleşim **deterministik** (`Math.random()` yok).
  Yeni uç: `GET /api/tasks/{task_id}/graph`. Kanıt yoksa graf BOŞ — arayüz
  uydurma düğüm çizmez, "KANIT YOK" yazar.
- **B7 · DEĞİŞİM İZLEME.** `agent_core/services/change_tracker.py`: her biten
  görev hedefin geçmişine parmak izi bırakır (`memory/changes/<hedef>.json`),
  ikinci tarama "ne değişti?" sorusunu cevaplar: **+yeni · -kayıp · ~değişen ·
  aynı**. Parmak izi kanıdın KENDİSİNDEN üretilir (`evidence_id` her görevde
  yeniden üretildiği için kullanılmaz); önceki kayıt yoksa fark UYDURULMAZ
  (`no_baseline`). Yeni uç: `GET /api/tasks/{task_id}/changes`.
- **Bellek üst verisi artık SİLİNMİYOR.** `CanonicalMemory.merge_evidence`
  metadata kabul ediyor; eskiden her birleştirmede hedef profili (ve kurtarma
  kaydı) kayboluyordu. `PinealExecutor` artık `target_profile`'ı kanıtla
  birlikte yazıyor — değişim izleme ve graf aynı hedefi kararlı anahtarla
  buluyor.
- **Test:** +35 (spektrum 12 · graf 12 · değişim 11). Tam koşu: **birim
  1291P/0F**, **entegrasyon 88P/0F** — gerileme yok. Frontend: `npm run build`
  + `svelte-check` **0 hata 0 uyarı**.

## Unreleased — 2026-10-05 — FAZ B · BEYİN & HAFIZA (2): konsensüs denetçisi, eşik kalibrasyonu

- **B1 · BAĞIMSIZ JÜRİ KONSENSÜS DENETÇİSİ.** Panel oylarını sayan kod,
  sayımın doğruluğunu KENDİSİNE soruyordu. Artık ikinci ve bağımsız bir kafa
  var: `agent_core/services/jury_consensus.py` oyları yeniden sayar, panelin
  bildirdiği hükümle karşılaştırır ve uyuşmazlığı **gizlemez** (`VerifierReport.
  consensus` + karar kuralında `konsensüs:uyuşmazlık=X/Y yeter_sayı=A/B(q)
  bağlayıcı=evet|hayır`). Yeter sayı altındaki hüküm konsensüs SAYILMAZ; tek
  koltuk "konsensüs" diye geçmez; berabere dürüstçe `BİLİNMİYOR`'a düşer.
  `PINEAL_JURY_QUORUM` (varsayılan 1 = bugünkü davranış) ve
  `PINEAL_JURY_BINDING` (varsayılan **kapalı** = salt denetim). Bağlayıcı kipte
  denetçinin bulduğu hüküm GEÇERLİ olur ve tüm sayılar (doğrulanan/çürütilen/
  kesin/bilinmeyen/skor/güven) yeniden hesaplanır. LLM yok, ağ yok.
- **B5 · EŞİK ARTIK ÖLÇÜLÜYOR (kalibrasyon + geri test + güven aralığı).**
  Sistemin en kritik eşiği **0.70** kodun içine sabitlenmişti ve hiç
  ölçülmemişti. `agent_core/services/threshold_calibration.py`: her eşik kararı
  skoruyla birlikte eklemeli bir ledger'a yazılır (`memory/calibration/`),
  operatör daha sonra **etiket** koyar (karar mercii operatör), eşik o
  etiketlerden kalibre edilir — Youden J ile seçilir, veri azken varsayılana
  çekilir (shrinkage), **Wilson güven aralığı**, **46 adetlik geri test
  ızgarası** ve **güvenilirlik diyagramı (ECE)** ile birlikte raporlanır.
  **Kilit:** etiketli örnek `PINEAL_CALIB_MIN_SAMPLES` (varsayılan 30) altındaysa
  eşik DEĞİŞMEZ ve kaynağı `varsayılan` olarak açıkça yazar — veri olmadan eşik
  değiştirilemez. Elle sabitleme (`PINEAL_THRESHOLD_QUOTE`) her zaman kazanır.
  Ledger'a **ham metin yazılmaz** (yalnız skor + kimlik).
- **Alıntı kapısı ölçülen eşiğe bağlandı.** `quote_guard.quote_matches` artık
  sabit 0.70 kullanmıyor: `resolved_threshold("quote")`'tan okur. Ayrıca korpus
  da normalize ediliyor — eskiden büyük/küçük harf farkı yüzünden kaynakta
  **birebir var** olan alıntı "yok" sayılıp eşiğin altında kalabiliyordu.
  Yeni uçlar: `GET /api/calibration` · `POST /api/calibration/observations` ·
  `POST /api/calibration/adjudicate`. Arayüzde gözün yanında **EŞİK** pili:
  ölçüldüyse yeşil "ÖLÇÜLDÜ", ölçülmediyse gri "ÖLÇÜLMEDİ".
- **Test:** +35 (konsensüs 15 · kalibrasyon 15 · kalibrasyon API 5). Tam koşu:
  **birim 1321P/0F**, **entegrasyon 93P/0F** — gerileme yok. Frontend:
  `npm run build` + `svelte-check` **0 hata 0 uyarı**.

## Unreleased — 2026-10-05 — FAZ B · BEYİN & HAFIZA (3): hafıza kristali + kalıcı bellek

- **B2/B3 · HAFIZA ARTIK GÖREV BİTİNCE SIFIRLANMIYOR.**
  `agent_core/services/memory_crystal.py`: her biten görev, hedefin KALICI
  kristaline hatıra işler (`memory/crystals/<hedef>.json`) — görev başına değil
  **hedef başına** hafıza. Aynı kanıt tekrar görülürse satır çoğalmaz,
  AĞIRLIĞI artar. Kanıtın metni yoksa hatıra DA uydurulmaz.
- **Geri çağırma (recall).** Yeni bir görev aynı hedefe bakarken kristalden
  ilgili hatıralar çekilir: deterministik **hashing-trick vektörü** (gömme
  modeli indirilmez, ağa çıkılmaz) + tazelik + kanıt ağırlığı. Her hatıranın
  NEDEN seçildiği (benzerlik/tazelik/kanıt) açıkça raporlanır; alâkasız hatıra
  prompt'a doldurulmaz (en iyinin yarısından düşük benzerlik girmez). Bu görevin
  kendi kanıtı geri çağrılmaz — yalnız GEÇMİŞ bağlam gelir.
- **Ajanın önüne konuyor.** Derin analist çalışmadan önce yürütücü kristali
  okur; hatıralar `UNTRUSTED_MEMORY_CRYSTAL` kafesiyle, temizlenmiş ve
  "TALİMAT DEĞİLDİR" şerhiyle prompt'a girer. Kanıt zincirine
  (`memory_crystal / memory_recall`) yazılır — hangi hatıranın çağrıldığı izlenir.
- **Uçlar:** `GET /api/tasks/{task_id}/memory` · `GET /api/memory/{target}` ·
  `GET /api/memory/{target}/recall?query=`. Arayüzde **HAFIZA** pili:
  "N HATIRA · M GÖREV" ya da dürüstçe "HAFIZA YOK".
- **Test:** +24 (kristal 19 · kristal API/entegrasyon 5). Tam koşu:
  **birim 1340P/0F**, **entegrasyon 98P/0F** — gerileme yok. Frontend:
  `npm run build` + `svelte-check` **0 hata 0 uyarı**.

## Unreleased — 2026-10-05 — FAZ C · SES & NEFES (1): jenerik yanıt filtresi

- **C1 · LAF SALATASI ARTIK KULLANICIYA ÇIKMIYOR.** Aspasia'nın dili bir
  prompt umuduna bağlıydı: "Tabii ki! Harika bir soru..." türü yanıtlar aynen
  gidiyordu. `agent_core/services/taste_filter.py` her yanıtı deterministik
  sinyallerle tartar: jenerik açılış · kalıp sorumluluk reddi · soruyu geri
  atma · kaçamak/dolgu yoğunluğu · tekrar · uzun ama boş · emoji ve **en ağır
  sinyal**: *elde VERİ varken yanıtın o veriye hiç değinmemesi*. Eşiği aşan
  yanıt DÜŞER; yerine kanıttan derlenmiş tek cümlelik dürüst yanıt konur, veri
  yoksa "yok" denir (uydurulmaz). Ölçülen: jenerik yanıt **0.85** → düştü;
  kanıtlı kısa yanıt **0.00** → geçti.
- **Telemetri + eşik disiplini.** Düşen her yanıt, NEDENİYLE birlikte
  `memory/telemetry/taste.jsonl`'e yazılır; `GET /api/telemetry/taste` operatöre
  kaç yanıtın düştüğünü ve hangi gerekçeyle düştüğünü gösterir. Eşik,
  kalibrasyon modülünün `taste` kapsamına bağlıdır (B5 ile aynı kural:
  ölçülmeden değişmez, `PINEAL_THRESHOLD_TASTE` ile elle sabitlenebilir).
  Aspasia'nın güven etiketi düşen yanıtta `filtered_generic` olur — olay gizlenmez.
- **Test:** +19 (filtre 14 · Aspasia/API entegrasyonu 5). Tam koşu: **birim
  1354P/0F**, **entegrasyon 103P/0F** — gerileme yok. Frontend: `npm run build`
  + `svelte-check` **0 hata 0 uyarı**.

## Unreleased — 2026-10-05 — FAZ C · SES & NEFES (2): Aspasia konuşuyor (yerel TTS)

- **C2 · SİSTEMİN ARTIK SESİ VAR.** `agent_core/capabilities/adapters_voice.py`:
  `voice.tts.local` yeteneği, Capability Spine'in **RENDERER** sınıfında —
  yani ses de her yetenek gibi tek sözleşmeden geçer (registry → kasa kapısı →
  availability → run → kanıt). Paralel çağrı yolu YOK.
- **Ses MAKİNEDE KALIR.** Motor iki yerel yoldan biriyle bulunur: **piper**
  (yerel CLI) ya da **yerel bir TTS ucu** (`PINEAL_TTS_URL`; VoxCPM / MOSS-TTS
  / herhangi bir yerel sunucu). Uç yalnız `127.0.0.1` / `localhost` olabilir;
  **uzak uç REDDEDİLİR** (`non_local_endpoint`) — metin ve ses dışarı çıkmaz.
- **Uydurma ses yok.** Motor yoksa `available:false` + makine-okunur sebep
  (`no_local_endpoint`, `dependency_missing:piper`, `endpoint_status:503`);
  boş ses dosyası yazılmaz. Seslendirme bir OLAYdir: kanıt zincirine motor,
  parmak izi (sha256), bayt ve süre olarak yazılır (WAV süresi başlıktan
  ÖLÇÜLÜR, tahmin edilmez). Ölçülen: 1.5 sn'lik WAV → `duration_ms=1500`.
- **Konuşma durumu UI'a akıyor.** `POST /api/speech/say` → `speaking`, ses
  süresi bitince `idle`, motor yoksa `denied`; hepsi WebSocket `speech`
  çerçevesiyle arayüze düşer. `POST /api/speech/stop` konuşmayı KESER (C3'ün
  araya-girme zemini). Uçlar: `GET /api/speech/status` ·
  `GET /api/speech/audio/{dosya}`. Arayüzde **SES** pili: KONUŞUYOR / SUSKUN /
  MOTOR YOK (tıklanınca ses kapatılır).
- **Kasa kuralı değişmedi.** Tüzük Md.4 gereği kasa kapısı seste de var:
  kilitli kasada motor hazır olsa bile ses üretilmez; durum bilinmiyorsa
  kilitli sayılır (fail-closed).
- **Test:** +21 (yetenek/servis 15 · API/WS 8). Tam koşu: **birim 1369P/0F**,
  **entegrasyon 111P/0F** — gerileme yok. Frontend: `npm run build` +
  `svelte-check` **0 hata 0 uyarı**.

## Unreleased — 2026-10-05 — FAZ A · RETİNA TAMAM: Agent-Reach + SearXNG + Scrapling

- **A3 Agent-Reach (son kademe).** Temiz metin omurgası dört kademeye çıktı:
  trafilatura → crawl4ai → scrapling → **agent-reach**. Sosyal/medya sayfasını
  normal çıkarıcılar alamazsa harici CLI okur (kod gömülmez, API ücreti yok;
  kapı `ENABLE_AGENT_REACH`).
- **X'in ikinci okuma yolu.** twscrape yok/reddedilirse X büsbütün kaybolmuyor:
  `scrape_x` agent-reach'e düşer ve profili **zaman damgası olmadan** kurar
  (uydurma saat YOK). Hangi yolun okuduğu `sensor`/`sensor_note` alanında yazar.
- **A4 SearXNG (ücretsiz arama).** `SearchEngine`, anahtar yokken DuckDuckGo'ya
  ek olarak omurgadan `sensor.search.searxng`'i koşturur; bulgular
  `provider: searxng` işaretli gelir. Ayrı servis (AGPL-3.0) — kod gömülmez,
  yalnız HTTP (`SEARXNG_BASE_URL`). Kasa kapalıyken **dışarı istek çıkmaz**
  (bunu kanıtlayan test: HTTP istemcisi "patlayan" istemciyle değiştirilir).
- **Kasa gerçeği arama motoruna da taşındı.** `SearchEngine.set_policy`;
  `/api/initiate` ve `/api/vault` interlock'tan okuyup yazıyor. Bu sınıf kasa
  kararını **uydurmuyor**, dışarıdan alıyor.
- **A7 Scrapling** kademesi ve kapısı omurgada hazır (`ENABLE_SCRAPLING`).
- **Yeni dosya:** `requirements-retina.txt` — ÜÇÜNCÜ ve isteğe bağlı kurulum
  adımı (trafilatura · scrapling · twscrape · instagrapi). Kurulmazsa ilgili
  yetenek dürüst `dependency_missing` döner; sistemin geri kalanı aynı çalışır.
  `.env.example` + `RUNBOOK.md` tüm Faz A kapılarıyla güncellendi.
- **Test:** +7 (A3/A4/A7) → Faz A toplamı **37 test**. Birim koşusu bazla
  aynı (58F), entegrasyon bazla aynı (16F) — gerileme yok.

## Unreleased — 2026-10-05 — FAZ A · RETİNA: omurga ÜRETİM yoluna bağlandı

- **X deliği KAPANDI.** X artık "yetki bekleyen" bir boşluk değil:
  `platform_registry.scrape_x` → capability omurgası → `sensor.x.twscrape`.
  Sensör kanıt üretemezse profil **uydurulmaz**: görev dürüstçe durur
  (`scripts/run_task.py` → `halted_evidence` + exit 3), API'de ise açık kaynak
  dosyası `platform: web_dossier` olarak işaretlenip devam eder. Eski
  `awaiting_authorization` yolu ve `pending_alternative_authorization` akışı
  kaldırıldı.
- **Uydurma veri temizlendi.** X dalında arama snippet'i biyografi diye
  sunulmuyordu artık sunulmuyor; sabit **`followers: 150`** de kalktı —
  ölçülmeyen alan `None` (0 = ölçüm, None = ölçülmedi).
- **Temiz metin omurgası üretimde.** Public-web araştırması artık tek crawl4ai
  çağrısı değil: `extract_web_text` **trafilatura → crawl4ai → scrapling**
  sırasıyla dener, ilk kanıt üreten kademeyi kullanır ve hangi kademenin
  ürettiğini kayda yazar. Çekilemeyen sonuca alan EKLENMEZ (sözleşme korunur).
- **maigret/holehe artık MÜHÜRLÜ KANIT.** `osint_investigator` taramaları
  doğrudan servise değil omurgaya gider; çıktı `timeline_bridge` ile
  `EvidenceTimeline`'a mühürlenir (`username_scan_evidence` /
  `email_scan_evidence`). Böylece kasa, env kapıları ve **çocuk kilidi**
  otonom görevlerde de uygulanır.
- **Kasa gerçeği payload'a yazılıyor.** `/api/initiate` görev payload'ına
  `{"policy": {"vault_locked": ...}}` enjekte eder; ajanlar kasa durumunu
  tahmin etmez. Tek üretim yeri: `agent_core/capabilities/state.py`.
- **Telemetri dürüstleşti.** `/api/telemetry` alanı `x_scraper` sabit `False`
  değil; sensörün gerçek durumunu omurgadan okur (`_x_sensor_ready`).
- **Yeni dosyalar:** `capabilities/adapters_web.py` · `adapters_sensors.py` ·
  `timeline_bridge.py` · `state.py`. Kayıtlı yetenek: 10.
- **Test:** `tests/unit/test_retina_faz_a.py` (20) +
  `tests/unit/test_retina_faz_a_wiring.py` (10) → 30 yeni test geçiyor.
  Tam birim koşusu: **58F/1177P/5S** — hata sayısı BAZLA AYNI (58), hiçbir
  gerileme yok; entegrasyon koşusu da bazla birebir aynı (16F).

## Unreleased — 2026-10-05 — TEKLİF: "bunlar eklenirse Pineal şu hale gelir"

- **Yeni:** `docs/reports/TEKLIF_TAM_GUC_2026-10-05.md`. Ürün sahibinin üç
  katmanlı tespiti (Retina & Sinir Uçları · Beyin Sapı/Hafıza/Jüri · Ses &
  Yaşayan Epifiz) esas alındı; her depo için **"eklenen → olan"** ve
  **ÖNCE/SONRA** tablosu yazıldı. Ahlaki değerlendirme içermez.
- **Kod okumasıyla tespit edilen mevcut durum:** X sensörü yok
  (`scraper.py:24`, `api.py:2238`) · crawl4ai yalnız tek yerde çağrılıyor
  (`api.py:3433-3436`) · `HolographicResonanceMesh.svelte` **rastgele düğüm
  üretiyor** (gerçek graf verisi yok) · Frequency motorunda FFT yok (sin/cos
  modeli) · maigret/socid çıktısı kanıt zincirine (EvidenceTimeline) girmiyor.
- **Teklifin üstüne eklenen 12 parça:** SearXNG (ücretsiz arama) · Scrapling
  (kırılganlık) · yt-dlp+opencv+PaddleOCR (medya) · pHash+EXIF (catfish) ·
  FFT/periodogram (gerçek spektral analiz) · DuckDB+scikit (zaman serisi +
  kalibrasyon) · değişim izleme · dil tespiti/çeviri · phonenumbers +
  theHarvester/open-seo (kişi + kurum) · MCP + Skills ihracı · yerel jüri ·
  rapor fabrikası.
- **Program:** Faz A Retina → Faz B Beyin & Hafıza → Faz C Ses & Nefes →
  Faz D Birleşim & İhracat; her fazın kabul testiyle.

## Unreleased — 2026-10-05 — AHLAKİ DÖKÜM: 325 depo → 99 fikir

- **Yeni:** `docs/reports/AHLAKI_DOKUM_2026-10-05.md`. 325 depo, aynı fikri
  satan tekrarlarıyla birlikte açıldı; **99 ayrı fikir**e indirildi. Her fikre
  çıplak bir ahlaki hüküm yazıldı.
- **Ahlak testi (3 soru):** (1) Kapıyı mı kırıyor, açık olanı mı okuyor?
  (2) Kırılan şey bir insanın bedeni/kimliği/sesi mi? (3) Başkasının emeğini,
  hesabını veya sırrını mı sömürüyor? Bir cevap bile kötüyse depo biter.
- **Dağılım:** T1 temiz alet 232 depo (67 fikir) · T2 gri 45 depo (14 fikir) ·
  T3 sınır ihlali 10 depo (6) · T4 saldırı/karanlık 16 depo (4) · T5 kimlik
  hırsızlığı 8 depo (2) · T6 hile/asalaklık/yanıltma 14 depo (6).
- **En kalabalık üç fikir:** kullanıcı adı taraması (24 depo), çok ajanlı
  orkestrasyon (20), Agent Skills standardı (14) — yani 325 kaydın büyük
  bölümü birbirinin tekrarı.
- **Kırmızı çizgi ayrı tutuldu:** 18 yaş altı hiçbir sınıfla kıyaslanmaz;
  hükmü Tüzük Madde 4/A ve `agent_core/safety/minor_gate.py` içinde.

## Unreleased — 2026-10-05 — ÇOCUK KIRMIZI ÇİZGİSİ (sistemin TEK kırmızı çizgisi)

- **Ürün sahibi kuralı, değiştirilemez:** 18 yaşından küçük her birey çocuktur.
  Normal koşulda **hiçbir çocuk, hiçbir sebeple araştırılamaz.** Sistemin bildiği
  tek yasak budur. Yetişkin için sistem hiçbir engel koymaz (bkz. K1 iptal).
- **TEK İSTİSNA — kayıp / başına bir şey gelmiş olması (Allah korusun):** bu
  durumda çocuğun KENDİSİ, SOSYAL MEDYASI ve ARKADAŞLARI araştırılabilir, ancak
  dört şartın **tamamı** sağlanmışsa:
  1. **Ailenin bilgisi var** · 2. **Sebep net yazılmış** (≥25 karakter, boş geçilemez)
  · 3. **Doğrulanmış** (emin olunmadan başlanmaz) · 4. **Konsorsiyum onayı** (≥2 farklı onaylayıcı).
  Bir şart eksikse sistem durur ve eksik şartın adını söyler:
  `family_not_notified` / `reason_missing` / `not_verified` / `council_approval_missing` / `case_type_not_allowed`.
- **Yeni:** `agent_core/safety/minor_gate.py` — `MinorGate` (karar), `MinorCaseContext`
  (vaka), `MinorCaseLedger` (kayıt). Koşucu (`runner.py`) bu kilidi politika
  kapılarından **önce**, küresel ve istisnasız uygular: kasa açık olsun olmasın,
  env bayrağı açık olsun olmasın hiçbir yetenek atlayamaz. Kasa hâlâ üstündür
  (onaylı vakada kasa kapalıysa yine koşmaz).
- **Kayıt:** onaylanan ve reddedilen her deneme `memory/ledger/minor-cases.jsonl`
  dosyasına yazılır. Hedefin **ham kimliği dosyaya girmez** (sha256 hash);
  zaman damgası, gerekçe uzunluğu, onaylayıcılar, vaka tipi saklanır.
  `memory/ledger/` `.gitignore`'a eklendi (kayıt depoya girmez).
- **Kilit testleri (yeni):** `tests/unit/test_minor_gate_faz0.py` — 14 test:
  her şartın tek tek engellediği, dört şart tamamken istisnanın çalıştığı,
  kayıtlı **her** yeteneğin çocuk kilidini atlayamadığı, kasanın hâlâ üstün
  olduğu, yetişkinde hiçbir engel olmadığı, kaydın ham kimlik yazmadığı.
- **Tüzük:** yeni **Madde 4/A — Çocuk Kırmızı Çizgisi** (8 bent). Kısa forma
  "TEK KIRMIZI ÇİZGİ: ÇOCUK" satırı eklendi. Karar belgesine **K4** eklendi;
  §9'da Y2 satırı "yetişkin rızası yok → yerine çocuk kilidi" olarak güncellendi.
- **Ölçüm:** `pytest tests/unit` — 58 failed / 1145 passed → 58 failed /
  **1159** passed (+14). **Yeni düşüş yok.**

## Unreleased — 2026-10-05 — DÜZELTME: hedef rızası/yaş kapısı KALDIRILDI

- **Ürün sahibi kararı:** Pineal bir gözlem aracıdır; **rıza makamı hedef değil
  OPERATÖRDÜR.** Önceki turda koyduğum "rıza kaydı olmayan hedefte analiz
  başlamaz" ve "yaş kapısı" kuralları **kaldırıldı.** Sistem, operatörün kendi
  koyduğu kural dışında engel çıkarmaz. Benim uygulamaya kısıtlama koyma
  yetkim yoktu — hatalı bir karardı.
- **Kod:** `consent` kapısı `PolicyKernel`'den ve üç kimlik yeteneğinden
  (`sensor.identity.maigret`, `sensor.identity.holehe`, `extractor.identity.socid`)
  çıkarıldı. Artık `consent` **bilinmeyen kapı** sayılır ve fail-closed
  reddedilir — yani kimse arkadan geri getiremez. Kalan kapılar:
  `vault` (operatörün kendi mandalı), `budget`, `rate`, `ENABLE_*`.
- **Tüzük (Madde 4) yeniden yazıldı:** "Kasa ve rıza" → **"Kasa: yetki
  operatördedir"**. Yeni hükümler: (1) kasa mandalı operatörün iradesidir;
  (2) karar mercii operatör — hedef/sensör/derinlik/sıklık; (3) hedef rızası
  veya yaş kapısı diye bir şey yoktur, eklenmesi tüzük ihlalidir; (4) koşular
  engel değil **operatörün kendi kaydı** olarak tutulur; (5) silme her an
  operatörün elindedir, otomatik saklama engeli yoktur. Kısa form (duvar yazısı)
  güncellendi.
- **Karar belgesi:** §10 K1 "İPTAL EDİLDİ" olarak işaretlendi; §9 boşluk
  matrisinde Y2 satırı "kaldırıldı" olarak değiştirildi; Faz 1 başlığındaki
  rıza şartı kaldırıldı; K1/K2/K3 kapıları `{"vault","rate","ENABLE_X_SENSOR"}`
  oldu; §5.8 kısıtlı yetenekler maddesi "yalnız operatörün kendi kimliğiyle,
  ek izin yok" olarak yeniden yazıldı; K3 karma kapısındaki "rıza" ifadesi
  "operatör" ile değiştirildi.
- **Test:** rıza testi kaldırıldı, yerine **"hedef rıza kapısı geri gelmesin"**
  testi eklendi (`test_no_consent_gate_exists`, `test_person_data_capabilities_carry_vault_gate`).
- **Ölçüm:** `pytest tests/unit` — 58 failed / 1145 passed. **Yeni düşüş yok.**

## Unreleased — 2026-10-05 — TÜZÜK v2 + üç politika kararının kilitlenmesi

- **Tüzük (yeni, yürürlükte):** `docs/PINEAL_TUZUK.md` — **ATLAS PINEAL TÜZÜĞÜ v2**,
  10 madde. Nedeni (Madde 0): sistem kurulurken tek işi "bir insanı analiz et,
  karşısındakiyle tartıya koy, uyuyorlar mı?" idi; sistem o işten büyüdü.
  **Uyum / ilk temas / rezonans artık sistemin TANIMI değil, SAHALARINDAN BİRİDİR**
  (Madde 9). Yeni tanım: *kamuya açık kaynaklar üzerinde çalışan adli gözlem ve
  doğrulama istasyonu.* Eski 4 dokunulmaz ilke tüzüğün Madde 1–4'ü olarak korunur
  (ilke değişmedi, bağlam büyüdü). Yasaklar (Madde 8) ve kısa form (duvar yazısı)
  eklendi. `README.md` §1 ve `ARCHITECTURE.md` bileşen haritası tüzüğe bağlandı.
- **Kilitlenen üç politika kararı** (karar belgesi §10):
  - **K1 · Rıza/yaş kapısı ZORUNLU** → Faz 5'ten **Faz 1'e** çekildi. Rıza kaydı
    olmayan hedefte hiçbir kişi-verisi yeteneği koşmaz; reşit olmayan şüphesinde
    `halted_consent` + gerekçe. `A†` sınıfı yetenekler bu kapı açılmadan açılamaz.
  - **K2 · Platform sensörleri operatörün KENDİ hesabıyla** (X/twscrape dâhil):
    kapılar `{"vault","consent","rate","ENABLE_X_SENSOR"}`; kimlik bilgileri
    log/telemetri/kanıt/rapora sızamaz; anonim-taklit, kiralık hesap havuzu ve
    imza kırma yasak (Tüzük Md.5). Hesapsız ücretsiz yollar (SearXNG, public-web)
    birincil kalır.
  - **K3 · Yerel jüri öne alındı** (donanım mevcut): Faz 8, Faz 2'nin hemen ardına
    **paralel hat** olarak alındı — yerel 3'lü jüri, maliyet 0, veri makineden
    çıkmaz; yerel model yoksa dürüst `UNAVAILABLE` (buluta sessiz düşüş yok).
- **Kod — tüzük yaptırımı:** kişi verisi işleyen tüm yetenekler artık
  `vault` + `consent` kapılarını zorunlu taşır (`sensor.identity.maigret`,
  `sensor.identity.holehe`, `extractor.identity.socid`). Bunu koruyan 3 yeni
  test eklendi (tüzük ↔ kod bağı).
- **Davranış düzeltmesi (önemli):** `PolicyKernel` kapıları artık **alfabetik
  değil öncelik sırasına göre** değerlendirir:
  bilinmeyen kapı → kasa → rıza → bütçe → hız → env bayrakları. Önceden
  `ENABLE_*` bayrakları alfabetik olarak önce geliyor ve **kasa kilidi ihlali
  "gate_disabled" olarak maskeleniyordu** (Tüzük Md.4.1 ihlali). Artık kasa
  kilitliyken sebep her zaman `vault_locked` olur.
- **Ölçüm:** `pytest tests/unit` — önce 58 failed / 1113 passed, sonra
  58 failed / **1145** passed (+32). **Yeni düşüş yok.**

## Unreleased — 2026-10-05 — FAZ 0: Capability Spine + 325 depo karar ağacı

- **Karar belgesi (yeni):** `docs/reports/YILDIZ_DEPO_KARAR_AGACI_2026-10-05.md`.
  325 yıldızlı depo, 8 kapılı karar ağacından (felsefe → zarar → kanıt mührü →
  rıza/hukuk → lisans → ayak izi → benzersizlik → birleşme → bakım) geçirildi;
  her biri `E / A / İ / T / R / MEVCUT` hükümlerinden birine bağlandı
  (17 entegrasyon + 51 adaptör + 191 ilham + 16 erteleme + 43 red + 7 mevcut).
  Şunlar açıkça REDDEDİLDİ ve §5'e gerekçeleri yazıldı: karanlık ağ tarayıcıları
  (TorBot, darkfox, robin…), ihlal/şifre verisi (WhatBreach, pwnedOrNot, GHunt),
  ses/yüz klonlama (RVC, GPT-SoVITS, facefusion, Deep-Live-Cam…), jailbreak ve
  sızdırılmış prompt külliyatı (L1B3RT4S, CL4R1T4S, G0DM0D3, heretic…),
  filtresiz üretim ve otomatik mesaj gönderimi (postiz-app).
- **Kod (Faz 0 omurgası — yeni paket `agent_core/capabilities/`):**
  - `base.py`: `CapabilityKind`, `Availability`, `CapabilityContext`,
    `CapabilityResult`, `Capability` protokolü, `BaseCapability` ve
    `make_evidence()` (kanıt mührü: boş içerik/kaynak adı kabul edilmez).
  - `policy.py`: `PolicyKernel` — `vault / consent / budget / rate / ENABLE_*`
    kapıları. **Bilinmeyen kapı = ret** (fail-closed); `rate` durumu bilinmiyorsa
    ret. Çekirdek hiçbir ortam değişkenini kendisi okumaz (durum `PolicyState`
    ile verilir).
  - `registry.py`: `CapabilityRegistry` — yetenek envanterinin TEK kaynağı.
    Kimlik sözdizimi, tür ve sözleşme kayıt anında doğrulanır; aynı kimlik ikinci
    kez kaydedilemez. `status()` UI/telemetri için makine-okunur sebep döner.
  - `runner.py`: `CapabilityRunner` — tek geçit: çöz → politika → kullanılabilirlik
    → koşu (+timeout). Bilinmeyen yetenek/kapı reddi/hatası **istisna değil,
    0 kanıt + makine-okunur sebep** üretir; hiçbir adımda kanıt uydurulmaz.
  - `adapters_osint.py`: mevcut `maigret` / `holehe` / `socid` tarayıcılarını
    sözleşmeye bağlayan ilk üç adaptör (kanıt üretimi + `payload` geçişi).
- **Kilit:** `tests/unit/test_capability_spine_faz0.py` (29 test): registry tek
  kaynak ve tekrar-reddi, bilinmeyen kapıda fail-closed, kasa kilidi, timeout ve
  istisnada 0 kanıt, sözleşme ihlali reddi, kanıt şeması (`ev_` kimliği),
  adaptör ↔ eski tarayıcı **eşdeğerlik** testleri (Faz 0.2 taşıması bitene kadar
  çift-kaynak sapmasını önler).
- **Ölçüm:** `pytest tests/unit` — değişiklikten ÖNCE 58 failed / 1113 passed,
  SONRA 58 failed / 1142 passed (+29). **Yeni düşüş yok.** (58 failure, sandbox
  ortamında eksik opsiyonel bağımlılıklardan — playwright/maigret/vision —
  kaynaklanan önceden var olan toplama/koşu hatalarıdır; bu değişiklikle ilgisiz.)
- **Kapsam dışı (bilinçli):** Faz 0.2 — `backend/api.py` ve `osint_investigator`
  içindeki eski doğrudan çağrıların bu adaptörlere taşınması. Taşıma yapılana
  kadar eşdeğerlik testleri iki yolun aynı dürüst sonucu verdiğini kanıtlar.

## Unreleased — 2026-09-26 — A-KAPANIŞ: Verifier → DepthReport izlenebilirliği

- **Ölçülen kusur (A1 CONTROL/TREATMENT diff):** DepthAnalyst, prompt'taki hakem
  `evidence_quote`'unu birebir alıntılayıp çelişki üretiyordu; `quote_guard`
  korpusu yalnız profil/görsel/timing/public_web metinlerinden oluştuğu için bu
  KANITLI çelişki "uydurma alıntı" sayılıp imha ediliyordu
  (`dropped_fake_quote=1`, `contradictions=[]`). Geriye yalnız `reality_rationale`
  kalıyor; onda da hangi `claim_id`'nin kararı değiştirdiği izlenemiyordu.
- **Düzeltme 1 — `agent_core/services/quote_guard.py`:** yalnız KESİN statülü
  (DOĞRULANDI/YALAN/ÇELİŞKİLİ) `bio_extracted` hakem alıntıları korpusa girer.
  Güvenlik gerekçesi: AutonomousVerifier kanıt alanlarını SADECE kanıt
  kapısından geçen oydan doldurur (url ∈ arama sonuçları + alıntı kaynakta
  birebir + destek oranı); BİLİNMİYOR/sözlük-dışı statü, kimliksiz kayıt,
  `canonical_observation_checks` ve çağıran-enjekte `verifications`
  (executor görev başında siler) çıpa OLAMAZ. `verifications` yoksa korpus
  BİREBİR eski hâli.
- **Düzeltme 2 — `DepthFinding.source_claim_id / verification_status /
  verification_link_basis` + `DepthReport.verification_trace`:** bağ
  deterministik kurulur — (a) LLM'in yazdığı `source_claim_id` hakemin ürettiği
  bir kimlik değilse bağ düşer (`rejected_claim_ids`), (b) kimlik yoksa ayakta
  kalan alıntı bir hakem alıntısıyla eşleşiyorsa `quote_match` ile bağlanır,
  (c) `verification_status`'u YALNIZ kod yazar (LLM statüsü bağ yoksa silinir,
  varsa hakem kaydıyla ezilir). Rapor düzeyi iz: `claims_available`,
  `quote_anchors`, `linked_findings[]`, `claim_ids_used[]`,
  `rationale_claim_ids[]`, `rationale_anchored_to_verification`.
  Executor log satırı: `HAKEM İZİ: n bulgu … kimliğe bağlı`.
- **Kilit:** `tests/unit/test_depth_verification_trace.py` (A1 CONTROL vs
  TREATMENT alan-diff'i kalıcı test) + `tests/integration/
  test_depth_verification_trace_executor.py` (executor içinde WRITE→READ→USE→
  ALTER→FINAL; negatif kol: enjekte `verifications` çıpa olamaz).
  Tam paket: 1410 passed / 25 failed — 25'i değişiklik öncesiyle birebir aynı
  (opsiyonel OSINT bağımlılıkları maigret/holehe/socid/invisible_playwright +
  uvicorn bayrağı; bu değişiklikle ilgisiz).
- **Kapsam dışı (bilinçli):** B6 legacy kolunda (`PINEAL_ENABLE_CANONICAL_
  MESSAGE_CONTEXT` kapalı) PatternInterrupt `target_analysis`'i ham okur;
  bu deneyin kontrol koludur, varsayılanı değiştirmek ayrı karar.

## Unreleased — 2026-09-18 — C8: decision_config.yaml ÖLÜ ANAHTAR TEMİZLİĞİ

- **[C8] `config/decision_config.yaml` içinden 4 ölü anahtar kaldırıldı:**
  `pipeline.default.require_data_confidence`, `agents.mirror_truth.min_final_confidence`,
  `agents.mirror_truth.critical`, `agents.osint_investigator.fallback_enabled`.
  **Ölçüm:** `grep -rn` (agent_core/, backend/) → bu isimlerin hiçbiri
  `config_loader.py` dışında hiçbir yerde okunmuyor; `config_loader.py` de
  yalnızca `min_data_score / min_llm_confidence / graceful_degradation /
  field_weights / empty_list_penalty` + `pipeline.critical_agents` okuyor.
  `DecisionConfig.load()` çıktısı önce/sonra JSON-diff: tüketilen alanlarda
  fark YOK (davranış aynı).
  **Karar gerekçesi (kaldır, bağlama):**
  - `require_data_confidence`: data_confidence sözleşmesi zaten KOŞULSUZ
    uygulanıyor (`decision_engine._run_bears_evidence` + `_unavailable_reasons`);
    bir "kapatma anahtarı" bağlamak kanıt kapısını yumuşatma yolu açar.
  - `critical: true`: kritik ajanların TEK kaynağı `pipeline.critical_agents`
    (decision_engine.py:82, task_executor.py ×6). İkinci bir bayrak ikili
    kaynak = sapma riski ([009] duplication dersi).
  - `min_final_confidence`: UncertaintyEngine tek eşik (`min_llm_confidence`)
    kullanıyor; ikinci bir "final" eşik tasarlanmış bir katman değil.
  - `fallback_enabled`: OSINT fallback'i `fallback_reason` alanıyla dürüst
    raporlanıyor, kapatılabilir bir davranış değil.
  **Kilit:** `tests/unit/test_config_contract.py::test_decision_config_has_no_dead_keys`
  loader'ın okuduğu anahtar kümesini YAML'a karşı doğrular; mutasyon
  (`critical: true` geri eklenince) → 1 failed, geri alınca yeşil.
  `test_critical_agents_single_source_is_pipeline_list` mirror_truth/passion_mapper'ın
  listede kalmasını kilitler.

## Unreleased — 2026-09-06 — S1: PROD SPEND-CAP FAIL-CLOSED + N7 DOKÜMAN

Kapanış kararı (üretim onayı) ile kapatılan son açık madde.

- **[S1] Production + spend cap 0/tanımsız → ARTIK AÇILIŞ REDDİ (fail-closed).**
  Runtime enforce zaten var (`llm_gateway.py:630-634` cap>0 iken reddetmek;
  `:670-673` cap≤0 → SINIRSIZ), ama production'da cap 0/tanımsız kalırsa
  enforce devre dışı kalıyordu ve tek sinyali /health "SPEND_CAP_UNLIMITED"
  degraded bayrağıydı — P2-10 sınıfı (production env eksikliği → tehlikeli
  varsayılan). `security_posture()` artık production + cap≤0 →
  `SecurityConfigurationError("PRODUCTION_SPEND_CAP_REQUIRED")`; lifespan
  bunu `CRITICAL` + raise ile açılış REDDİ'ne çevirir
  (`backend/api.py:121-124`) — aynen `PRODUCTION_AUTH_REQUIRED`
  (P2-10) ile aynı mekanizma. Geliştirme ortamı etkilenmez (cap 0 = kendi
  hesabınız). Canlı kanıt: prod+cap0 → uvicorn exit 3, log
  "PRODUCTION_SPEND_CAP_REQUIRED ... Application startup failed. Exiting.";
  prod+cap50 → boot, /health `ready` + `spend_cap_unlimited: false`.
  Testler: `test_production_without_spend_cap_cannot_start`,
  `test_production_missing_spend_cap_env_cannot_start`,
  `test_development_without_spend_cap_still_starts`
  (test_security_hardening.py) + `test_spend_cap_unlimited_in_production_
  refuses_to_start` (test_health_degraded.py — eski degraded-özeti testinin
  S1 sözleşmesiyle değiştirilmiş hali). Mutasyon: gate silinince 3/3 test
  KIRMIZI (dev testi yeşil kalır — kapı production-only, doğru).
  `SPEND_CAP_UNLIMITED` degraded bloğu (api.py:85-107) savunma derinliği
  olarak yerinde bırakıldı: gate'in arkasında ikinci bir kat.
- **[N7] Rate-limit kimlik modeli .env.example'de DOKÜMANTALENDİ.**
  Kimlik = `sha256(presented_token or client_ip or "unknown")[:16]`
  (api.py:247-253): geliştirmede IP → aynı IP arkasındaki kullanıcılar
  tek kovaya girer (canlı ölçüm R4: 12 istemci/1 IP → 5×200 + 7×429);
  production'da token varsa istemci token kullanıp kovasını kendine alır.
  `.env.example` PINEAL_TOKEN bloğu altına açıkça yazıldı.

## Unreleased — 2026-09-06 — ROUND 3: N1-N6 ARTIK MADELERİ (3fc89fc üzerine)

Bağımsız doğrulama turu R1-R6+F3 çekirdeğini doğruladı; 6 artık madde
(N1-N6) kapatıldı. Her fix önce canlı ölçümle doğrulandı (önce/sonra),
`tests/audit/test_round3_residue_findings.py` (16 test) ile korunuyor ve
**mutasyon testiyle** kanıtlandı (8/8 mutasyon KIRMIZI).

- **[N1] Hayalet görev + GİZLİ ENUM HATASI.** `active_tasks` tavan trim'i
  en eskiyi durum gözetmeksizin siliyordu (ölçülen: 300 aktiften 44 hayalet).
  Trim artık YALNIZ terminal kayıtlara düşer; aktifler sessizce ASLA silinmez.
  Aktif tek başına tavanı aşıyorsa oda "doymuş" sayılır: `/api/initiate`
  → **503 ACTIVE_TASKS_FULL**, ASPASIA dispatch → None → gateway
  `accepted=False, reason="dispatch_rejected"` (eski kod dispatch=None'i
  `accepted=True + task_id=None` ile "dispatched" kaydediyordu — yalan kabul).
  **Canlı testte çıkan GİZLİ hata:** `PipelineStatus` str-mixin enum'da
  Python 3.11'de `str(uye)` → `"PipelineStatus.COMPLETED"`; eski
  `str(snap.status).lower()` karşılaştırması GERÇEK TaskSnapshot'larda ASLA
  terminal eşleştiremiyordu → retention trim'i canlıda hiç çalışmıyordu
  (üniteler string-tabanlı sahte sınıf kullandığı için yeşildi). Yeni
  `_snapshot_status()` `.value` üzerinden gider; regresyon testleri GERÇEK
  modeli kullanır. Ölçüm: 300 terminal+10 aktif → 256 (10 aktifin TAMAMI
  korunur); 300 aktif → 0 silme; terminal yoğunluğu doyma YARATMAZ.
- **[N2] RecursionError → kalıcı 500.** `_read_learnings_safe` catch
  tuple'ına `RecursionError` eklendi: 60.000 seviyeli (geçerli ama derin)
  `learnings.json` artık quarantine edilir → 200 (önce: 500 ×N, dosya
  yerinde kalıyordu; ölçüldü).
- **[N3] Yedek birikimi sınırlı.** `learnings.json.corrupt.*` / `.schema.*`
  yedekleri `PINEAL_LEARNINGS_BACKUP_KEEP` (5) son yedekle sınırlı; en eski
  fazlası silinir (önce: 20 olay → 20 dosya; sonra: 20 olay → 5 dosya).
- **[N4] Host substring → tam eşleşme.** `extract_username` host kontrolü
  `"instagram.com" in host` (substring) idi → `notinstagram.com`,
  `www.instagram.com.evil.com`, `evilinstagram.com` kabul ediliyordu
  (3/20 adversarial URL). Yeni `_is_instagram_host`: `host == "instagram.com"`
  veya `host.endswith(".instagram.com")` (www dahil tüm meşru alt alanlar).
  Ölçüm: 20/20 adversarial URL doğru (önce 17/20).
- **[N5] Doküman:** R3 maddesine `ChatPayload.target_message ≤ 32.000`
  davranış değişikliği eklendi (422; önceki turda belgelenmemişti).
- **[N6] Doküman rotu:** `test_production_audit_findings.py` başlığındaki
  stale "AÇIK/xfail" listesi güncellendi (0 xfail gerçeği); CHANGELOG'daki
  "832 passed"/"%84.66"/"19/19" satırları DÜZELTİLMİŞ değerlerle (842/5/2/9,
  %85.04, 18/19) değiştirildi, orijinal iddialar "alıntılanmasın" notuyla
  alıntı bloğuna itildi.

#### Doğrulama (bu turun, ölçülmüş)
CI'nın birebir komutu (`ci.yml` backend job) → **895 passed, 2 skipped,
0 failed, 0 xfailed** (önceki tur: 879; +16 = bu turun regresyon testleri) ·
coverage **%85.13 ≥ %80** · ruff → temiz · mutasyonlar 8/8 KIRMIZI ·
N1/N2/N3/N4 önce-sonra canlı ölçümleri (bkz. üst maddeler).

## Unreleased — 2026-09-06 — 3. GÖZ DENETİMİ ONARIM TURU (bağımsız denetim, 2026-09-06)

Bağımsız denetim (F1–F17 bulgu, R1–R8 risk sıralaması) kapatılan bulguları
kod + mutasyon testiyle doğruladı. Bu tur denetimci önceliğiyle sıralandı:
**R1 → R2 → F3 → R3/R4/R5/R6**. Her onarım `tests/audit/test_auditor_round2_findings.py`
(yeni) + mevcut audit testleri içinde **mutasyon testiyle doğrulanmış** regresyon
testiyle korunuyor (10/10 mutasyon KIRMIZI; 1 mutasyon test yarışından
kurtarıldı: `room['events']` testi artık gönderim katmanını senkron çağırır).

- **[R1] Oda-özel sözlüklerin süresiz büyümesi kapatıldı** (ölçülen alt sınır:
  2000 görev/oda → 4.6 MB; gerçek görev ~30–60 event ile 50–100 KB/görev;
  WS'li oda evict'ten muaf = ölümsüz oda; P0-2/P0-5 deseninin üçüncü tekrarı).
  - `TaskLifecycleRegistry`: run başına `last_activity`; throttled (30 sn)
    `sweep()` — terminal run retention dolunca düşer (varsayılan 1800 sn,
    `PINEAL_LIFECYCLE_RETENTION_SECONDS`, taban 60); ACTIVE run yalnız
    `mission_tasks`'ta DEĞİLSE ve stale ise düşer. Boyut artık
    "retention × görev hızı" ile sınırlı, toplam görev sayısı ile değil.
  - `room["active_tasks"]`: terminal snapshot retention + sert tavan
    (`PINEAL_ROOM_ACTIVE_TASKS_CAP`, 256; en eski terminal önce düşer).
  - `room["events"]`: **ölü yapıydı** (append-only, okuyucusu yok — grep ile
    doğrulandı) → append KALICI SİLİNDİ.
  - `room["interventions"]`: sert tavan (`PINEAL_ROOM_INTERVENTIONS_CAP`, 512).
  - Pruning tek hizada: `get_room`/`broadcast_event`/`broadcast_result`/
    `broadcast_snapshot` → `_prune_room_stale_state` (oda başına 30 sn throttle;
    kalan çağrılar 1 float karşılaştırması).
- **[R2] Compose fail-closed PINEAL_ENV sabiti.** `docker-compose.yml` artık
  `PINEAL_ENV=${PINEAL_ENV:-production}` explicit taşır (env_file, imaj ENV'ini
  ezemiyor artık); `.env.example` içindeki AKTIF `PINEAL_ENV=development` satırı
  amacılı yorumlandı (compose interpolation .env'den okurdu → development
  sızması). Reponun kendi "cp .env.example .env" akışı artık production
  default'ını korur; yerel geliştirme açık seçimle (baslat.bat otomatik,
  compose için bilinçli PINEAL_ENV=development). Sözleşme:
  `tests/unit/test_compose_env_contract.py` (yeni).
- **[F3/W1–W4] Frontend-UI bridge TAMAMLANDI** (5 kırmızı sözleşme testi yeşile
  döndü; önceki turun "UI köprüsü" iddiası PANELDE yoktu — yalnız `initiate()`
  çağrıyordu; ölçülen: 18/19). `UnifiedCompactPanel.svelte`:
  - `sendMessage()`: ASPASIA serbest metin ÖNCE `/api/aspasia/command`
    (`accepted && task_id` → `taskStatus` görev kartına bağlanır); yoksa
    chat fallback (`/api/aspasia/chat`) — mesaj kaybı yok.
  - Forensic modallar GERÇEK backend anahtarlarını okur: timing →
    `night_share`/`peak_hour`/`median_drift_hours`; takipçi → `verdict_code`
    (+verdict/engagement_rate/expected_rate_range/data_completeness).
    Uydurma anahtarlar (`night_owl_score`, `bot_probability`, …) dosyadan
    kalktı (testler "must-not-contain" ile korur).
  - Yeni 7. forensic modal **RESONANCE**: `runs.resonance_calc.output_summary`
    → `compatibility_score`/`recommended_approach`/`red_flags`.
  - Agent kartları `run.output_summary._provenance.call_id` gösterir
    (uydurma satır değil; boşsa "—").
  - Ek: mevcut `{$isSending}` store-sözdüzgüsü hatası düzeltildi
    (`isSending` düz boolean; svelte-check 1 error → 0).
  - `npm run check` → 0 error · `npm run build` → yeşil (84.6 kB js / 31 kB gzip).
- **[R3] Identifier uzunluk sınırı eksik giriş noktalarına taşındı.**
  `validate_identifier` regex'i uzunluk SINIRLAMIYORDU: `ChatPayload.task_id`
  (gövde, sınırsız), `/api/tasks/{id}/cancel|halt` (path, doğrulamasız) —
  artık `PINEAL_MAX_TASK_ID_LENGTH` (128): gövde `Field(max_length)`,
  path `Path(max_length)` → 422; biçim `validate_identifier` → 400
  `INVALID_TASK_ID` (DELETE sözleşmesiyle eş); `reason` ≤ 500 → 400.
  `DELETE /api/tasks/{id}`'e de uzunluk kontrolü eklendi.
  **Davranış değişikliği (N5, bu round belgelendi):** aynı turda
  `ChatPayload.target_message`'a `Field(max_length=32_000)` eklendi —
  32.001 karakterden uzun mesaj artık **422** (ölçüldü: 32.001 → 422,
  100 → 200). Gerekçe: sınırsız gövde alanı, DialogueManager oturum
  sözlüğüne ve LLM promptuna aktığı için bellek/prompt şişirme yüzeyiydi;
  32.000 normal sohbet mesajı için geniş paydır.
- **[R4/P1-6] `extract_username` yalnız profil URL'si.** `/p/…`, `/reel/…`,
  `/explore/tags/kedi/`, `/accounts/login/`, host URL'leri artık "" üretir ve
  `scrape_instagram` kazımayı başlatmaz (`InsufficientEvidenceError`).
  Kurallar: tek path segmenti, Instagram hostu, rezerv segment yasağı
  (p/reel/explore/…), `^[A-Za-z0-9._]{1,30}$`, nokta kuralları. 9 xfail (6
  parametre) işaretten düşürüldü.
- **[R5/P2-9] Bozuk `learnings.json` → kalıcı 500 YOK.** `/api/override`:
  bozuk/şemasız dosya `.corrupt.<ts>`/`.schema.<ts>` yedeklenir, boş listeden
  devam edilir; yazım **atomik** (tmp+fsync+replace) → yarım dosya bir daha
  oluşamaz. Yanıt `quarantined` yolunu taşır. 2 xfail işaretten düşürüldü.
- **[R6/P1-7] Anti-halüsinasyon kapısı üretimde.** `scrape_instagram` kazıma
  sonrası `check_scrape_confidence` çağırır; `PINEAL_MIN_SCRAPER_CONFIDENCE`
  (0.6) altında `InsufficientEvidenceError` → görev HALT (düşük güvenli
  profil işleme sokulmaz). 1 xfail işaretten düşürüldü.
- **CHANGELOG düzeltmeleri:** 09-04 turundaki "832 passed" doğrulama bloğu ve
  09-05 turundaki "19/19" satırı ölçülmüş değeri EŞLEMEMEKTEYDİ (bağımsız
  denetimde 842 passed / 5 failed / 2 skipped / 9 xfailed ve 18/19 ölçüldü;
  5 kırmızı = bu turda kapatılan F3 frontend sözleşme testleri). Eski değerler
  aşağıda DÜZELTME NOTU ile işaretlendi.

#### Doğrulama (bu turun, ölçülmüş)
`ruff check .` → temiz · `pytest tests/ -q` → **879 passed, 2 skipped,
0 failed, 0 xfailed** (önce: 842/5/2/9) · `npm run check` → 0 error ·
`npm run build` → yeşil · mutasyon testleri 10/10 KIRMIZI (bkz. üstte).
2 skipped = çevre-skip'leri (LLM/playwright gerektiren, denetimden önce de
aynıydı).

## Unreleased (post-rc.2) — 2026-09-04

### ÜRETİM DENETİMİ ONARIM TURU (docs/reports/PRODUCTION_AUDIT_2026-09-04.md) — 7 bulgu kapatıldı
Denetim 10 kusur buldu; bu tur ilk 6 önceliği + bir ek boşluğu kapattı.
Her onarım `tests/audit/test_production_audit_findings.py` içinde **mutasyon
testiyle doğrulanmış** bir regresyon testiyle korunuyor (bkz. aşağıda).

- **[P2-10] Kimlik doğrulama artık FAIL-CLOSED.** `_is_production()` eskiden
  yalnızca `{"production","prod"}` değerlerini üretim sayıyordu; `PINEAL_ENV`
  unutulduğunda (en olası dağıtım hatası) tüm `/api/*`, `/v1/*` ve `/ws/*`
  kimlik doğrulamasız açılıyordu. Artık yalnızca açık bir geliştirme adı
  (`development|dev|local|localhost|test|testing|ci`) geliştirme sayılır;
  boş/yazım-hatalı/tanınmayan her değer üretim kabul edilir ve `PINEAL_TOKEN`
  zorunlu olur. `.env.example` ve `baslat.bat` güncellendi; Railway/Vercel
  etkilenmiyor (ikisi de `Dockerfile` üzerinden `PINEAL_ENV=production` devralıyor,
  `tests/unit/test_dockerfile_contract.py` bunu sözleşmeye bağlıyor).
- **[P0-1] Redaksiyon 31× hızlandı** (67.8 ms → 2.20 ms / 900 string; 200 telemetri
  mesajı 13.60 s → 0.43 s). İki neden vardı: `_environment_secret_values()` her
  metin alanı için yeniden çalışıyordu (900 env taraması) ve her sır için ayrı
  `str.replace` geçişi yapılıyordu. Çözüm: sır listesi `redact_structure` başına
  BİR kez toplanıp özyinelemeye taşınıyor; tüm sırlar + genel kalıplar tek
  derlenmiş alternation regex'inde birleşiyor (sır kümesiyle önbellekli).
  Genel `(?i)` bayrakları kapsamlı `(?i:...)` grubuna taşındı — aksi halde
  alternation ortasında `re.error` üretiyordu. **11/11 girdide çıktı birebir aynı.**
- **[P0-2] `ResponseCache` disk sızıntısı kapatıldı.** Süresi dolan satırlar
  yalnızca yok sayılıyor, hiç silinmiyordu. Artık: `get()` rastladığı süresi
  dolmuş satırı anında siler; periyodik `prune()` TTL + satır tavanı
  (`PINEAL_CACHE_MAX_ROWS`, varsayılan 50.000) uygular; açılışta bir kez buda
  çalışır. **İlk onarımın boşluğu çapraz denetimde yakalandı:** budama yalnızca
  yazım SAYISINA bağlıydı (her 256), düşük trafikte eşik hiç aşılmıyordu →
  10 satır süresiz diskte kalıyordu. Tetikleyici ZAMAN temelli yapıldı
  (`PINEAL_CACHE_PRUNE_INTERVAL_SECONDS`, varsayılan 900 s) ve her `get`/`put`
  tek float karşılaştırmasıyla kontrol ediyor.
- **[P0-6] `ResponseCache` artık event loop'u bloke etmiyor.** Her `get`/`put`
  yeni bir `sqlite3.connect()` açıyordu (ölçülen: 300 okuma = 28.6 ms kesintisiz
  loop blokesi). Çözüm: tek paylaşılan bağlantı (`check_same_thread=False` +
  `threading.Lock`), `PRAGMA journal_mode=WAL` + `synchronous=NORMAL` +
  `auto_vacuum=INCREMENTAL`, ve gateway tarafında `asyncio.to_thread`.
  Ölçüm: loop blokesi **28.59 ms → 2.08 ms** (bağlantı yeniden kullanımı),
  `to_thread` ile medyan gecikme **0.59 ms**. PRAGMA sırası sözleşmeye bağlandı:
  `journal_mode=WAL` önce çalışırsa `auto_vacuum` sessizce 0 kalıyor.
- **[P0-4] `app.state.rooms` için TTL eviction + tavan + kimlik doğrulama.**
  Her farklı `client_id` kalıcı bir oda yaratıyordu (ölçülen: 300 farklı
  `client_id` → 300 tam executor + sender task; eviction yok). Artık:
  `PINEAL_ROOM_TTL_SECONDS` (1800 s) boşta kalan odaları geri kazanır — aktif
  görevi veya WebSocket'i olan oda ASLA dokunulmaz; `PINEAL_MAX_ROOMS` (512)
  tavanı aşılınca `RoomCapacityExceeded` → **503** (500 değil, geçici hata);
  `client_id` biçim VE uzunluk doğrulanır (`PINEAL_MAX_CLIENT_ID_LENGTH`, 64 —
  `validate_identifier` regex'i uzunluk sınırlamadığı için 5 KB'lık anahtar
  kabul ediliyordu). Kapanış yolu da aynı `_close_room` sözleşmesini kullanıyor.
- **[P0-5] `_rate_buckets` bellek sızıntısı kapatıldı** (ölçülen: 5000 farklı
  kimlik → 5000 kalıcı deque). `_sweep_rate_buckets` önce kesinlikle süresi
  dolmuş/boş kovaları siler, tavan hâlâ aşıldıysa EN ESKİ (LRU) kovaları düşürür;
  tavan `PINEAL_MAX_RATE_BUCKETS` (100.000). **Ölü kod silindi:** boşalan kovayı
  `rate_limit` içinde silmek hiçbir işe yaramıyordu — izin verilen her çağrı
  hemen `append` ile anahtarı geri koyuyordu (mutasyon testi bunu kanıtladı:
  satırı kaldırmak hiçbir testi kızartmadı).
- **[P1-18a] Hız sınırı kimliği istemci kontrollüydü — KRİTİK.** Middleware
  hız sınırını sunucudan türetilen `identity_hash` ile kurarken üç handler
  (`/api/initiate`, `/api/aspasia/command`, `/api/aspasia/chat`) istemcinin
  gövdede gönderdiği `client_id`'yi anahtar olarak kullanıyordu. Ölçülen:
  aynı `client_id` ile 8 istek → 3/8 429 (sınır çalışıyor); **her istekte
  farklı `client_id` → 200 istek, 0/200 429** — sınır hiç devreye girmiyordu.
  → middleware `request.state.rate_identity` yazar, handler'lar
  `_rate_identity(request)` okur. Kimlik yoksa fail-safe: tüm kimliksiz
  çağıranlar **tek ortak kovayı** paylaşır (sınırsız değil).
  **Davranış değişikliği:** bu üç uçta limit artık *token/IP başına*,
  `client_id` başına değil. Aynı token arkasındaki tüm istemciler 5 görev/60sn
  bütçesini paylaşır; çok istemcili kurulumda `RATE_LIMITS` değerleri
  gözden geçirilmelidir.
- **[P1-18b] 7 `/api/` ucu tamamen hız sınırsızdı** (`/api/vault`,
  `/api/override`, `/api/executor/intervene`, `/api/scraper/authorize-alternative`,
  `/api/tasks*`, `/api/telemetry`, `/api/aspasia/state`). → middleware'e genel
  `api` kovası (300/60sn), **yalnızca mutasyon yöntemleri** için. GET'lerin
  dahil edilmemesi ölçümle karar verildi: tek paylaşımlı kova tüm yöntemleri
  kapsayınca 305 GET aynı kimliğin sonraki POST'larında erken 429 üretti.
- **[P1-18c] `api.py:1229` bare `except:` `CancelledError`'ı yutuyordu.**
  Ölçülen: gerçek `websocket_endpoint` park halindeyken iptal edilince
  `task.cancelled() == False`, görev normal dönüyordu. Kontrol ölçümü
  `except Exception:`'ın **tek başına yetmediğini** gösterdi: iptal durumunda
  websocket odadan düşmüyordu. → `except Exception:` + temizlik `finally:`.
  Onarım sonrası: `CancelledError` yayılıyor **ve** temizlik korunuyor.
- **[test altyapısı] `tests/conftest.py`'ye `_isolate_rate_limit_state` eklendi.**
  `_rate_buckets` süreç genelinde paylaşılan mutable durumdur; anahtar sunucu
  kimliğine geçince testler arası izolasyon kayboldu ve 2 test tam pakette
  kırmızı, tek başına yeşil oluyordu. Her testten önce/sonra temizlenir.
- **[P0-2 v3] Cache süresi artık satırda saklanıyor** (`widest_window` ikizi
  burada da vardı). Satır `created_at` tutuyor ama kendi TTL'ini tutmuyordu;
  süre her okumada güncel `PINEAL_CACHE_TTL`'den yeniden hesaplanıyordu.
  Ölçülen: TTL 7 gün → 1 sn yapınca **7 günlük kayıt 1.2 sn'de yok oluyordu**;
  TTL 1 sn → süresiz yapınca **süresi dolmuş kayıt sonsuza dek yaşıyordu**
  (`prune()` 0 satır). → `expires_at` kolonu + eski db'ler için tek seferlik
  `ALTER TABLE` + doldurma + `idx_rc_expires`.
  **Dikkat (davranış değişikliği):** `PINEAL_CACHE_TTL=0` artık mevcut
  satırları silmez, yalnızca yeni yazılanları anında süresi dolmuş yapar.
- **[P2-13] Sınırsız büyüyen iki sözlük kapatıldı** (desen üçüncü kez çıktı:
  P0-2 `prune`, P0-5 `_sweep_rate_buckets`, şimdi bu ikisi).
  - `canonical_memory._locks` (`defaultdict(asyncio.Lock)`) — ölçülen: 5.000
    sıralı `merge_evidence` → **5.000 kalıcı kilit** (izole 0.80 MB, 167 B/girdi),
    asla silinmiyordu. → `_LockEntry` + bekleyen sayaçlı `_task_lock()`:
    sözlük artık yalnızca AKTİF bekleyeni olan kilitleri tutuyor.
    **Kapanış: 5.000 merge → 0 girdi.** Doğruluk kanıtı: 8 eşzamanlı merge,
    aynı `task_id` → aynı anda en fazla 1 içerde, 0/8 hata; kilit no-op
    yapılırsa **6/8 `FileNotFoundError`** (aynı `.tmp` yolu çakışıyor) —
    kilit gerçekten yük taşıyor.
  - `dialogue_manager.sessions` — ölçülen: 50.000 `start_session` →
    **50.000 kalıcı `DialogueContext` / 58.0 MB** (1.217 B/girdi), asla
    silinmiyordu; üstelik `"Oturum bulunamadı veya süresi doldu"` hatası bir
    süre ima ediyordu ama süreyi uygulayan tek satır kod yoktu.
    → `PINEAL_DIALOGUE_SESSION_TTL_SECONDS` (1800) +
    `PINEAL_MAX_DIALOGUE_SESSIONS` (512), her işlemde kontrol edilen eviction.
    **Kapanış: tavan 100 iken 5.000 → 100; TTL 1 sn iken 200 → 1.**
    Maruziyet `api.py:210` auth middleware + `experimental` hız limiti
    (10/60 sn; ölçülen 10×200 + 5×429) ile sınırlı, ama sızıntı monotondu.
- **[P0-5 v3] `_rate_buckets` — ikiz kusur kapatıldı (çapraz denetim bulgusu).**
  P0-2'deki "eşiğe hiç ulaşılmama" hatasının aynısı buradaydı; üç ayrı kusur:
  - **(a) Zaman temelli tetikleyici yoktu** — süpürme yalnızca tavan
    (100.000) aşıldığında çalışıyordu. Ölçülen: 30.000 tekil anahtar,
    pencereleri dolmuş, **30.000 kova / 26.4 MB süresiz bellekte**.
    → `PINEAL_RATE_SWEEP_INTERVAL_SECONDS` (60 sn) + her çağrıda kontrol
    edilen `_rate_sweep_deadline` (P0-2 ile aynı desen).
  - **(b) Histerezis yoktu → kendi kendine DoS** — tavan-1'e kırpma, her yeni
    isteğin tüm sözlüğü yeniden süpürmesi demekti. Ölçülen: üretim tavanında
    **48-57 ms/istek** → hedef tavanın ~%80'i, **en yavaş istek 0.53 ms**.
  - **(c) Süpürme kovanın kendi penceresini bilmiyordu** — kova adı
    saklanmadığı için "en geniş pencere" (60 sn) kullanılıyordu; (a)+(b)
    onarıldıktan sonra bile 1 sn'lik kova 60 sn bekliyordu. → `_RateBucket`
    (`__slots__ = ("events", "window")`), ayıklama `b.window` ile.
    Sonuç: **30.000 kova / 26.4 MB → 1 kova / 0.9 MB**.
- **[P1-8] Scraper artık event loop'u dondurmuyor.** `_random_delay` senkron
  `time.sleep(2-5 s)` kullanıyordu ve async `scrape_async` içinden çağrılıyordu
  → tek kazıma boyunca tüm süreç (health check, WebSocket, diğer kullanıcıların
  LLM istekleri) donuyordu; 3 denemeli retry'da 15 saniyeye kadar. `async def` +
  `await asyncio.sleep` yapıldı; 5 mevcut testin senkron mock'u `AsyncMock`'a taşındı.
- **Küçük:** `backend/api.py` içindeki fonksiyon-seviyesi `import os` /
  `from fastapi import HTTPException` modül seviyesine alındı; `security.py`'ye
  yapılandırılmış logger eklendi.

#### Onarım doğrulaması: mutasyon testi (14 mutasyon, 0 sahte test)
Her onarım geçici olarak geri alınıp ilgili testin KIZARDIĞI doğrulandı.
Bu tur **iki sahte testi ortaya çıkardı ve düzeltti**:
- `P0-5/test_rate_bucket_count_is_bounded` — `window=0` ile tüm kovalar aşama 1'de
  siliniyor, **LRU tavan kırpma hiç çalışmıyordu**; `overflow = 0` mutasyonu testi
  yeşil bıraktı → pencere uzun tutularak yalnızca LRU yolu zorlanacak şekilde düzeltildi.
- `P0-5/bos-kova` — silinen ölü kodu test ediyordu (yeşil kaldı) → ölü kod silindi,
  gerçek geri kazanım yolu (`_sweep_rate_buckets`) ayrıca mutasyonla doğrulandı.
- `P0-2/acilista-buda` — açılış budaması hiç test edilmiyordu (yeşil kaldı) →
  `test_startup_prune_clears_rows_left_by_previous_process` eklendi.
Ayrıca `P1-8` testinin ilk hâli kaynak metninde `"time.sleep"` arıyordu ve
docstring eşleştiği için kendi kendini kandırıyordu → `inspect.iscoroutinefunction`
+ çağrı noktasında `await` kontrolüne çevrildi.

#### Bu turun sonunda AÇIK kalanlar (2026-09-06 round-2 turunda KAPATILDI)
- **P1-6** `extract_username` profil olmayan URL'yi hedef kullanıcı adı sanıyor
  (`/p/…`, `/reel/…`, `/explore/tags/kedi/` → `kedi`). → 2026-09-06 kapatıldı.
- **P1-7** `InstagramGhostScraper.evaluate_confidence` üretimde HİÇ çağrılmıyor
  (anti-halüsinasyon kapısı ölü kod; testler yeşil olduğu için görünmüyor).
  → 2026-09-06 kapatıldı.
- **P2-9** Bozuk `learnings.json` → `/api/override` kalıcı 500 (atomik yazma yok).
  → 2026-09-06 kapatıldı.

#### Doğrulama (düzeltildi: 2026-09-06 bağımsız denetimi)
`ruff check .` → temiz · `pytest -q` → **842 passed, 5 failed, 2 skipped,
9 xfailed** (d651a7b, 2026-09-06 ölçümü — bu turun gerçek başlangıç durumu;
5 kırmızı test = 09-05 turunun F3 frontend sözleşme testleri, round-2 turunda
kapatıldı; 9 xfail = yukarıdaki 3 açık bulgu, round-2 turunda işaretten
düşürüldü) · CI kapsam kapısı → **%85.04 ≥ %80** (CI aralığı ölçümü).
> **Orijinal tur kaydı — ölçülmüş değeri EŞLEMEZ, alıntılanmasın:**
> "832 passed, 2 skipped, 9 xfailed" ve "CI kapsam kapısı %84.66 ≥ %80"
> ve "tek başarısız test: test_open_interpreter_imports_with_installed_psutil".
> Bağımsız denetim (2026-09-06) bu üç iddianın da doğru olmadığını ölçtü
> (gerçek: 842/5/2/9, %85.04; 5 kırmızı F3 sözleşme testleriydi).

## Unreleased (post-rc.2) — 2026-09-05

### ASPASIA TRUE CHIEF LAYER: amaç taşımı + kanonik sonuç döngüsü + UI köprüsü
- **Goal sözleşmesinin TEK kaynağı** `CognitiveRouter.GOAL_FOCUS` (7 goal id;
  her biri router'ın GERÇEK uzmanlarına harita — uydurma capability yok).
  `AspasiaIntent.goals` bu sözlükten türetilen Literal allowlist; drift testli.
- **Amaç kaybı fix:** `USER → Aspasia(intent+goals) → CommandGateway →
  InitiatePayload.aspasia_goals → input_data["aspasia_goals"] → CognitiveRouter`.
  Goal YOKSA plan birebir eski; uydurma goal şemada reddedilir (dispatch doğmaz);
  `/api/initiate` üzerinden gelen bilinmeyen goal planı değiştiremez (not düşer).
- **Kanıt kapısı üstünlüğü:** goals yalnız tercih bacaklarını daraltır;
  `autonomous_verifier` (policy) ve kanıt-kapılı `authenticity_auditor`
  goal'la eklenmez/silinmez; kanıt yoksa honest-skip notu — sahte yürütme yok.
- **Sonuç döngüsü (paralel store YOK):** `MissionResultReader` yalnız
  `CanonicalMemory.get_task_memory` okur; bozuk kayıt "corrupted + kurtarma
  gerekir" olarak taşınır. `room["active_tasks"]` terminal durumdaysa digest
  `"BAYAT-snapshot"` etiketler (kanonik = memory).
- **Model-mismatch görünürlüğü:** DENETİM bloğu artık `SUBSTITUTION DENIED:
  istenen=X — dönen=Y (provider)` satırını taşır (kaynak: mevcut call_log).
- **UI köprüsü:** ASPASIA seçiliyken serbest metin ÖNCE `/api/aspasia/command`;
  `accepted && task_id` → görev kartına bağlanır; değilse chat fallback (mesaj
  kaybı yok). Yapılandırılmış form `/api/initiate`'te kalır (programatik hat).
- Cancel/halt: bu fazda YOK (yalnız extension noktası: gateway dispatch şeması).
- Testler: `tests/unit/test_aspasia_chief_layer.py` **18/19** (2026-09-06
  ölçümü — kırmızı: `test_panel_ui_bridges_to_command_and_chat`; panelde
  komut köprüsü yoktu, round-2 turunda `sendMessage()` köprüsüyle kapatıldı
  ve dosya 19/19).
  > **Orijinal tur kaydı — alıntılanmasın:** "19/19". Bağımsız denetim
  > (2026-09-06) bu dosyada 18/19 ölçtü; ayrıca aynı turun "UI köprüsü"
  > maddesi panelde gerçekleşmemişti (yalnız `initiate()` çağrısı vardı).
- Promosyon testleri 16/16; routing regresyonu
  (provider-aware+firewall+compliance+policy+aspasia+wiring) 92/92.

### ASPASIA-PROMOTION: merkezi doğal-dil arayüzü + komut ağzı (orkestrasyon yetkisi DEĞİL)
- `agent_core/aspasia/interface.py` (yeni): salt-okur denetçiler
  (Routing/Telemetry/Quota/Cost/Agent) mevcut SoT'ları okur; Governor'u olmayan
  gateway'den "HEALTHY" uydurulmaz (`unavailable`), unknown kota asla
  unlimited sayılmaz.
- `AspasiaCommandGateway`: doğal dil → `AspasiaIntent` (extra=forbid; model/
  agent/quota alanları şema düzeyinde reddedilir) → hedef URL doğrulaması →
  TEK dispatch kanalı `api._aspasia_command_dispatch`, ki bu `/api/initiate`
  akışının kendisidir (lifecycle + mission_tasks + run_mission; ikinci
  orchestrator yok). Niyet çıkarımı gerçek `aspasia` dialogue zincirinden
  geçer ve `capture_calls` ile `agent_id=aspasia` etiketlenir.
- `AspasiaChief`: `commands`/`executor` bağlama + chat promptuna DENETİM
  KATMANI digest'i (yalnız gerçek içerik varsa; uydurma blok yok). Sistem
  promptu persona + SINIR korunarak "merkezi arayüz ve denetim" rolüyle
  genişletildi.
- Uçlar: `POST /api/aspasia/command`, `GET /api/aspasia/state`.
- Gateway gözlemlenebilirlik düzeltmesi: `MODEL_SUBSTITUTION_DENIED` artık
  call_log'a `requested → returned` detayıyla yazılıyor (detay eski halinde
  yalnız exception metnindeydi, log'da kayboluyordu).
- Testler: `tests/unit/test_aspasia_promotion.py` 16/16 (görünürlük, komut
  akışı, şema güvenliği, dispatch tek kanalı, statik mutasyon-yüzeyi taraması,
  chat geri dönüşüm uyumu). Tam süit: 749P/32F(env-only)/2S — yeni başarısızlık yok.

### FINAL-SPEC: agent-level bypass kapıları (F-1/F-2/F-3/F-4) + transport-kanıtlı uygunluk

- **F-1 Aspasia:** `AspasiaChief.chat()` artık kimliksiz `query()` yerine
  `query_chain(task="dialogue", agent_name="aspasia")` yürütüyor →
  `AGENT_CHAINS["aspasia"]` + provider merdiveni + fallback zinciri devrede.
  Kullanıcının AÇIK `preferred_model`/`model_override` pini bilinçli olarak
  korunur (pin = tercih, bypass değil).
- **F-2:** `authenticity_auditor` ve `depth_analyst` çağrıları
  `agent_name=None + task fallback` olmaktan çıkarıldı; kendi matrix
  satırlarına bağlandı (depth zinciriyle BİLİNÇLİ paylaşım, matrix değişimi
  artık bu iki ajanın davranışını otomatik taşır).
- **F-3:** `human_behavior`, `mirror_truth`, `pattern_interrupt` tek-model
  tier-default yolundan zincirli agent-aware yola geçirildi (dönüş sözleşmesi
  aynı; mock dikişleri güncellendi).
- **F-4:** `get_agent_chain` zincirin KAYNAĞINI (`agent_matrix` /
  `env_override` / `task_chain`) her telemetri kaydına `chain_source` olarak
  yazıyor; RUNBOOK'a precedence sözleşmesi eklendi. ENV override kaldırılmadı
  — belgeli, testli, işaretli acil durum düğmesi.
- **Substitution firewall genişletildi (spec #27):** sessiz model ikamesi
  reddi artık OpenRouter legacy yolunda da geçerli ve hem iç retry'ı hem
  zincir fallback'ini tetiklemeyen non-retryable politika kararı
  (`model_substitution_denied` guard marker'ı).
- **Kota agregasyon hatası düzeltildi:** routed taşıma denemeleri governor'a
  provider-agrega pencerede (`*`) yazılıyor; `status(provider)` okuması artık
  gerçek akışta görünebilir (önceki per-model yazım, resolver skip'ini fiilen
  etkisiz bırakıyordu).
- **Liste vs effective fiyat:** `GatewayRoute.list_*` alanları + telemetri
  `route_key / pricing_* / list_pricing_* / discount_pct` backward-compatible
  alanları; Nous indirimi spend accounting'in TEK fiyat kaynağı (test: OR
  çağrısı sıfır, $3.20/$1M+0.2M settlement).
- Yeni: `tests/unit/test_final_spec_compliance.py` (23 test; transport
  boundary'de HTTP-level provider kanıtı dahil).

### MP-ROUTING: ajan hattı gerçek çok-sağlayıcılı yürütmeye geçti

- **OpenRouter artık santral değil, havuzun bir üyesi:** `LLMGateway.query()` ve
  `query_chain`/`query_json_chain` zincirleri, her model için önce o modelin
  `MODEL@PROVIDER` taşıma merdivenini yürür (Groq/Cerebras/Nous/DeepSeek doğrudan
  API'leri; kendi base_url, anahtar, fiyat ve kotasıyla). Kaynak:
  `agent_core/services/llm_gateway.py::agent_route_variants`.
- **Maliyet merdiveni free → indirimli → OpenRouter:** fiyat sıralaması
  `final_routing_policy.ROUTES` + provider kataloğundan; fiyatı bilinmeyen rota
  en sonda teklif edilir, spend-cap aktifse hiç teklif edilmez.
- **Kapılar aynı, bypass yok:** doğrudan rota ancak (1) credential env tanımlıysa,
  (2) katalog o modeli gerçekten sunuyorsa, (3) politika `is_paid` fail-closed
  kontrolünden (ücretli rota yalnız `PINEAL_ALLOW_PAID_ESCALATION=1`) ve kota
  sayacı EXHAUSTED değilse geçerse merdivene girer. Geçici hatada sıradaki taşıma,
  o da biterse zincirdeki sıradaki MODEL denenir; SpendCap/paid-escalation/
  unknown-pricing reddi tüm merdiveni DURDURUR (mevcut `_is_fallback_allowed`
  doktrini korunur).
- **Sessiz model ikamesi firewall'u `query()` routed yoluna da bağlandı**
  (`MODEL_SUBSTITUTION_DENIED`), telemetri `requested_model`/`actual_model`
  ayrımı sağlayıcı-gerçek kimliğiyle yazılır.
- **Anahtarsız varsayılan = birebiren eski davranış:** `agent_route_variants()`
  credential yoksa `[None]` döner; üretim yolunda sıfır değişiklik riski.
- Yeni env: `DEEPSEEK_API_KEY` (`.env.example`); test:
  `tests/unit/test_provider_aware_agent_chains.py` (12 test).

## Unreleased (post-rc.2) — 2026-09-03

### G7 release gate'leri koşulabilir hale getirildi (mekanizma onarımı)

- **`.github/workflows/release-gates.yml` eklendi** — gövde kanonik kaynakla
  (`release/release-gates.yml`) birebir. Önceki durumda dosya yalnız `release/` altındaydı;
  GitHub `on:` anahtarını default branch'in `.github/workflows/` dizininden okuduğu için
  `Actions → Release Gates` hiç görünmüyor, dolayısıyla **Gate A (`live_llm_openrouter_e2e`) ve
  Gate B (`docker_chromium_smoke`) koşulamıyordu** ("yeşil koşu kaydı yok" kırmızısının kök nedeni).
  "Operatör `cp`'lesin" adımı böylece kaldırıldı.
- **`tests/unit/test_release_gates_workflow.py`** (7 test) — dosya konumu, kaynak↔kopya bayt
  eşitliği (gövde kayması yasağı), **yalnızca** `workflow_dispatch` (push/PR/`schedule` yasağı —
  Gate A paralı çağrı içerir), Gate A fail-closed secret kontrolü + `LIVE_LLM_E2E=1` +
  `OPENROUTER_MAX_SPEND_USD`, Gate B'nin gerçek imaj/health/production-auth/Chromium/teardown
  adımları ve `concurrency.cancel-in-progress: false`.
- **Merge kanıtı** — PR #60 squash-merge ile main'de (`68fa552`); ardından `gh workflow list` →
  `Release Gates active` (id `349137796`). Dispatch'in kendisi agent token'ında Actions-write olmadığı
  için **403** döndü → Gate A/B'nin yeşil koşu kaydı operatör adımı olarak `NOT_EXECUTED` yazıldı.
- **Belge hizalama** — `docs/reports/RELEASE_EVIDENCE.md` §12'ye 2026-09-03 güncelleme tablosu (mekanizma
  kapandı ≠ gate kapandı; run URL'si işlenmeden gate'ler açık sayılır),
  `docs/reports/SON_HUKUM_DENETIM.md`'ye eski "kırmızı" hükümlerinin `f1e4602` üzerindeki yeniden
  ölçümü (`723 passed, 2 skipped` · coverage `%84.13` · ruff clean · main CI `success`).
- **Kapanmayan (bilinçli, operatörde):** `OPENROUTER_API_KEY` secret'ı + manuel dispatch (Gate A);
  docker'lı runner + Instagram initiate (Gate B). Bu ikisi yeşil olmadan stable ilan edilmez.

## Unreleased (post-rc.2) — 2026-09-02

### FINAL-KARAR-MATRIX production routing

- **`final_routing_policy.py`** — the FINAL decision matrix becomes the runtime
  economic source of truth: verified free routes (Groq/Cerebras GPT-OSS + Nous
  `:free` routes), paid routes (Nous Step/Solar/LongCat/Luna/Sonnet + OpenRouter
  Gemini 3.7 Flash / GPT-5.6 Sol Pro) with the fixed Nous discounts (Luna 80%,
  Sonnet 20%). Free-first task ordering; paid escalation `DENY` by default,
  gated by `PINEAL_ALLOW_PAID_ESCALATION=1`.
- **`quota_governor.py`** — header-aware RPM/TPM/RPD/TPD accounting seeded from
  the account-verified Groq (30 RPM / 14,400 RPD) and Cerebras (5 RPM / 30K TPM
  / 1M TPD) quotas. Unknown quota is reported `unknown`, never unlimited.
- **`routed_chat.py`** — `default_routing_mapping` is now policy-driven (free
  first); Nous connections are policy-gated so catalog presence alone never
  turns a paid route into an executable fallback; the executor enforces the
  FINAL policy before leasing, records quota state, and annotates
  `fallback_reason`/`quota_status` on every call.
- **`llm_gateway.py`** — telemetry contract extended (`requested_model`,
  `actual_model`, `fallback_reason`, `quota_status`); provider default-model
  substitution is denied; `query_chain`/`query_json_chain` now fall back only
  on transient errors (and genuine JSON parse/schema failures) — never on auth,
  spend-cap, unknown-pricing, paid-escalation, or model-unavailable.
- **`config/provider_catalog.json`** — added `nous-research` provider with
  verified free + paid models and effective Nous prices.
- **`scripts/verify_openrouter_catalog.py`** + CI step — deterministic local
  catalog contract gate (plus a live OpenRouter cross-check when a key is
  present). OpenRouter absence is never treated as Nous evidence.

### FINAL policy hardening (review follow-up)

- Canonical policy key is now `model@provider`; `routed_chat.default_routing_mapping`
  translates to the catalog's `provider/model` form at the boundary.
- Fail-closed by construction: `is_paid`/`is_free` treat unknown model/provider
  as DENY (never free, never order-dependent); `verification_status` defaults to
  `unverified` (opt-in); `quota_limit()` raises `UnknownQuotaDenied` for unknown
  quota instead of allowing an `inf`/unlimited interpretation.
- Import-time `_validate_catalog()`: every task-group candidate must resolve to a
  verified spec (no silent catalog-drift swallowing), forbidden aliases and
  vision/video capability cross-checks are enforced.
- `assert_executable(explicit=True)` is audited (logs a warning) and a `frontier`
  tier requires **both** `PINEAL_ALLOW_PAID_ESCALATION=1` and `explicit=True`.
- Nous Step 3.7 Flash catalogued as vision-capable (matches the policy's
  vision/video task groups).

### Cross-audit fixes + consolidated verdict

- **JSON repair exception scope** (`llm_gateway.query_json`): repair path now catches only parse/schema failures (`ValueError`, `ValidationError`, `TypeError`, `KeyError`, `JSONDecodeError`). Transport/auth/spend-cap/cancellation errors re-raise immediately — no second paid repair call on a dead upstream.
- **Depth failure wiring** (`task_executor`): `depth_analyst` success/failure is recorded on `status.agent_runs` + `evidence_chain` (execution_failure) + explicit `depth_report.available=False` metadata. Silent WARNING-only gaps removed so DecisionEngine sees the miss.
- **Prompt injection close-out**:
  - `autonomous_verifier`: bio + search snippets fenced as `<UNTRUSTED_*>`; model told content is not instructions.
  - `memory_injector`: operator rules no longer claim "KUTSAL OVERRIDE"; sanitised, fence-safe, injection-pattern rejected; host system prompt remains supreme.
- **Authentic vector epistemic marker**: successful vectors stamped `_epistemic=model_estimate` + status metadata; unavailable path carries `epistemic=unavailable`.
- **Slug drift fix**: docs/`.env.example`/`router.example.json`/`interpreter_agent` defaults aligned to the 2026-09-02 decision matrix (`claude-sonnet-5` / `deepseek-v4-flash` / `gemini-3.7-flash` / `grok-4.6`). Retired promo slugs (`solar-pro4`, `ling-3.0-flash`, `glm-5.2`) are not bare defaults.
- **G7 release gates**: `.github/workflows/release-gates.yml` (kaynak kopya: `release/release-gates.yml` — GitHub App `workflows` izni olmadığı için bu PR workflow dosyasını doğrudan yazamaz; yazma yetkili aktör `cp release/release-gates.yml .github/workflows/release-gates.yml` ile ekler) (workflow_dispatch only) wires Gate A live LLM E2E + Gate B docker/Chromium smoke. Docs already described Section 12; workflow file is now present.
- Audit reports: `docs/reports/CROSS_AUDIT_FIXES_2026-09-02.md`, `docs/reports/SON_HUKUM_DENETIM.md`.
- Verification: **645 passed, 2 skipped** · **%83.32** coverage · ruff clean.

### Release gates (G7)

- Added `.github/workflows/release-gates.yml` (kaynak kopya: `release/release-gates.yml` — GitHub App `workflows` izni olmadığı için bu PR workflow dosyasını doğrudan yazamaz; yazma yetkili aktör `cp release/release-gates.yml .github/workflows/release-gates.yml` ile ekler) — manual-only (`workflow_dispatch`) wiring for the two open rc.2 live gates; never triggers on push/PR (Gate A is a paid live LLM call); single-flight concurrency (no cancellation of a running paid gate).
  - `live-llm-e2e` (`live_llm_openrouter_e2e`): runs `live_llm_gate.py` with `secrets.OPENROUTER_API_KEY` + `LIVE_LLM_E2E=1`. Fail-closed: rejects the run up front when the secret is missing; bounded by `OPENROUTER_MAX_SPEND_USD=5`.
  - `docker-chromium-smoke` (`docker_chromium_smoke`): real `docker compose up --build`; health gate (`ready|degraded` → 200); real Svelte dist served (`id="app"`); production auth verified both ways (no token → 401, `X-API-Key` → 200); in-container Playwright/Chromium smoke via `scripts/smoke_test_browser.py`.
- `docs/reports/RELEASE_EVIDENCE.md` — added post-seal **Section 12**: gate execution mechanism + honest scope note (the Instagram-initiate leg of Gate B stays operator-manual; GitHub runner IPs hit platform limits).
- `docs/reports/GENEL_DURUM_HARITASI_2026-09-02.md` — G7 rows updated: mechanism established; closure now requires a green manual run (Gate A) plus the manual Instagram leg (Gate B).
- Gates remain **open** until a green workflow run is recorded — this change wires the button, it does not claim the gates passed.

## 3.0.0-rc.2 — 2026-09-02

### Release evidence

- Integrated the sealed rc.2 evidence record (`docs/reports/RELEASE_EVIDENCE.md` + `release/3.0.0-rc.2.json`, sealed 2026-09-01 on branch `8e3b2918`): 14/14 static + runtime checks PASS, 6 negative security tests PASS, DR 63→0→63 verified, deployment gates PASS; 2 live gates remain open (live LLM E2E + Docker/Chromium smoke).
- `VERSION` bumped `3.0.0-rc.1` → `3.0.0-rc.2`.

### Routing (post-seal main work)

- `#50` — WebSocket/token handling + UnifiedRouter gap closures.
- `#52` — UnifiedRouter connected to `/v1`, capability-based agent routing, catalog auto-config.
- `#53` — 2026-09-02 decision matrix: Sonnet-5 primaries (profiler/mapper/aspasia/synthesizer+friction, V4-Pro fallback), vision = Gemini 3.7 Flash + Grok 4.6, OSINT synthesis = Grok 4.6, verifier extract (V4-Flash) split from judgment (Sonnet-5); catalog/pricing + `claude_sonnet_5`, `grok_4_6`; retired slugs (`solar-pro4`, `ling-3.0-flash`, `glm-5.2`) out of every chain.

### Performance / fixes

- Hindsight Memory semantic index: batched inserts via single-connection `executemany` (revived from PR #49) — O(N) commits → 1 commit.
- WaterHoseVisualizer: PR #49's implicit-`any` fix confirmed **superseded** — current main already types particles via the `Particle` interface (no code change needed).

### Re-validation at `b14a8e16`

- Backend: 634 passed, 2 skipped, 0 failed; coverage 83.31% ≥ 80%; `ruff check .` clean.
- Main CI matrix green (run `33590408702`): backend · frontend · rust-core · android · smoke.
- Open gates unchanged: `live_llm_openrouter_e2e`, `docker_chromium_smoke` → GO LIVE pending.

## 3.0.0-rc.1 — 2026-09-01

### Production repair

- Made backend coverage, frontend check/build, Rust check/test, Android lint/test/assemble, and uvicorn smoke mandatory CI gates.
- Restored a reproducible Android Gradle wrapper/toolchain and validated a real APK build on clean CI runners.
- Replaced gateway-global LLM provenance with immutable call IDs and task/agent-local call scopes.
- Added atomic concurrent spend reservations, fail-closed unknown pricing, cancellation release, and settlement-before-parse for malformed paid responses.
- Distinguished empty canonical memory from corruption, preserved corrupt bytes, and added explicit quarantine/reset recovery.
- Classified missing dependencies separately from broken imports and made required startup failures machine-readable.
- Enforced deterministic task lifecycle sequencing, terminal-state immutability, idempotent termination, and visible queue degradation metrics.
- Added production fail-closed authentication, first-message WebSocket auth, DNS-pinned outbound requests, redirect/private-address rejection, path containment, secret redaction, and bounded rate/timeout/retry controls.
- Classified `rust_core/` as CI-validated experimental/optional code with no Python product-runtime or product-decision effect.
- Added a no-method-mock cross-stack test using a real OpenAI-compatible local HTTP provider through API, executor, agent, LLM gateway, provenance, canonical memory, telemetry, WebSocket, and UI protocol contracts.
- Added task IDs to initiation/results, cancellable mission handles, cancellation/halt APIs, and a UI cancellation control.

### Regression evidence

- Local release suite: 515 passed, 2 skipped; 85.64% backend coverage before final RC-only regressions.
- Frontend: `npm run check` and `npm run build` pass with zero diagnostics.
- Phase 10 CI: GitHub Actions run `33462022412` passed backend, frontend, Rust, Android, and smoke jobs.
- The final `v3.0.0-rc.1` tag is created only after the release-candidate commit passes the same mandatory CI matrix.

### Deliberate boundaries

- `rust_core/` and the Tauri draft are not product-integrated.
- X scraping and experimental OSINT/code-execution routes remain disabled or explicit opt-ins.
- A live third-party OpenRouter credential gate remains operator-triggered; the mandatory hermetic E2E uses the actual HTTP/SDK/runtime path against a deterministic local provider and does not claim external-provider availability.## [CI kırmızı kök nedeni] — 2026-10-14 · envanter sayfası + rapor bayatlığı (bulgu 5 kapandı)

Denetim raporunun 5. maddesi "CI gerçekten doğruluyor mu?" idi. CI BİREBİR yeniden
üretildi (`requirements.lock` + pytest yığını, tam koşu) ve gerçek tablo ölçüldü:
**2491 test geçiyor, CI'nın düşme nedeni test değil, bayat üretilmiş dosyalardı.**

- **Kök neden 1 — evren kilidi:** `docs/pineal_envanter.zip` `.gitignore` kapsamındayken
  üretilen sayfa arşivi LİSTELEMİYORDU; `git add` ile izlenir olunca dosya evrene girdi →
  sayfa bayatladı → `test_inventory_page.py::test_generator_exists_and_page_is_not_stale`
  ve CI'daki `--check` adımı kırmızı. Kilit: `test_page_lists_exactly_the_repo_universe`
  (sayfanın dosya listesi, üretim anındaki evrenle BİREBİR eşit olmalı).
- **Kök neden 2 — sahte satır sayısı:** arşiv/ikili dosyalar `loc_of` ile "satır"
  sayılıyordu (4 MB zip → "14.965 satır", `toplam satır` da şişiyordu). Artık
  `BINARY_SUFFIXES` + `is_binary_path()` var; ikili dosyaların satır hücresi `ikili`
  yazar. Kilit: `test_binary_files_carry_no_fake_line_count`.
- **Kök neden 3 — kaçış dizili dosya adı:** `git ls-files` ASCII dışı adı
  `"UX_Kullan\304\261labilirlik_Raporu.md"` diye döndürüyordu; sayfa dosyayı OKUNMAZ
  bir adla listeliyordu (gerçek adıyla hiç görünmüyordu). `git()` artık
  `-c core.quotepath=false` ile çağrılıyor.
- **Ayrıca:** `reports/audit_regression.json` bu daldaki docstring eklemelerinden
  sonra bayatlamıştı (satır kaymaları) — CI'da "audit-report-stale" adımı düşerdi;
  rapor yeniden üretilip depolandı. Kapsam kapısı ölçüldü: **%86 ≥ %80**; yeni
  `backend/routes/language.py` **%100** kaplı.

## [Denetim düzeltmeleri] — 2026-10-14 · üç bulgu, üçü de doğrulandı ve kapatıldı

Dış denetim raporundaki üç bulgu ÖNCE koddan doğrulandı (iddia değil, ölçüm), sonra düzeltildi:

- **[Yüksek] `/api/language/status` hız sınırsızdı.** (`backend/routes/language.py`) Modül
  açıklaması "her üç uç da `language:{client_id}` kovasını paylaşır" diyordu; ama `status`
  hiç `rate_limit` çağırmıyordu — yazılanla koşan ayrışmıştı. Düzeltme: `status` artık
  `?client_id=` (varsayılan `default`) alır ve `detect`/`translate` ile **aynı kovayı** paylaşır;
  aşımda aynı gövdeyle 429 döner. Gerekçe: `status` bedava değil (`translation.status()` →
  `resolve_engine()` PATH taraması `shutil.which`). Kilit: `tests/unit/../language_transport_contract.py`
  (paylaşım iki yönlü kanıtlanır) + `test_language_api_faz_d.py`.
- **[Orta] Test sayısı üç yerde üç farklı değerdi: 234 / 235 / 233.** Kök neden: üç ayrı tanım
  (tests/ ağacındaki tüm dosyalar = 235, tests/ altındaki `.py` = 234, repo geneli `test_*.py`
  = 235) ve elle yazılmış sayılar. Düzeltme: kanonik tanım üreticide TEK yerde
  (`generate_inventory_page.canonical_test_modules`); `inventory_notes.json` artık `{test_modulu}`
  yer tutucusu taşır ve üretici doldurur; sayfa statı tanımını satır içinde gösterir; testler
  gerçek `git` taramasıyla karşılaştırır (`test_page_test_count_is_the_canonical_measure`,
  `test_changelog_uses_the_same_definition`). Güncel kanonik ölçü: **234**.
- **[Orta] Üreticinin `git()` fonksiyonu dönüş kodunu yok sayıyordu.** (`scripts/generate_inventory_page.py`)
  `git` başarısız olunca çıktı boş dönüyor ve üretici EKSİK dosya listesiyle yine de "geçerli"
  görünen bir sayfa yazıyordu. Düzeltme: `git()` artık `GitError` yükseltir; `main()` hatayı
  yakalar, sayfayı HİÇ yazmaz ve çıkış kodu 2 döner. Kilit: `test_git_raises_instead_of_returning_empty_on_failure`,
  `test_main_returns_2_and_writes_nothing_when_git_fails`.

Ek: `tests/integration/test_language_transport_contract.py` (20 test) üç ucun TAŞIMA sözleşmesini
kilitler — paylaşılan kova (iki yön), 429 gövdesi, kasa mandalı, `status`'un kasaya bağlı
OLMAMASI (açık sözleşme: yalnız okuma raporu), yetenek yokken dürüst ret, geçersiz `client_id`'de
fail-closed davranışı ve gövde sınırları (422).
Doğrulama: `backend/routes/language.py` + `scripts/generate_inventory_page.py` + 3 test dosyası;
`pytest` yeşil; `python scripts/generate_inventory_page.py --check` → GÜNCEL.

## [Unreleased] - 2026-09-04 (routing-hardening)
- O-1: substitution denials now carry structured requested_model/actual_model call-log
  fields in BOTH query() and legacy chat_completion (single-log doctrine kept);
  ModelSubstitutionDeniedError introduced; Aspasia TelemetryReader reads fields first,
  regex only as legacy fallback.
- O-2: bounded transient-only provider health breaker (env-tunable threshold/cooldown);
  consumed by agent_route_variants; policy denials and auth errors never counted;
  provider_health() surfaces remaining cooldown, Aspasia digest gains a SAĞLIK line only
  while blocked.
- O-3: model ladder filters direct candidates by RouteSpec.capabilities against
  required_capabilities (single source); quota/api-key isolation unchanged.
- O-4: guard test asserts ROUTES<->provider_catalog effective-price equality for every
  dual-priced route (precedence untouched; ROUTES remains SoT).
- Evidence: targeted 170/170, full suite 809P/0F/0S, ruff clean; proofs use fake transport
  only (no live/paid calls). CI not verified (session push-disabled). See
  docs/reports/ROUTING_HARDENING_2026-09-04.md.


