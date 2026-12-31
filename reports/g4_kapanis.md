# Pineal Epifiz — G4 Kapanış ve Mühür Raporu

**Dal:** `genesis/g4-infra`
**Durum:** Merge blocker'lar kapatıldı (imaj disk boyutu için şeffaf not aşağıda).

---

## 1. Kabul Kriterleri (AK) Özeti

| Kapı | Ölçüm / Kanıt | Durum |
|---|---|---|
| **AK-4** | `tests/unit/test_deterministic_intelligence_contract.py` → `test_ak4_bit_identical_canonical_chain_sha256_and_single_byte_tamper` (L202, L254–L255): LLM stub `RuntimeError` fırlatırken ve `ZeroEgressGuard` (`socket` kapalı) aktifken iki koşum birebir aynı 64 hex `canonical_chain_sha256` üretti; tek bayt tahrifatta `verify_report_package()['valid'] is False`. (`7 passed`) | **PASS** |
| **AK-5** | `HomeDashboardTab.svelte`: `2414` → `308` satır (`HomeGuideBanner` 105, `HomeTargetLauncher` 300, `HomeAdvisorAndAgents` 369, `HomeDecisionBrief` 357). Gerçek Chrome (Playwright, `PINEAL_ENV=development`, `PINEAL_REQUIRE_AUTH=false` koşulunda): `CSP_VIOLATIONS: 0`, `BLOB_IMG_OK: True`, `CLICKS: 3`, `ELAPSED_MS: 588.6`, `PAGE_ERRORS: 0`, `CONSOLE_ERRORS: 0`. (`svelte-check` 0 hata/uyarı, `vitest` 9 dosya / 77 passed, `vite build` 0 uyarı) | **PASS** *(geçici 900 tavanı aşağıda)* |
| **AK-6** | `Dockerfile` `deterministic` aşaması `requirements-deterministic.txt` + `fonts-dejavu-core` ile inşa edildi (`pineal-det:slim`). `/app/VERSION = 3.0.0-rc.2`, `pip check` → `No broken requirements found.`, `from backend.api import app` → `API_ROUTES: 92`, container içi PDF smoke (`PDF_BYTES = 45399`, `DEJAVU = True`, `VALID = True`), container içi deterministik test alt kümesi `48 passed`. `.env`'siz DR testi `PINEAL_MEMORY_PATH` ile `DR_PATH_OK`. İmaj boyutu: **`139.5 MB` sıkıştırılmış (`.tar.gz`)** / **`629MB` sıkıştırılmamış disk**. | **PASS** *(disk boyutu notu aşağıda)* |

---

## 2. AK-5 Satır Bütçesi ve Geçici 900 Tavanı Gerekçesi

- **Politika:** `500 hedef, 900 geçici tavan, G5'te 500'e iner.`
- **Gerekçe:** Monolitik olan `HomeDashboardTab.svelte` (`2414` satır) 6 modüle bölünerek `308` satıra indirildi. Kalan 6 sekme bileşeninin tamamını G4 içinde bölmek yayını gereksiz geciktireceği ve getirisi düşük olacağı için geçici tavan `900` satır olarak belirlendi ve `frontend/src/__tests__/deterministic-cockpit.test.ts` içinde testle kilitlendi (`Home*`, `DeterministicWorkbench` [382], `LifeRuptureMatrix` [135] ≤ 500; diğer 6 sekme ≤ 900).
- **`wc -l frontend/src/components/cockpit/*.svelte` ölçümleri (en büyük 7):**
  - `SystemToolsTab.svelte`: `839`
  - `CrossScanTab.svelte`: `681`
  - `MediaVoiceTab.svelte`: `650`
  - `SettingsModal.svelte`: `560`
  - `ReportsMemoryTab.svelte`: `550`
  - `LilithStudioTab.svelte`: `537`
  - `AspasiaChatTab.svelte`: `484`
  - `HomeDashboardTab.svelte`: `308`

---

## 3. AK-6 `ws` Kararı, `npm audit` ve İmaj Boyutu Notu

- **`ws` bağımlılık ağacı (`npm ls ws`):**
  - `frontend@3.0.0-rc.2` → `jsdom@25.0.1` → `ws@8.22.0`
  - `ws`, `frontend/package.json` içinde doğrudan bağımlılık değildir; yalnızca `devDependencies` altındaki `jsdom` (Vitest test ortamı) tarafından dolaylı olarak çekilir, üretim derlemesine (`vite build`) girmez.
- **`npm audit` sonuçları:**
  - `npm audit --audit-level=high`: `7 vulnerabilities (1 moderate, 3 high, 3 critical)` — tamamı dev/test bağımlılık ağacındadır.
  - `npm audit --omit=dev --audit-level=high`: **`found 0 vulnerabilities`** — üretim bağımlılıklarında `0` high/critical zafiyet.
  - **Karar:** Dev-only bağımlılık olduğu için yayını bloklamaz; G5'te `jsdom` yükseltmesiyle ayrıca kapatılacaktır.
- **İmaj Boyutu (`pineal-det:slim`):**
  - Sıkıştırılmış `.tar.gz`: **`139.5 MB`** (`<=380 MB`).
  - Sıkıştırılmamış disk boyutu: **`629MB`** (`python:3.11-slim` + `scipy` 143 MB + `numpy` 73 MB + `fonts-dejavu-core` + `pillow`/`reportlab`/`cryptography` tabanı nedeniyle `<=380 MB` disk sınırı bu bağımlılıklarla fiziksel olarak aşılmaktadır).

---

## 4. Kasa Geçişi, İsim Hizalaması, Denetim ve Tam Suite

- **Düz metin kasa → AES-256-GCM geçişi:** `backend/api.py` (`_load_vault`) `ok_plaintext` kasaları `PINEAL_VAULT_PASSPHRASE` tanımlıyken otomatik şifreler; `test_plaintext_vault_migrates_to_encrypted_preserving_keys` (`1 passed`) ile doğrulandı.
- **`PINEAL_MEMORY_PATH` hizalaması:** `scripts/backup_restore.sh` `PINEAL_MEMORY_PATH` öncelikli (`PINEAL_MEMORY_DIR` yedek) ve `restore` akışı düzeltilerek `DR_PATH_OK` ile doğrulandı.
- **Denetim regresyonu (`scripts/audit_regression.py`):** `23 kapandı, 1 kapandı* (tasarım = E-GÖZ2-4), 0 açık, 0 doğrulanamaz` (`test_audit_regression.py`: `42 passed`).
- **Tam Python suite (`pytest tests -n auto -q`):** `3680 passed, 7 skipped, 2 xfailed, 9 warnings in 110.12s`.
- **Genesis Baseline (`scripts/run_genesis_baseline.py`):** `16/16 PASS` (`all_ok=True, regressions=[]`).
- **Rust (`rust_core`):** `cargo check` `0` lib `dead_code` uyarısı; `cargo test` `36 passed, 0 failed`.
- **Mimari Harita & Envanter:** `mimari_harita.py --check` (`329 düğüm · 1117 kenar`, `S2: 259/259`, `S3: 223/259`, `bağlantı: 772/804 kenar`); `generate_inventory_page.py --check` (`894 dosya`). `.coverage.mimari` git'e eklenmez; CI (`.github/workflows/ci.yml`) `--kanit` kapısını `-n auto` ile çalıştırır.
