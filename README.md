# Pineal Epifiz

**Kanıtlı Açık Kaynak Profil Araştırması, Çoklu Platform İz Doğrulaması ve İletişim Hazırlığı Çalışma Alanı**

Pineal Epifiz; herkese açık sosyal medya profillerini, açık web izlerini ve paylaşım örüntülerini **kaynağıyla birlikte** toplayan, ölçen ve anlaşılır bir rapora dönüştüren tek ekranlı bir çalışma masasıdır. Sistemin temel ilkesi basittir: **kanıtı olmayan hiçbir söz olgu gibi yazılmaz; veri alınamadıysa uydurma tahmin üretilmez, neden alınamadığı açıkça söylenir.**

---

## Bugün Gerçekten Ne Yapar, Henüz Ne Değildir?

İlk kez bakan bir kullanıcı için sistemin bugünkü gerçek sınırları şöyledir:

### Bugün Hazır ve Güçlü Olan Alanlar
1. **Açık Profil İncelemesi ve Kanıtlı Özet:** Herkese açık Instagram veya X hesaplarındaki biyografi, gönderi metinleri, görsel ipuçları ve paylaşım saatlerini toplar; yedi inceleme alanında kaynağıyla birlikte özetler.
2. **Çoklu Platform Ayak İzi (Çapraz Tarama):** Kullanıcı adı, e-posta veya telefon numarası üzerinden herkese açık platform izlerini tek ekranda kontrol eder.
3. **İletişim Hazırlığı ve Danışmanlık:** İncelenen profilin ilgi alanları ve iletişim üslubu üzerinden sohbet masası (**Aspasia**) ve isteğe bağlı ilk mesaj hazırlığı sunar.
4. **Raporlama, Hafıza ve Tam Silme:** Bulguları düzenli raporlara dönüştürür; çoklu kullanıcıda herkesin çalışma alanını birbirinden ayırır ve silinen bir görevden geride hiçbir türev iz bırakmaz.

### Henüz Tam Bir Ürün Olmayan Alanlar (Gelecek Yol Haritası)
* **Kurumsal İtibar ve Şirket İncelemesi:** Sistemde bugün tam kapsamlı bir **şirket veya kurumsal itibar analizi ürünü yoktur.** Yalnızca girilen bir alan adının kendi yayınladığı sayfa etiketlerine, site haritasına ve açık iletişim adreslerine bakan sınırlı bir *Site & Alan Adı Yüzey Kontrolü* yardımcı aracı bulunur. Kapsamlı kurumsal inceleme ve yönetici raporu paketi ayrı bir ürün adımı olarak yol haritasındadır.

---

## 1 · Bu Kılavuz Nasıl Okunur?

| Kim Okuyor? | Nereye Bakmalı? |
|---|---|
| İlk kez gelen ve ürünün ne işe yaradığını merak eden kullanıcı | Üstteki özet ile **2, 4, 9 ve 10.** bölümler |
| Kurulum yapıp ekranı açmak isteyen operatör | **8 ve 9.** bölümler + [GO_LIVE.md](GO_LIVE.md) |
| "Neler gerçekten ölçüldü, neler dış bağlantı bekliyor?" diyen denetçi | **7 ve 13.** bölümler |
| Teknik mimariyi ve iç bileşenleri inceleyen geliştirici | **3, 5, 6, 11, 14 ve 15.** bölümler |

Bu belgede yer alan tüm sayılar, bileşen adları ve durum tabloları otomatik doğrulama testleriyle canlı sistem üzerinden kontrol edilir; doğrulanmamış hiçbir özellik "hazır" diye etiketlenmez.

---

## 2 · Sistem Adım Adım Nasıl İşler?

Herkese açık bir sosyal medya profilini veya açık kaynak izini verdiğinizde sistem beş adımda çalışır:

1. **Toplar** — Açık gönderiler, biyografi, fotoğraflar, paylaşım zamanları, açık web araması sonuçları ve varsa kullanıcı adı / e-posta ayak izleri güvenlik ve açık rıza kontrolünden geçerek toplanır.
2. **Ölçer** — **7 dalga motoru** paylaşım zamanlarını ve metin ritmini sabit matematiksel formüllerle ölçer; bu katmanda yapay zekâ tahmini yapılmaz.
3. **Derinleştirir** — Koşullara uygun görev ajanları sırayla çalışır; her biri hangi kanıta dayandığını ve güven düzeyini açıkça yazar.
4. **Doğrular** — İddialar kaynak metinle ve dış bulgularla karşılaştırılır; tırnak içi alıntıların gerçekten kaynakta geçip geçmediği denetlenir.
5. **Sunar** — Sonuçlar birleşik çalışma ekranındaki yedi inceleme alanına ve konuşma masasına canlı olarak yansır.

---

## 3 · Çalışma Akışı (Özet Şema)

```
kullanıcı: "https://instagram.com/kullanici/ hesabını incele"
  │
  ├─ POST /api/aspasia/command  → doğal dil komutu doğrulanır; geçersizse uydurma görev açılmaz
  │
  ├─ POST /api/initiate         → görev başlar (kasa açık + bireysel hedefte subject_consent=true olmalı)
  │     ├─ güvenlik/politika omurgası: MinorGate (<18 engel) + PolicyKernel ({vault, consent, budget, rate})
  │     ├─ toplama kanalları: IG / X / web / e-posta / kullanıcı adı (tamamı politika kapısından geçer)
  │     ├─ 7 dalga motoru → zaman serisi ve metin ölçümleri
  │     ├─ uygun görev ajanları → kanıt + karar + alıntı denetimi
  │     └─ WS /ws/{client_id} → ekrana anlık ilerleme akışı
  │
  └─ GET /api/aspasia/state     → denetim görünümü (görev durumu, bütçe, kota, çağrı izi)
```

Ana akış: `backend/api.py` → `agent_core/task_executor.py` → `agent_core/services/cognitive_router.py` → `agent_core/capabilities/` → `agent_core/engines/`.
Biyografi veya gönderilerde tespit edilen profil bağlantıları (`detected_urls`) `agent_core/services/deep_profile_resolver.py` üzerinden otomatik olarak ilgili tarama kanalına aktarılır; yalın internet sitesi / kurum alan adları ise bireysel psikoloji ajanlarına sokulmaz.

---

## 4 · Ekranda Ne Görürsünüz?

Uygulama tek sayfalık (`frontend/src/App.svelte`) sadeleştirilmiş bir çalışma ekranı (`UnifiedPinealCockpit.svelte`) sunar:

* **3 Temel Bölüm (Sol Menüde Doğrudan Görünür):**
  1. **Ana Ekran (`HomeDashboardTab.svelte`):** Hedef girişi, 18+ ve açık rıza onayı, yedi inceleme alanı kartları ve genel özet.
  2. **Çapraz Tarama (`CrossScanTab.svelte`):** Kullanıcı adı, e-posta ve telefon numarası üzerinden çoklu platform izi kontrolü.
  3. **Raporlar & Hafıza (`ReportsMemoryTab.svelte`):** Üretilen raporlar, geçmiş görevler, kristal hafıza ve kalıntısız silme işlemleri.
* **Katlanabilir Uzman Araçları (6 Ek Çalışma Odası):**
  * **Aspasia Sohbet (`AspasiaChatTab.svelte`)**, **Lilith & İlk Mesaj (`LilithStudioTab.svelte`)**, **Medya & Ses (`MediaVoiceTab.svelte`)**, **Canlı Tarayıcı (`BrowserControlTab.svelte`)**, sınırlı **Site & Alan Adı Kontrolü (`CompanyTab.svelte`)** ve **Tüm Yetenekler (`SystemToolsTab.svelte`)**.
* **Yardımcı Pencereler:** `JuryConsensusPanel.svelte`, `CockpitHeader.svelte`, `CockpitSidebar.svelte`, `SettingsModal.svelte`, `HistoryReportModal.svelte`, `DemoAndTermsModal.svelte` (okunaklı Türkçe örnek rapor kartları), `NeuralTelemetryBoard.svelte` ve `SupportPanel.svelte`.

---

## 5 · Yedi Dalga Motoru (Sabit Ölçüm Katmanı)

Sistemde **7 dalga motoru** var (`agent_core/engines/`) — tamamı deterministik matematiksel ve istatistiksel kurallarla çalışır, dil modeli çağırmaz:

| Motor | Ne Ölçer? | Dosya |
|---|---|---|
| Frequency | Paylaşım saatlerinin ritmi, gece/gündüz dağılımı ve döngüsellik | `frequency_engine.py` |
| Seismos | Ani paylaşım ve ton sıçramaları, kırılma anları | `seismos_engine.py` |
| Void | Profilde hiç değinilmeyen boşluk alanları | `void_engine.py` |
| Strata | Zaman içindeki üslup ve odak değişimleri | `strata_engine.py` |
| Gravity | Kişinin sürekli geri döndüğü ana temalar | `gravity_engine.py` |
| Pulse | Cümle uzunluğu, noktalama ritmi ve anlatım temposu | `pulse_engine.py` |
| Key | Altı motorun çıktısını tek uyum vektöründe birleştiren özet | `key_engine.py` |

---

## 6 · On Dört Görev Ajanı

Sistemde **14 görev ajanı** var (`agent_core/task_executor.py`) — tamamı eldeki verinin yeterliliğine göre `CognitiveRouter` tarafından seçilerek sırayla çalıştırılır:

| Ajan | Görevi |
|---|---|
| `osint_investigator` | Kullanıcı adı ve e-posta ile açık kaynak ayak izi taraması |
| `autonomous_verifier` | Profildeki somut iddiaları açık kaynaklarla teyit eder |
| `authenticity_auditor` | Söylenen ile gözlenen paylaşım örüntüsü arasındaki tutarlılığı inceler |
| `human_behavior` | Günlük alışkanlık ve davranış örüntülerini özetler |
| `passion_mapper` | İlgi alanları, üretim ve merak başlıklarını haritalar |
| `friction_detector` | Hassasiyet, yorulma ve gerilim noktalarını belirler |
| `cognitive_profiler` | İletişim tonu ve anlatım yapısını çözümler |
| `mirror_truth` | Kör noktaları ve çelişkili beklentileri özetler |
| `resonance_calc` | İki profil arasındaki ortak zemini kanıt alanlarında karşılaştırır |
| `pattern_interrupt` | Sıradan kalıpları aşan doğal iletişim açılışları önerir |
| `resonance_synthesizer` | İlk temas ve ortak zemin özetini birleştirir |
| `depth_analyst` | 7 sütunlu derinlik çıktısının adli analizi |
| `shadow_executor` | Kanıt zincirine karışmayan yardımcı strateji yorumu üretir |
| `lilith_growth` | Motor ve profil özetinden strateji paketi üretir; tarihsel P3 kararı uyarınca `run_lilith.py` CLI-only hattıyla da tek kaynaktan çalışır ve `status.lilith_report` alanı kanıt zincirini kirletmez |

`ENABLE_INTERPRETER=true` ayarıyla isteğe bağlı 15. yardımcı (`interpreter`) açılabilir.

---

## 7 · Veri Toplama ve Sunum Kanalları (28 Yetenek)

Sistemde **28 yetenek** var (`agent_core/capabilities/`). Hiçbir kanal güvenlik ve izin kapısından geçmeden dış ağa çıkamaz:

* **4 temel yetenek** kutudan çıktığı haliyle hazırdır;
* **+11 yetenek (toplam 15)** ilgili izin bayrağı ve açık rıza ile devreye girer;
* **13 uzman yetenek** ek kütüphane veya dış servis bağlantısı gerektirir; kurulu değilse uydurma sonuç üretmez, açıkça yapılandırma uyarısı döner.

| Grup | Kayıtlı Yetenek Kimlikleri |
|---|---|
| Toplama (Sensör) | `sensor.ig.instagrapi` · `sensor.x.twscrape` · `sensor.search.searxng` · `sensor.web.agent_reach` · `sensor.identity.holehe` · `sensor.identity.maigret` · `sensor.identity.handle_probe` · `sensor.identity.phone_probe` · `sensor.company.harvester` · `sensor.company.people` · `sensor.company.seo` · `sensor.media.fetch` |
| Çıkarma | `extractor.identity.socid` · `extractor.web.crawl4ai` · `extractor.web.scrapling` · `extractor.web.trafilatura` · `extractor.text.language` · `extractor.text.translate_local` · `extractor.media.transcript` |
| Analiz | `analyzer.media.frames` · `analyzer.media.similarity` |
| Doğrulama | `verifier.jury.local` (yerel jüri) |
| Sunum | `renderer.report.pdf` · `renderer.report.diagram` · `renderer.report.video` · `voice.report.script` |
| Ses | `voice.tts.local` · `voice.stt.local` |

---

## 8 · Güvenlik, Gizlilik ve Dört Temel Kilit

| Kilit | Ne Sağlar? |
|---|---|
| **Kasa Kilidi (`vault`)** | Yetki anahtarı açılmadan dışarıya tek bir tarama veya model isteği çıkmaz. |
| **18+ ve Çocuk Koruma Kilidi (`MinorGate`)** | Reşit olmayan hedeflere yönelik işlemler kesin olarak durdurulur (`agent_core/safety/minor_gate.py`). |
| **Açık Rıza Kilidi (`subject_consent`)** | Bireysel hedef incelemelerinde 18+ ve KVKK açık rıza beyanı olmadan işlem başlatılmaz. |
| **Kanıt ve Alıntı Dürüstlüğü** | Kanıt yoksa sonuç uydurulmaz; tırnak içi alıntılar kaynak metne karşı denetlenir (`quote_guard`). |

Ayrıca bir görev silindiğinde ham görev dosyasının yanında kristal hafıza, değişim geçmişi, anlamsal bellek satırları ve sahiplik kayıtları kalıntısız temizlenir; çoklu operatör kullanımında her operatörün hafızası ve kuralları birbirinden izole edilir.

---

## 9 · Kurulum ve Çalıştırma

### Önerilen Kurulum (Tek Komutla Konteyner)

Canlı kullanım için önerilen birincil yöntem konteyner kurulumudur (güvenlik kilitleri ve tarayıcı bileşenleri hazır gelir):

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

Ardından tarayıcıda `http://localhost:8000` adresini açın. İlk adımda üst bardaki **Ayarlar / Kasa** bölümünden bağlantı anahtarınızı girerek kasayı açın (9Router kullanıyorsanız anahtar `sk-pineal` önekiyle başlamalıdır; ayrıntılar için [RUNBOOK.md](RUNBOOK.md) ve [GO_LIVE.md](GO_LIVE.md) belgelerine bakabilirsiniz).

---

## 10 · Sohbet Masasına (Aspasia) Neler Sorabilirsiniz?

Ekranın sohbet bölümünden doğal Türkçe ile hem mevcut inceleme hakkında soru sorabilir hem de yeni işlem başlatabilirsiniz:

* *"Şu an hangi adım çalışıyor?"*
* *"Bu profilde öne çıkan ilgi alanları ve kanıtları neler?"*
* *"Toplanan bulgular hangi kaynaktan geldi?"*
* *"Hangi özellikler şu an kapalı ve neden?"*

Yanıtlar yalnızca gerçek görev kayıtlarından üretilir; veri yoksa tahmin yürütülmez.

---

## 11 · API yüzeyi (86 HTTP ucu + 1 WebSocket)

> Teknik referans sayımı: `backend.api.app.routes` içinde **86** yol+metot çifti (**84** benzersiz yol) ve canlı akış için `WS /ws/{client_id}` bulunur.

| Alan | Başlıca Uçlar | Açıklama |
|---|---|---|
| **Aspasia** | `/api/aspasia/chat` · `/api/aspasia/command` · `/api/aspasia/state` | Doğal dil sohbeti, komut doğrulama ve çalışma durumu |
| **Komutan & Dağıtım** | `/api/commander/dispatch` · `/api/commander/inject` · `/api/commander/phone-probe` | Tekil ajan çalıştırma, kanıt ekleme ve açık rızalı telefon kontrolü |
| **Görev Yönetimi** | `/api/initiate` · `/api/tasks` · `/api/tasks/{id}` · `/api/tasks/{id}/…` | Görev başlatma, izleme, müdahale ve kalıntısız silme |
| **Kasa & Güvenlik** | `/api/vault/*` · `/api/minor/*` · `/api/target/preflight` | Yetki kasası, 18+ koruma kilidi ve ön uygunluk kontrolü |
| **Herkese Açık Vitrin** | `/api/public/demo-reports` · `/api/public/demo-reports/{id}` · `/api/public/notice` | Giriş gerektirmeyen 2 **SENTETİK** örnek rapor ve yasal aydınlatma metni |
| **Yetenek & Yardımcı Uçlar** | `/api/company/*` · `/api/jury/*` · `/api/language/*` · `/api/media/*` · `/api/report/*` · `/api/browser/*` | Sınırlı alan adı yüzey kontrolü, yerel jüri, dil, medya, rapor ve canlı tarayıcı |
| **Mobil & Uyumluluk** | `/api/mobile/coach` · `/v1/models` · `/v1/chat/completions` | Mobil koç köprüsü ve standart sohbet istemcisi uyumu |
| **Canlı Akış** | `WS /ws/{client_id}` | Anlık ilerleme (`snapshot_update`) ve sonuç (`result`) bildirimi |

---

## 12 · Sürüm Özeti (Temel Aşamalar)

| Aşama | Özet |
|---|---|
| **P0 – P5** | Güvenlik ve açık rıza kapıları, çoklu platform bağlantı çözümleme, çapraz sinyal eşleştirme, Lilith CLI-only ayrımı ve kanıt mührü |
| **P6 – P10** | Ölü kod bekçisi, Aspasia komut ve denetim döngüsü, doğrulanan belge sayaçları ve telefon/kullanıcı adı bağlantı hatları |
| **M0 – M2 (Güncel)** | Açık rıza ve mimari sözleşme eşitliği, 5 aşamalı çalışma zamanı denetimi, yapılandırılmış Türkçe örnek rapor vitrini, sadeleştirilmiş sol menü, kalıntısız görev silme, çoklu operatör izolasyonu ve genelleştirilmiş alıntı denetimi |

Ayrıntılı geçmiş için **[CHANGELOG.md](CHANGELOG.md)** ve **[docs/reports/RELEASE_EVIDENCE.md](docs/reports/RELEASE_EVIDENCE.md)** belgelerine bakabilirsiniz.

---

## 13 · Durum tablosu: ölçülen çalışma ↔ DOĞRULANMADI

**ÖLÇÜLEBİLDİ (otomatik test ve çalışma zamanı denetimiyle doğrulandı):**

| Ne | Ölçüm |
|---|---|
| Sunucu ve sağlık kapıları | `/health` → **200** · `/api/telemetry` → **200** (28 yetenek) · üretim modunda şifresiz ve harcama tavansız açılış reddedilir |
| Kayıtlı ajanlar | `/api/aspasia/state` → **14** görev ajanı (`ENABLE_INTERPRETER=true` ile +1 isteğe bağlı `interpreter`) |
| Kasa ve açık rıza kilidi | Kasa kilitliyken `POST /api/initiate` → **423 VAULT_LOCKED**; rıza beyanı yokken **451 CONSENT_REQUIRED** |
| Test ve kalite kapıları | Arka uç: **3319 passed, 8 skipped, 2 xfailed** (`pytest`) · Ön yüz: **36/36** (`vitest`), `svelte-check` **0 hata / 0 uyarı**, üretim derlemesi başarılı · `ruff check .` temiz |
| Denetim bekçileri | `audit_regression.py` → **✓ BEKÇİ GEÇTİ** · `dead_code_audit.py` → **0** ölü modül/fonksiyon/bileşen |
| Monolit sınırı | `backend/api.py` **5601** satır (tavan 5907; yeni uçlar `backend/routes/` modüllerinde tutulur) |
| Revert-doğrulama | `scripts/revert_verification_p9.py` → **8/8** düzeltme geri alındığında ilgili test kırmızıya döner ve dosya otomatik geri yüklenir |
| Çoklu operatör & silme | `DELETE /api/tasks/{id}` ham görev, kristal hafıza, değişim kaydı, anlamsal bellek, kontrol noktası ve sahiplik izlerini sıfır kalıntıyla siler; operatör ad alanları birbirinden izoledir |
| Çağrı yeri olmayan uçlar | 84 benzersiz HTTP yolu: **66**'sı UI/edge worker'dan, **81**'si testlerden çağrılıyor; **1**'sinin çağrı yeri yok (`/api/tasks/{task_id}/changes`). Ölçüm `tests/unit/test_http_endpoint_call_sites.py` ile kilitli |

**DOĞRULANMADI (sebebiyle):**

| Ne | Sebep |
|---|---|
| Canlı 9Router ile uçtan uca gerçek model koşusu | Yalıtılmış test ortamından yerel `127.0.0.1:20128` servisine bağlantı yok; canlı koşu operatör ortamında yapılır |
| Canlı Instagram / X oturumlu kazıma | Dış ağ erişimi ve canlı platform oturumu operatör ortamına bağlıdır |
| Canlı X (`twscrape`) hesap havuzu akışı | Operatör hesap havuzu eklenmeden `no_session_pool` döner; sahte veri üretilmez |
| Tam kapsamlı kurumsal itibar ve şirket analizi | Henüz ürünleştirilmedi; mevcut `sensor.company.*` uçları yalnızca temel alan adı yüzey kontrolü yapar |
| Kasa dosyasının disk üzerinde şifrelenmesi | `.pineal_vault.json` bir sır kasası değil, yerel yetki mandalıdır; sürüm kontrolüne girmez ve günlüklerden maskelenir |

---

## 14 · Depo Haritası

| Klasör | İçeriği |
|---|---|
| `backend/` | Sunucu yüzeyi (`api.py` ve `routes/` modülleri), servisler ve güvenlik katmanı |
| `agent_core/` | Görev yürütücü, 14 görev ajanı, 7 dalga motoru, 28 yetenek omurgası ve bellek servisleri |
| `frontend/src/` | Birleşik çalışma ekranı (`UnifiedPinealCockpit.svelte` ve `components/cockpit/` altındaki 15 modüler ekran/pencere) |
| `rust_core/` | İsteğe bağlı yardımcı Rust çekirdeği |
| `android/` | Ayrı yayın döngülü mobil istemci (`POST /api/mobile/coach` sunucu köprüsünü kullanır) |
| `functions/` · `worker.ts` | Kenar sunucu yönlendirme vekilleri |
| `tests/` | 306 test modülü (birim, entegrasyon, güvenlik ve sözleşme testleri) |
| `scripts/` | Envanter üreteci, ölü kod denetçisi, regresyon bekçisi ve doğrulama araçları |
| `docs/` | Tüzük, mimari belgeler, denetim raporları ve tam dosya envanteri |
| `config/` | Model yönlendirme, sağlayıcı kataloğu ve karar eşikleri |

**Tam ve aranabilir harita:** **[docs/envanter.html](docs/envanter.html)** —
827 dosya, klasör klasör, her dosyanın açıklaması; `python scripts/generate_inventory_page.py`
ile yenilenir ve otomatik kontrolde tazeliği denetlenir.

**İlgili Belgeler:** [ARCHITECTURE.md](ARCHITECTURE.md) · [README_TECHNICAL.md](README_TECHNICAL.md) · [GO_LIVE.md](GO_LIVE.md) · [RUNBOOK.md](RUNBOOK.md) · [docs/PINEAL_TUZUK.md](docs/PINEAL_TUZUK.md)

---

## 15 · Kalite ve Doğrulama Komutları

```bash
.venv/bin/python -m pytest tests -q --cov --cov-fail-under=80   # 3319 passed
.venv/bin/ruff check .                                           # temiz
cd frontend && npm test && npm run check && npm run build        # 36/36 test + derleme
.venv/bin/python scripts/dead_code_audit.py                      # ölü kod yok
.venv/bin/python scripts/audit_regression.py                     # denetim bekçisi
.venv/bin/python scripts/revert_verification_p9.py               # 8/8 revert kilidi
```
