# Pineal Epifiz

**Kanıt Koruyan Dijital Araştırma, Zaman İçindeki Değişim Analizi, Kalıcı Hafıza ve Karar Destek Sistemi**

Pineal Epifiz yalnızca açık kaynaklardan veri toplayan basit bir arama aracı değildir. İncelenen dijital izleri **deterministik analiz motorları, uzman değerlendirme adımları ve doğrulama kapılarından** geçiren; **gözlem ile çıkarımı birbirinden ayıran**; bir kişinin paylaşımlarını başkalarıyla değil **kendi geçmiş çizgisiyle karşılaştıran**; önceki araştırmaları hafızasında saklayıp değişimleri izleyen ve **yeterli kanıt yoksa hüküm vermeyi reddeden** çok katmanlı bir araştırma ve karar destek sistemidir.

---

## Sistemin Ayırt Edici Dört Özelliği ve Dürüst Sınırları

### Ürünü Sıradan Tarama Araçlarından Ayıran Dört Çekirdek Katman
1. **Yaşam Kırılması — Boylamsal Değişim İncelemesi (`agent_core/lifecycle/`):** Kişinin zaman içindeki gözlemlerini kendi başlangıç çizgisiyle karşılaştırır; sapma, süreklilik ve bağımsız sinyal kümelerini ölçer. Psikolojik teşhis veya nedensel hüküm kurmaz (`root_cause="UNKNOWN"`); geçmiş veri yetersizse dürüstçe `INSUFFICIENT_EVIDENCE` döner.
2. **Kalıcı Araştırma Hafızası ve Değişim Takibi (`MemoryCrystal` · `ChangeTracker` · `CanonicalMemory` · `HindsightMemory`):** Geçmiş araştırmalardaki doğrulanmış kanıt parçalarını yerel, deterministik karmalarla saklar; sonraki görevlerde *"geçen incelemeden bu yana ne değişti?"* sorusunu yanıtlar ve geçmiş veriyi hiçbir zaman yeni bir talimat veya taze kanıt yerine koymaz.
3. **Karar Yeterliliği ve Kanıt Zinciri (`DecisionEngine` · `ClaimDecisionGate` · `QuoteGuard` · `UncertaintyEngine` · `LocalJury`):** Her iddianın hangi gözleme dayandığını ve ne kadar belirsizlik taşıdığını ölçer; tırnak içi alıntıları kaynak metinle karşılaştırır ve eldeki veri karar üretmeye yetmiyorsa hükmü durdurur.
4. **Tek Politika Omurgası ve Dış Sistem Köprüsü (`CapabilityRegistry` · `MCP` · `Skills`):** Sistemdeki veri toplama, medya adli inceleme, ses, çeviri ve raporlama araçları tek güvenlik kapısından geçer ve aynı kurallarla dış araç sunucusu (`agent_core/mcp/`) üzerinden de kullanılabilir.

### Bugünkü Gerçek Kapsam ve Bilinen Sınırlar
* **Açık Profil, Çoklu Platform İzi, Medya İncelemesi ve İletişim Stratejisi:** Herkese açık profil araştırması, çapraz kimlik/telefon izi, medya kare/transkript analizi, **Aspasia** danışman katmanı ve **Lilith** iletişim/karşı-hamle stratejisi hazır ve testlidir.
* **Kurumsal İnceleme Sınırı:** Tam kapsamlı bir kurumsal itibar veya şirket istihbaratı ürünü **henüz yoktur**; mevcut alan adı aracı yalnızca sitenin kendi yayınladığı sayfa etiketlerini, site haritasını ve açık iletişim bilgilerini kontrol eden sınırlı bir yardımcıdır.
* **Açık Rıza Sorumluluğu:** Çocuk koruma (`MinorGate`), kasa kilidi, operatör izolasyonu ve `subject_consent` beyan kilidi kodda zorunludur; ancak sistem hedef kişinin gerçek hukuki rızasını bağımsız doğrulamaz — beyanın hukuki geçerliliği operatörün sorumluluğundadır.
* **Deneysel Bileşenler:** `rust_core/` deneysel yardımcı koddur; ana ürün kararlarına katılmaz (`product_runtime_integrated: false`, `product_decision_effect: false`).

---

## 1 · Bu Kılavuz Nasıl Okunur?

| Kim Okuyor? | Nereye Bakmalı? |
|---|---|
| İlk kez gelen ve ürünün ne yaptığını anlamak isteyen kullanıcı | Üstteki özet ile **2, 4, 9 ve 10.** bölümler |
| Kurulum yapıp ekranı açmak isteyen operatör | **8 ve 9.** bölümler + [GO_LIVE.md](GO_LIVE.md) |
| "Hangi özellikler açık, hangileri kurulum bekliyor?" diyen denetçi | **7 ve 13.** bölümler |
| Mimariyi, yürütme zincirini ve iç bileşenleri inceleyen geliştirici | **3, 5, 6, 11, 14 ve 15.** bölümler |
| "Hangi parça nerede, kimi tetikliyor, nasıl kanıtlı?" diyen herkes | **14.** bölümdeki otomatik harita özeti + [docs/MIMARI_HARITA.md](docs/MIMARI_HARITA.md) |

Bu belgedeki tüm sayılar, bileşen adları ve durum tabloları otomatik doğrulama testleriyle canlı koda karşı kilitlenmiştir.

---

## 2 · Araştırma Zinciri Adım Adım Nasıl İşler?

1. **Veri Toplar** — Açık gönderiler, biyografi, görseller, paylaşım zamanları, açık web sonuçları ve varsa kullanıcı adı / e-posta / telefon izleri güvenlik ve açık rıza kapılarından geçerek toplanır.
2. **Matematiksel Olarak Ölçer** — **7 dalga motoru** paylaşım saatlerini ve metin yapısını sabit istatistik ve spektrum formülleriyle (FFT dahil) ölçer; bu katman dil modeli kullanmaz.
3. **Zaman İçindeki Değişimi Tartar** — **Yaşam Kırılması** katmanı eldeki gözlemleri kişinin kendi geçmiş çizgisiyle karşılaştırır; **Değişim Takibi** önceki araştırmayla farkları çıkarır.
4. **Uzman Analizi ve Kanıt Denetimi Yapar** — Veri kapsamına uygun görev ajanları gözlem ile çıkarımı ayırarak çalışır; alıntılar kaynak metne karşı doğrulanır ve **Karar Motoru** kanıt yeterliliğini değerlendirir.
5. **Hafızaya İşler ve Sunar** — Doğrulanan bulgular birleşik çalışma ekranına, mühürlü raporlara ve sonraki araştırmalarda kullanılmak üzere **Hafıza Kristali** katmanına aktarılır.

---

## 3 · Çalışma Mimarisi (İki Ana Yapı)

Sistemde **Ana Araştırma Yürütücüsü (`PinealExecutor`)** ile **Dış Yetenek Omurgası (`CapabilityRegistry`)** birlikte çalışır:

```
kullanıcı: "https://instagram.com/kullanici/ hesabını incele"
  │
  ├─ POST /api/aspasia/command  → doğal dil komutu doğrulanır; geçersizse uydurma görev açılmaz
  │
  ├─ POST /api/initiate         → görev başlar (kasa açık + bireysel hedefte subject_consent=true zorunlu)
  │     ├─ güvenlik/politika omurgası: MinorGate (<18 engel) + PolicyKernel ({vault, consent, budget, rate})
  │     ├─ 28 yetenek omurgası (Registry → PolicyKernel → Runner): IG / X / web / kimlik / medya
  │     ├─ 7 dalga motoru → zaman serisi, spektrum ve metin ölçümleri
  │     ├─ Yaşam Kırılması (lifecycle) → kişinin kendi geçmiş çizgisine göre boylamsal değişim kaydı
  │     ├─ uygun görev ajanları → kanıt + alıntı denetimi + karar yeterliliği
  │     ├─ Hafıza Kristali & Değişim Takibi → görevler arası kanıt hafızası (operatör bazlı izole)
  │     └─ WS /ws/{client_id} → ekrana anlık ilerleme akışı
  │
  └─ GET /api/aspasia/state     → denetim görünümü (görev durumu, bütçe, kota, çağrı izi)
```

Not: Doğrudan tekil ajana dışarıdan emir verme ucu (`/api/commander/dispatch`) bilinçli olarak **kapalıdır (`503 DIRECT_AGENT_DISPATCH_UNAVAILABLE`)**; gerçek görevler yalnızca `/api/aspasia/command` veya `/api/initiate` üzerinden yürütülür.

---

## 4 · Ekranda Ne Görürsünüz?

Uygulama (`frontend/src/App.svelte`) tek bir birleşik çalışma yüzeyi (`UnifiedPinealCockpit.svelte`) açar; ilk kez gelen kullanıcının karmaşa yaşamaması için açılış ekranı **sade 3 adımlı akış** ile başlar ve uzman panelleri isteğe bağlı açılır:

* **Açılışta Sade 3 Adımlı Akış (`HomeDashboardTab.svelte`):**
  1. **Hedefi Girin** → 2. **18+ ve Açık Rızayı Onaylayın** → 3. **Kanıtlı Özet, Yaşam Kırılması ve 7 İnceleme Alanını Görün**.
  * Ajan rafı ve elle kanıt girişi başlangıçta katlanmış durur; görev başladığında veya uzman görünümü açıldığında genişler.
* **3 Ana Bölüm (Sol Menüde Doğrudan Görünür):** **Ana Ekran (`HomeDashboardTab.svelte`)**, **Çapraz Tarama (`CrossScanTab.svelte`)** ve **Raporlar & Hafıza (`ReportsMemoryTab.svelte`)**.
* **Uzman Araçları (Katlanabilir 6 Oda):** **Aspasia Sohbet (`AspasiaChatTab.svelte`)**, **Lilith & İlk Mesaj (`LilithStudioTab.svelte`)**, **Medya & Ses (`MediaVoiceTab.svelte`)**, **Canlı Tarayıcı (`BrowserControlTab.svelte`)**, sınırlı **Site & Alan Adı Kontrolü (`CompanyTab.svelte`)** ve 3 kademeli dürüstlük etiketli **Tüm Yetenekler (`SystemToolsTab.svelte`)**.
* **Yardımcı Pencereler:** `JuryConsensusPanel.svelte`, `CockpitHeader.svelte`, `CockpitSidebar.svelte`, `SettingsModal.svelte`, `HistoryReportModal.svelte`, `DemoAndTermsModal.svelte`, `NeuralTelemetryBoard.svelte` ve `SupportPanel.svelte`.

---

## 5 · Yedi Dalga Motoru (Sabit Matematiksel Ölçüm Katmanı)

Sistemde **7 dalga motoru** var (`agent_core/engines/`) — tamamı dil modelinden bağımsız deterministik hesaplama yapar:

| Motor | Ne Ölçer? | Dosya |
|---|---|---|
| Frequency | Paylaşım saatlerinin ritmi, gece/gündüz dağılımı ve spektrum (FFT / Lomb-Scargle) | `frequency_engine.py` |
| Seismos | Ani paylaşım ve ton sıçramaları, kırılma anları | `seismos_engine.py` |
| Void | Profilde hiç değinilmeyen boşluk alanları | `void_engine.py` |
| Strata | Zaman içindeki üslup ve odak katmanları | `strata_engine.py` |
| Gravity | Kişinin sürekli geri döndüğü ana ağırlık merkezleri | `gravity_engine.py` |
| Pulse | Cümle uzunluğu, noktalama ritmi ve anlatım temposu | `pulse_engine.py` |
| Key | Altı motorun çıktısını birleştiren rezonans vektörü | `key_engine.py` |

---

## 6 · On Dört Görev Ajanı

Sistemde **14 görev ajanı** var (`agent_core/task_executor.py`) — ayrı sunucular değil, aynı Python yürütücüsü içinde eldeki verinin yeterliliğine göre `CognitiveRouter` tarafından seçilen uzman analiz bileşenleridir:

| Ajan | Görevi |
|---|---|
| `osint_investigator` | Kullanıcı adı ve e-posta ile açık kaynak ayak izi taraması |
| `autonomous_verifier` | Profildeki somut iddiaları açık kaynaklarla teyit eder |
| `authenticity_auditor` | Beyan edilen ile gözlenen paylaşım örüntüsü arasındaki tutarlılığı inceler |
| `human_behavior` | Günlük alışkanlık ve davranış örüntülerini özetler |
| `passion_mapper` | İlgi alanları, üretim ve merak başlıklarını haritalar |
| `friction_detector` | Hassasiyet, yorulma ve gerilim noktalarını belirler |
| `cognitive_profiler` | İletişim tonu ve anlatım yapısını çözümler |
| `mirror_truth` | Kör noktaları ve çelişkili beklentileri özetler |
| `resonance_calc` | İki profil arasındaki ortak zemini kanıt alanlarında karşılaştırır |
| `pattern_interrupt` | Sıradan kalıpları aşan doğal iletişim açılışları önerir |
| `resonance_synthesizer` | İlk temas ve ortak zemin özetini birleştirir |
| `depth_analyst` | 7 sütunlu derinlik çıktısının adli analizi |
| `shadow_executor` | Kanıt zincirine karışmayan yardımcı strateji ve gölge analizi hattı |
| `lilith_growth` | Motor ve profil özetinden büyüme ve üç dallı karşı-hamle stratejisi üretir; tarihsel P3 kararı uyarınca `run_lilith.py` CLI-only hattıyla ve `/api/lilith/strategy` ucuyla tek kaynaktan çalışır, `status.lilith_report` alanı kanıt zincirini kirletmez |

`ENABLE_INTERPRETER=true` ayarıyla isteğe bağlı 15. yardımcı (`interpreter`) açılabilir.

---

## 7 · Dış Yetenek Omurgası (28 Yetenek ve 3 Dürüstlük Kademesi)

Sistemde **28 yetenek** var (`agent_core/capabilities/`). Bir yeteneğin kayıtlı olması o anda açık olduğu anlamına gelmez; hem arka uç hem arayüz her yeteneği üç net kademede gösterir:

1. **Doğrudan Hazır (4 temel yetenek):** Ek bayrak veya dış servis olmadan kutudan çıktığı gibi çalışır.
2. **İzin / Kasa Bekleyen (+11 yetenek, toplam 15):** Varsayılan `PINEAL_CAPABILITY_PROFILE=strict` profilinde kapalıdır; kasa açıldığında ve `research_operator` / `corporate_osint` profili ya da ilgili izin bayrağı verildiğinde devreye girer.
3. **Ek Kurulum veya Harici Servis Gerektiren (13 uzman yetenek):** İlgili araç, model ağırlığı veya dış servis kurulu değilse uydurma sonuç üretmez; açık `dependency_missing` / yapılandırma nedeni döner.

Aynı yetenek omurgası HTTP uçları, `agent_core/mcp/` sunucusu ve `scripts/export_skills.py` çıktısı üzerinden ortak politika kapılarıyla sunulur.

| Grup | Kayıtlı Yetenek Kimlikleri |
|---|---|
| Toplama (Sensör) | `sensor.ig.instagrapi` · `sensor.x.twscrape` · `sensor.search.searxng` · `sensor.web.agent_reach` · `sensor.identity.holehe` · `sensor.identity.maigret` · `sensor.identity.handle_probe` · `sensor.identity.phone_probe` · `sensor.company.harvester` · `sensor.company.people` · `sensor.company.seo` · `sensor.media.fetch` |
| Çıkarma | `extractor.identity.socid` · `extractor.web.crawl4ai` · `extractor.web.scrapling` · `extractor.web.trafilatura` · `extractor.text.language` · `extractor.text.translate_local` · `extractor.media.transcript` |
| Analiz | `analyzer.media.frames` · `analyzer.media.similarity` |
| Doğrulama | `verifier.jury.local` (yerel jüri) |
| Sunum | `renderer.report.pdf` · `renderer.report.diagram` · `renderer.report.video` · `voice.report.script` |
| Ses | `voice.tts.local` · `voice.stt.local` |

---

## 8 · Güvenlik, İzolasyon ve Kalıntısız Silme

| Mekanizma | Ne Sağlar? |
|---|---|
| **Kasa Kilidi (`vault`)** | Yetki anahtarı açılmadan dışarıya tek bir tarama veya model isteği çıkmaz. |
| **18+ Çocuk Koruma (`MinorGate`)** | Reşit olmayan hedeflere yönelik işlemler kesin olarak durdurulur (`agent_core/safety/minor_gate.py`). |
| **Açık Rıza Beyanı (`subject_consent`)** | Bireysel hedef incelemelerinde operatörün açık rıza beyanı zorunludur (beyanın hukuki doğruluğu operatöre aittir). |
| **Çoklu Operatör İzolasyonu** | Görev sahipliği, Hafıza Kristali, Değişim Takibi, anlamsal bellek, operatör kuralları/elle eklenen kanıtlar ve yanıt önbelleği operatör bazında birbirinden ayrılır. |
| **Kalıntısız Görev Silme** | `DELETE /api/tasks/{id}` çağrıldığında görev dosyası ile birlikte tüm türev hafıza, değişim, kontrol noktası ve sahiplik kayıtları temizlenir. |

---

## 9 · Kurulum ve Çalıştırma

### Önerilen Kurulum (Konteyner)

Üretim ortamı için önerilen birincil yol konteyner kurulumudur (`PINEAL_ENV=production` modunda şifre ve harcama sınırı olmadan açılmaz):

```bash
docker compose up --build -d
```

### Geliştirici Kurulumu (Yerel Ortam)

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.lock

cd frontend
npm ci
npm run build
cd ..

.venv/bin/python -m uvicorn backend.api:app --host 0.0.0.0 --port 8000
```

Tarayıcıda `http://localhost:8000` adresini açıp üst bardaki **Ayarlar / Kasa** bölümünden bağlantı anahtarınızı girin (9Router kipinde anahtar `sk-pineal` önekiyle başlamalıdır; ayrıntılar: [GO_LIVE.md](GO_LIVE.md) ve [RUNBOOK.md](RUNBOOK.md)).

---

## 10 · Danışman ve Strateji Katmanı (Aspasia & Lilith)

* **Aspasia (`/api/aspasia/chat` · `/api/aspasia/command`):** Doğal Türkçe ile hem araştırma başlatır hem de mevcut görevin kanıtları, çalışan adımları ve kapalı kanalları hakkında canlı veriye dayalı yanıt verir.
* **Lilith ve Karşı-Hamle Stüdyosu (`/api/lilith/strategy` · `/api/hooks/*`):** Doğrulanmış profil özetinden dikkat çekici ilk mesaj seçenekleri ve üç dallı diyalog hazırlığı üretir; kanıt zincirini etkilemez.

---

## 11 · API yüzeyi (88 HTTP ucu + 1 WebSocket)

> Teknik referans sayımı: `backend.api.app.routes` içinde **88** yol+metot çifti (**86** benzersiz yol) ve canlı akış için `WS /ws/{client_id}` bulunur.

| Alan | Başlıca Uçlar | Gerçek Davranış |
|---|---|---|
| **Aspasia** | `/api/aspasia/chat` · `/api/aspasia/command` · `/api/aspasia/state` | Doğal dil sohbeti, görev başlatma komutu ve canlı denetim durumu |
| **Komutan & Kanıt Girişi** | `/api/commander/inject` · `/api/commander/phone-probe` · `/api/commander/dispatch` | Operatöre özel elle kanıt kaydı ve açık rızalı telefon kontrolü (`/api/commander/dispatch` doğrudan tekil ajan emri için **kapalıdır — 503 döner**) |
| **Görev & Hafıza** | `/api/initiate` · `/api/tasks` · `/api/tasks/{id}` · `/api/tasks/{id}/…` · `/api/memory/*` | Görev başlatma, durdurma, devam ettirme, grafik/değişim/kristal hafıza okuma ve kalıntısız silme |
| **Kasa & Güvenlik** | `/api/vault/*` · `/api/minor/*` · `/api/target/preflight` | Yetki kasası, 18+ koruma kilidi ve ön uygunluk kontrolü |
| **Herkese Açık Vitrin** | `/api/public/demo-reports` · `/api/public/demo-reports/{id}` · `/api/public/notice` | Giriş gerektirmeyen 2 **SENTETİK** örnek rapor ve yasal aydınlatma metni |
| **Yetenek, Lilith & MCP** | `/api/lilith/*` · `/api/hooks/*` · `/api/company/*` · `/api/jury/*` · `/api/language/*` · `/api/media/*` · `/api/report/*` · `/api/mcp/status` · `/api/browser/*` | Strateji hattı, sınırlı alan adı yüzey kontrolü, yerel jüri, çeviri, medya adli inceleme, rapor üretimi, MCP durumu ve canlı tarayıcı |
| **Mobil & Standart Uyum** | `/api/mobile/coach` · `/v1/models` · `/v1/chat/completions` | Android koç köprüsü ve standart sohbet istemcisi uyumu |
| **Canlı Akış** | `WS /ws/{client_id}` | Anlık ilerleme (`snapshot_update`) ve sonuç (`result`) akışı |

---

## 12 · Sürüm ve Olgunluk Özeti

| Aşama | Özet |
|---|---|
| **P0 – P5** | Güvenlik ve açık rıza kapıları, bağlantı çözümleme, çapraz sinyal eşleştirme, Lilith CLI-only ayrımı ve kanıt mührü |
| **P6 – P10** | Ölü kod bekçisi, Aspasia komut döngüsü, otomatik doğrulanan belge sayaçları ve telefon/kullanıcı adı bağlantı hatları |
| **M0 – M2 (Güncel)** | 5 aşamalı çalışma zamanı denetimi, sade 3 adımlı açılış akışı, ekranda Yaşam Kırılması ve 3 kademeli yetenek dürüstlüğü gösterimi, tüm hafıza/kural depolarında operatör izolasyonu ve kalıntısız silme |

Ayrıntılı geçmiş için **[CHANGELOG.md](CHANGELOG.md)** ve **[docs/reports/RELEASE_EVIDENCE.md](docs/reports/RELEASE_EVIDENCE.md)** belgelerine bakabilirsiniz.

---

## 13 · Durum tablosu: ölçülen çalışma ↔ DOĞRULANMADI

**ÖLÇÜLEBİLDİ (otomatik test ve çalışma zamanı denetimiyle doğrulandı):**

| Ne | Ölçüm |
|---|---|
| Sunucu ve üretim kilitleri | `/health` → **200** · `/api/telemetry` → **200** (28 yetenek) · üretim modunda şifresiz ve harcama tavansız açılış reddedilir |
| Kayıtlı ajanlar | `/api/aspasia/state` → **14** görev ajanı (`ENABLE_INTERPRETER=true` ile +1 isteğe bağlı `interpreter`) |
| Yaşam Kırılması & Hafıza Kristali | `PinealExecutor` içinde 7 sütun sonrası `life_rupture` çalışır, kanıt zincirine ve arayüz kartına yazılır; `MemoryCrystal` 256 boyutlu yerel deterministik karmayla dış ağsız geri çağırma yapar |
| Test ve kalite kapıları | Arka uç: **3600 passed** (`pytest`, kapsam **>%85**, eşik %80) · Ön yüz: **43/43** (`vitest`), `svelte-check` **0 hata / 0 uyarı**, üretim derlemesi ve Chromium duman testi başarılı · `ruff check .` temiz |
| Denetim bekçileri | `audit_regression.py` → **✓ BEKÇİ GEÇTİ** · `dead_code_audit.py` → **0** ölü modül/fonksiyon/bileşen |
| Monolit sınırı | `backend/api.py` **5705** satır (tavan 5907; yeni uçlar `backend/routes/` modüllerinde tutulur) |
| Revert-doğrulama | `scripts/revert_verification_p9.py` → **8/8** düzeltme geri alındığında ilgili test kırmızıya döner ve dosya otomatik geri yüklenir |
| Operatör izolasyonu & silme | `DELETE /api/tasks/{id}` ham görev, kristal hafıza, değişim kaydı, anlamsal bellek, kontrol noktası ve sahiplik izlerini sıfır kalıntıyla siler; `/api/override` ve `/api/commander/inject` dahil tüm kural/hafıza yolları operatör bazında izoledir |
| Çağrı yeri olmayan uçlar | 86 benzersiz HTTP yolu: **70**'i UI/edge worker'dan, **85**'i testlerden çağrılıyor; **0**'ının çağrı yeri yok. Ölçüm `tests/unit/test_http_endpoint_call_sites.py` ile kilitli |

**DOĞRULANMADI (sebebiyle):**

| Ne | Sebep |
|---|---|
| Tüm harici servislerin gerçek anahtarlarla canlı uçtan uca koşusu | Otomatik CI ortamında kasa kilitli ve dış servis anahtarları kapalıdır; canlı kabul operatör ortamında yürütülür |
| Canlı OpenRouter katalog çapraz doğrulaması | GitHub ortamında `OPENROUTER_API_KEY` gizli anahtarı tanımlı olmadığında yalnız yerel katalog sözleşmesi koşar |
| Canlı Instagram / X oturumlu kazıma | Dış ağ erişimi ve canlı platform hesap havuzu operatör ortamına bağlıdır (`no_session_pool` durumunda sahte veri üretilmez) |
| Tam kapsamlı kurumsal itibar ve şirket analizi | Henüz ürünleştirilmedi; mevcut `sensor.company.*` uçları yalnızca temel alan adı yüzey kontrolü yapar |
| Hedef kişinin hukuki açık rızasının bağımsız teyidi | Kod operatör beyanını (`subject_consent=true`) zorunlu tutar; hukuki geçerlilik ve KVKK uyumu operatörün sorumluluğundadır |
| Kasa dosyasının disk üzerinde şifrelenmesi | `.pineal_vault.json` bir sır kasası değil, yerel yetki mandalıdır; sürüm kontrolüne girmez ve günlüklerden maskelenir |

---

## 14 · Depo Haritası

<!-- MIMARI_HARITA:BASLA — bu blok `python scripts/mimari_harita.py` ile üretilir; elle düzenlemeyin -->

### Sistemin haritası (otomatik özet)

Yeni gelen biri için tek giriş noktası: **[docs/MIMARI_HARITA.md](docs/MIMARI_HARITA.md)** —
her modül, ajan, yetenek, kapı ve arayüz dosyası için *nerede · kim tetikler · neyi tetikler ·
hangi testle kanıtlı · tek doğrulama komutu*. Bu özet ve tam harita **koddan üretilir**; bir parça
eklenip testsiz kalırsa ya da harita bayatlarsa otomatik kontrol (CI) kırmızı yanar.

| Parça | Adet | S1 kanıtlı | S2 kanıtlı | S3 kanıtlı |
| --- | ---: | ---: | ---: | ---: |
| Python modülü (agent_core + backend) | 224 | 207 | 216/216 | 182/216 |
| Ajan (yürütücüye kayıtlı: 14 + 1 koşullu) | 15 | 15 | 15/15 | 13/15 |
| Yetenek (defterde) | 28 | 28 | 28/28 | 28/28 |
| Kapı (yerleşik + bayrak + çocuk kilidi) | 22 | 22 | — | — |
| Arayüz dosyası (Svelte/TS) | 42 | 42 | — | — |
| HTTP/WebSocket ucu (FastAPI rota tablosu) | 86 | — | — | — |
| Tetikleme kenarı | 1045 | — | — | — |

*S1* = bir test bu parçayı hedefliyor · *S2* = parçanın kodu bir testte **gerçekten çalıştı** ·
*S3* = gerçek boru hattı (uçtan uca) testinin içinde çalıştı.
Bağlantı kanıtı: ölçülen 804 bağlantının 772 tanesinde iki parça aynı testte birlikte çalıştı.

**Katmanlar ve kim kimi tetikliyor** (oklar tetikleme yönünde, sayı = bağlantı adedi):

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

**Ana zincirler (omurga · 7)** — her halka kodda gerçek bir çağrı; ✅ = iki ucu aynı testte birlikte çalıştı:

| Zincir | Halka | Durum |
| --- | ---: | --- |
| Analiz akışı: API → yürütücü → rota → ajanlar → doğrulama kapısı | 7 | ✅ 7/7 |
| Deterministik 7 sütun: yürütücü → orkestratör → motorlar | 4 | ✅ 4/4 |
| Kanıt → iddia birleştirme → hüküm (sentez yalnız kanıt kimliğiyle) | 4 | ✅ 4/4 |
| Hafıza katmanları: kristal + geriye dönük hafıza + değişim izleme | 5 | ✅ 5/5 |
| Yetenek omurgası: koşucu → defter + politika kapısı → adaptör | 5 | ✅ 5/5 |
| Güvenlik kapıları HTTP girişinde: kasa + çocuk kilidi + rıza | 3 | ✅ 3/3 |
| Aspasia sohbeti (gözlemci; karar vermez) | 2 | ✅ 2/2 |

**Hızlı bulucu** — sık sorulan parçalar nerede, nasıl kanıtlı:

| Parça | Nerede | Kanıt |
| --- | --- | --- |
| Yürütücü (görev orkestrası) | `agent_core/task_executor.py` | S1:40 S2:✅ S3:✅ |
| Rota seçimi (hangi ajan koşar) | `agent_core/services/cognitive_router.py` | S1:5 S2:✅ S3:✅ |
| MemoryCrystal (kristal hafıza) | `agent_core/services/memory_crystal.py` | S1:6 S2:✅ S3:✅ |
| HindsightMemory (geriye dönük hafıza) | `agent_core/services/hindsight_memory.py` | S1:4 S2:✅ S3:✅ |
| ChangeTracker (değişim izleme) | `agent_core/services/change_tracker.py` | S1:4 S2:✅ S3:✅ |
| Kanonik hafıza | `agent_core/services/canonical_memory.py` | S1:19 S2:✅ S3:✅ |
| PolicyKernel (yetenek kapıları) | `agent_core/capabilities/policy.py` | S1:13 S2:✅ S3:✅ |
| MinorGate (çocuk kilidi) | `agent_core/safety/minor_gate.py` | S1:5 S2:✅ S3:✅ |
| Vault (kasa mandalı) | `agent_core/scraper/vault_gate.py` | S1:5 S2:✅ S3:✅ |
| Rıza defteri | `agent_core/services/consent_ledger.py` | S1:4 S2:✅ S3:✅ |
| Yetenek koşucusu / defteri | `agent_core/capabilities/runner.py` | S1:12 S2:✅ S3:✅ |
| İddia kapısı (kanıtsız iddia engeli) | `agent_core/services/claim_decision_gate.py` | S1:4 S2:✅ S3:✅ |
| Hüküm sentezi | `agent_core/services/verdict_synthesizer.py` | S1:5 S2:✅ S3:✅ |
| LLM ağ geçidi | `agent_core/services/llm_gateway.py` | S1:68 S2:✅ S3:✅ |
| Arayüz kökü | `frontend/src/App.svelte` | S1:6 |

Tek parça sorgusu: `python scripts/mimari_harita.py nerede <ad>` · testiyle yeniden doğrula:
`python scripts/mimari_harita.py dogrula <ad>` (ör. `nerede memory_crystal`).

<!-- MIMARI_HARITA:BITIR -->

**Klasörler:**

| Klasör | İçeriği |
|---|---|
| `backend/` | Sunucu yüzeyi (`api.py` ve `routes/` modülleri), servisler ve güvenlik katmanı |
| `agent_core/` | Görev yürütücü (`task_executor.py`), 14 görev ajanı, 7 dalga motoru, Yaşam Kırılması (`lifecycle/`), 28 yetenek omurgası, MCP sunucusu (`mcp/`), gölge/NLP katmanı ve bellek servisleri |
| `frontend/src/` | Birleşik çalışma ekranı (`UnifiedPinealCockpit.svelte` ve `components/cockpit/` altındaki 15 modüler ekran/pencere) |
| `android/` | Ayrı yayın döngülü mobil uygulama kaynakları (`POST /api/mobile/coach` sunucu köprüsünü kullanır; mağaza dağıtımı ayrıdır) |
| `extensions/chrome-linkedin/` | Ayrı tarayıcı eklentisi kaynakları |
| `rust_core/` | Deneysel yardımcı Rust kodu (CI'da derlenir ancak canlı ürün kararlarına bağlı değildir) |
| `functions/` · `worker.ts` | Kenar sunucu yönlendirme vekilleri |
| `tests/` | 326 test modülü (birim, entegrasyon, güvenlik, sözleşme ve tarayıcı duman testleri) |
| `scripts/` | Envanter üreteci, ölü kod denetçisi, regresyon bekçisi, MCP yetenek dışa aktarımı ve doğrulama araçları |
| `docs/` | Tüzük, mimari belgeler, denetim raporları ve tam dosya envanteri |
| `config/` | Model yönlendirme, sağlayıcı kataloğu ve karar eşikleri |

**Tam ve aranabilir harita:** **[docs/envanter.html](docs/envanter.html)** —
897 dosya, klasör klasör, her dosyanın açıklaması; `python scripts/generate_inventory_page.py`
ile yenilenir ve otomatik kontrolde tazeliği denetlenir.

**İlgili Belgeler:** [docs/MIMARI_HARITA.md](docs/MIMARI_HARITA.md) (koddan üretilen kanıt haritası: nerede · kim tetikler · nasıl kanıtlı) · [ARCHITECTURE.md](ARCHITECTURE.md) · [README_TECHNICAL.md](README_TECHNICAL.md) · [GO_LIVE.md](GO_LIVE.md) · [RUNBOOK.md](RUNBOOK.md) · [docs/PINEAL_TUZUK.md](docs/PINEAL_TUZUK.md)

---

## 15 · Kalite ve Doğrulama Komutları

```bash
.venv/bin/python -m pytest tests -q --cov --cov-fail-under=80   # 3600 passed
.venv/bin/ruff check .                                           # temiz
cd frontend && npm test && npm run check && npm run build        # 43/43 test + derleme
.venv/bin/python scripts/dead_code_audit.py                      # ölü kod yok
.venv/bin/python scripts/audit_regression.py                     # denetim bekçisi
.venv/bin/python scripts/revert_verification_p9.py               # 8/8 revert kilidi
.venv/bin/python scripts/mimari_harita.py --check                # mimari harita + README özeti güncel mi
```
