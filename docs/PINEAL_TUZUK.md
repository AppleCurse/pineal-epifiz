# PINEAL EPİFİZ — STRATEJİK İSTİHBARAT VE İLETİŞİM MANİFESTOSU

**Sürüm:** v3.1 (Hukuk ve Rıza Kapısı Hizalı Çekirdek)  
**Tarih:** 2026-11-28  

---

## 1. Sistemin Gerçek Kimliği ve Doğuş Amacı

Pineal Epifiz, sahte bürokratik gösteriş için değil; açık kaynak kanıt disiplini ve hukuki sorumluluk sınırları içinde çalışan stratejik analiz için kurulmuştur:

> *"Açık kaynak dijital izleri kanıt zinciriyle analiz et; gözlem, ölçüm ve yorumu birbirinden ayır; yasal ve etik sınırlar içinde en doğru stratejik iletişim çerçevesini kur."*

Pineal Epifiz; **Katman 1 (Kanıtlı Derin Güvenilirlik & Risk Radarı)** ile **Katman 2'yi (Stratejik Karar Verici Analizi & İletişim Pusulası)** birleştiren otonom bir istihbarat ve rezonans platformudur.

---

## 2. Zorunlu Güvenlik ve Hukuk Kapıları: Çocuk Koruması (`MinorGate`) + Açık Rıza Beyanı (`subject_consent`)

**Bu kurallar fail-closed çalışır; atlanamaz veya sessizce varsayılamaz:**

1. **18 yaşından küçük her birey çocuktur (`MinorGate` — Mutlak Kırmızı Çizgi).**
2. Normal koşullarda hiçbir çocuk, rıza beyanından bağımsız olarak hiçbir sebeple araştırılamaz. Profil, zaman çizelgesi, ağ ve görsel analizleri çocuk vakalarında tüm politika kapılarından **önce** kilitlenir (`agent_core/safety/minor_gate.py`).
3. **`MinorGate` için TEK İSTİSNA:** Resmi kayıp / adli acil durum vakalarıdır (ailenin bilgisi, resmi gerekçe, doğrulama ve en az 2 konsorsiyum onayı şartıyla; ham kimlik yazılmadan `memory/ledger/minor-cases.jsonl` kaydına işlenir).
4. **Bireysel yetişkin hedeflerde fail-closed `subject_consent` (`consent`) kapısı zorunludur:** Kişisel veri işleyen bireysel hedef analizlerinde (`POST /api/initiate`, `POST /api/brain/scan`, `POST /api/commander/scan` ve `PolicyKernel` `consent` kapısı) operatörün 6698 sayılı KVKK md. 4–6 kapsamındaki açık rıza / işleme koşulu beyanı (`subject_consent=True`) olmadan akış başlatılmaz (`423 CONSENT_REQUIRED` / `policy:consent_not_declared` / `policy:consent_missing`). Çekirdek dış dünyadaki rızayı bağımsız olarak doğrulayamaz; beyanı zorunlu tutar ve beyanın hukuki sorumluluğu operatörde kalır (`agent_core/legal/__init__.py`, `GET /api/public/notice`). Tüzel kişi / alan adı incelemesi (`company_recon`) bireysel kişisel veri akışından ayrıdır.

---

## 3. Temel Operasyonel İlkeler

### 3.1. Karakter, Motivasyon ve Bilişsel Harita Serbestisi
* Modelin hedef kişi hakkında bilişsel profil, motivasyon haritası, müzakere üslubu, tutku eksenleri (`PassionMapper`) ve sürtünme noktaları (`FrictionDetector`) çıkarması engellenemez.
* Sahte ahlakçı susturucular ve modeli felç eden epistemik kelepçeler (güven skorunu `0.0`'a çekip çıktıyı silen filtreler) kaldırılmıştır.

### 3.2. Sıfır Halüsinasyon ve Kanıt Dayanağı
* Analizler kuru sallama veya falcılıkla yapılamaz. Çıkarılan her karakter ve motivasyon tespiti, hedefin açık kaynaklardaki gerçek ifadelerine (`quote_guard`), biyografisine ve zaman serisi ritmine dayanır.
* Sistem veriyi ölçer, doğrular ve bu veriden stratejik anlam üretir.

### 3.3. Dürüstlük: Kör Yetenek Yoktur
* Arayüzde veya API'de sahte durum gösterilmez (`simulation = False`).
* Bir yetenek hazırsa `available = True` der; harici paket, hesap havuzu veya servis eksikse `available = False` diyerek eksik olan bileşeni dürüstçe bildirir.

### 3.4. Nihai Çıktı: Eyleme Dönüşen Stratejik İletişim
* Sistemin amacı kuru bir adli dosya yığını oluşturmak değildir.
* Analiz edilen verinin nihai meyvesi: **3 Kartlı Yönetici İstihbarat Dosyası** ve hedefe atılacak kanıtlı, etkileyici **3 Hamleli İlk Temas Satranç Ağacıdır** (`HookStudio`).
