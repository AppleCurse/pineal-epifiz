"""`scripts/verify_openrouter_catalog.py` kontratının kilidi.

NEDEN BU DOSYA VAR: CI'daki 11. adım 2026-10-14'te main'de düştü ve düşüşün
SEBEBİ hiçbir yerde okunamadı — betik hata satırlarını stderr'e yazıyordu, adım
yalnız stdout'u yakalıyordu; Actions logları da api.github.com'dan okunamıyor.
Üstelik bu betiğin HİÇ testi yoktu: yalnız CI'da koşuyordu, yani kırıldığında
yerelde kimse görmedi (bu deponun kendi kuralı: kilitlenmemiş bekçi yanlış
yeşil üretebilir, o zaman yokluğundan daha tehlikelidir).

Kilitlenen hükümler:

1. YEREL KONTRAT GERÇEKTEN ISIRIYOR — pinli fiyat kayarsa / model düşerse /
   ``:free`` rotası $0'dan farklıysa kırmızı.
2. ÜÇ HÜKÜM AYRI — ``FAIL`` (kayma), ``UNVERIFIED`` (ulaşılamadı: doğrulama
   YAPILMADI), ``SKIP`` (anahtar yok). Kesinti asla "geçti" diye sunulmaz;
   "canlı doğrulandı" yalnız gerçekten doğrulandıysa yazılır.
3. GEÇİCİ ARIZA YENİDEN DENENİR — ilk deneme düşerse ikinci denemede başarı
   yeterlidir; tek DNS sarsıntısı main'i kırmaz.
4. CI ADIMI SEBEBİ YAYINLAR — stderr yakalanır, kırılırsa ``::error``
   annotation'ı çıkar (bir daha kör kalmayalım).
"""

from __future__ import annotations

import importlib.util
import json
import sys
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "verify_openrouter_catalog.py"
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"

# `scripts/` paket değil; bekçi dosyadan yüklenir (test_audit_regression ile aynı desen).
_spec = importlib.util.spec_from_file_location("verify_openrouter_catalog", SCRIPT)
assert _spec and _spec.loader
oc = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = oc  # dataclass/annotation çözümü için gerekli
_spec.loader.exec_module(oc)

FREE_KEY = "OPENROUTER_API_KEY"


def _catalog(**overrides: object) -> dict:
    """Gerçek katalogu taban alıp istenen alanı bozar (uydurma katalog yazmayız)."""
    catalog = json.loads(oc.CATALOG_PATH.read_text(encoding="utf-8"))
    for dotted, value in overrides.items():
        provider_id, _, model_id = dotted.partition("::")
        for provider in catalog["providers"]:
            if provider["id"] != provider_id:
                continue
            if model_id:
                for model in provider["models"]:
                    if model["id"] == model_id:
                        model.update(value)  # type: ignore[arg-type]
            else:
                provider.update(value)  # type: ignore[arg-type]
    return catalog


@pytest.fixture()
def isolated_catalog(tmp_path, monkeypatch):
    def _install(catalog: dict) -> None:
        path = tmp_path / "provider_catalog.json"
        path.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
        monkeypatch.setattr(oc, "CATALOG_PATH", path)

    return _install


@pytest.fixture(autouse=True)
def no_real_sleep(monkeypatch):
    """Testler asla gerçekten beklemez; yeniden deneme uykusu sahtelenir."""
    monkeypatch.setattr(oc, "_live_sleep", lambda _seconds: None)


# ─────────────────────────────────────────────────────────────────────────────
# 1) YEREL KONTRAT GERÇEKTEN ISIRIYOR MU
# ─────────────────────────────────────────────────────────────────────────────
def test_committed_catalog_passes_the_local_contract():
    """Bugünün gerçeği: commit'li katalog pinlerle birebir."""
    assert oc.verify_local_catalog() == []


def test_local_contract_bites_on_price_drift(isolated_catalog):
    """Fiyat kayması sessizce geçemez — pinin anlamı budur."""
    pinned = oc.REQUIRED_OPENROUTTER["google/gemini-3.7-flash"]
    broken = _catalog(**{
        "openrouter::google/gemini-3.7-flash": {
            "pricing": {"input_per_million_usd": pinned[0] + 0.01,
                        "output_per_million_usd": pinned[1]}
        }
    })
    isolated_catalog(broken)
    failures = oc.verify_local_catalog()
    assert any("price drift" in f for f in failures), failures


def test_local_contract_bites_on_missing_model(isolated_catalog):
    catalog = _catalog()
    for provider in catalog["providers"]:
        if provider["id"] == "openrouter":
            provider["models"] = [
                m for m in provider["models"] if m["id"] != "google/gemini-3.7-flash"
            ]
    isolated_catalog(catalog)
    failures = oc.verify_local_catalog()
    assert any("missing from local catalog" in f for f in failures), failures


def test_free_route_can_never_be_priced_above_zero(isolated_catalog):
    """`:free` etiketi fiyata değil, kontrata dayanır: $0 değilse kırmızı."""
    free_id = sorted(oc.REQUIRED_NOUS_FREE)[0]
    free_model_id = free_id.split("/")[-1]
    catalog = _catalog()
    for provider in catalog["providers"]:
        if provider["id"] == "nous-research":
            for model in provider["models"]:
                if model["id"] == free_model_id or model["id"].endswith(free_model_id):
                    model["pricing"] = {"input_per_million_usd": 0.5,
                                        "output_per_million_usd": 0.5}
    isolated_catalog(catalog)
    failures = oc.verify_local_catalog()
    assert any("free" in f for f in failures), failures


def test_forbidden_free_route_stays_out_of_the_catalog(isolated_catalog):
    """Denetimle düşürülen ölü kayıt geri sızamaz."""
    catalog = _catalog()
    for provider in catalog["providers"]:
        if provider["id"] == "nous-research":
            provider["models"].append({
                "id": "google/gemma-3-27b-it:free",
                "pricing": {"input_per_million_usd": 0.0, "output_per_million_usd": 0.0},
            })
    isolated_catalog(catalog)
    failures = oc.verify_local_catalog()
    assert any("gemma-3-27b-it:free" in f for f in failures), failures


# ─────────────────────────────────────────────────────────────────────────────
# 2) ÜÇ HÜKÜM AYRI MI (fail / unverified / skip)
# ─────────────────────────────────────────────────────────────────────────────
def _payload(overrides: dict[str, tuple[float, float]] | None = None) -> bytes:
    """Canlı katalog yanıtını PİNLERDEN türetir.

    Sabit iki model yazmak yerine pin kümesi gezilir: kapsam büyüdüğünde
    (2026-10-14'te 2 -> 5 oldu) test kendiliğinden uyumlu kalır; aksi hâlde
    "missing from live catalog" yüzünden yanlış kırmızı üretirdi.
    """
    overrides = overrides or {}
    data = []
    for model_id, (pin_in, pin_out) in oc.REQUIRED_OPENROUTTER.items():
        live_in, live_out = overrides.get(model_id, (pin_in, pin_out))
        data.append({
            "id": model_id,
            "pricing": {"prompt": str(live_in / 1_000_000), "completion": str(live_out / 1_000_000)},
        })
    return json.dumps({"data": data}).encode()


class _Response:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *_exc) -> bool:
        return False


def test_live_match_yields_no_failures_and_no_unverified(monkeypatch):
    monkeypatch.setattr(
        oc.urllib.request, "urlopen",
        lambda *a, **k: _Response(_payload()),
    )
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert failures == [] and unverified is None


def test_live_price_drift_is_a_failure_not_an_unverified_start(monkeypatch):
    monkeypatch.setattr(
        oc.urllib.request, "urlopen",
        lambda *a, **k: _Response(_payload({"google/gemini-3.7-flash": (0.99, 3.75)})),
    )
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None, "katalog okunduysa 'doğrulanamadı' DENEMEZ"
    assert any("live input price" in f for f in failures), failures


def test_unreachable_service_is_unverified_and_never_verified(monkeypatch, capsys):
    def _boom(*_a, **_k):
        raise urllib.error.URLError("TLS/SSL connection has been closed")

    monkeypatch.setattr(oc.urllib.request, "urlopen", _boom)
    monkeypatch.setenv(FREE_KEY, "key")
    rc = oc.main()
    out, err = capsys.readouterr()
    assert rc == 0, "ağ kesintisi main'i kırmaz — ama doğrulandı da DEMEZ"
    assert "UNVERIFIED: live OpenRouter unreachable" in out, out
    assert "live OpenRouter models verified" not in out, (
        "doğrulanamayan bir koşu 'doğrulandı' diye sunulamaz"
    )
    assert "FAIL:" not in err, "kesinti, kayma hükmü değildir"


def test_missing_key_says_skip_without_pretending(monkeypatch, capsys):
    monkeypatch.delenv(FREE_KEY, raising=False)
    rc = oc.main()
    out, _ = capsys.readouterr()
    assert rc == 0
    assert "SKIP: live OpenRouter check" in out
    assert "live OpenRouter models verified" not in out


def test_failures_are_printed_where_ci_can_read_them(monkeypatch, capsys):
    """Hata satırı stdout'ta DE olmalı: CI çıktıyı oradan toplar.

    (2026-10-14 körlüğü: satırlar yalnız stderr'deydi, adım stdout'u okuyordu.)
    """
    monkeypatch.setenv(FREE_KEY, "key")
    monkeypatch.setattr(
        oc.urllib.request, "urlopen",
        lambda *a, **k: _Response(_payload({"google/gemini-3.7-flash": (0.99, 3.75)})),
    )
    rc = oc.main()
    out, err = capsys.readouterr()
    assert rc == 1
    assert "FAIL:" in err and "live input price" in err


# ─────────────────────────────────────────────────────────────────────────────
# 3) GEÇİCİ ARIZA YENİDEN DENENİR
# ─────────────────────────────────────────────────────────────────────────────
def test_transient_failure_is_retried_then_succeeds(monkeypatch):
    calls = {"n": 0}

    def _flaky(*_a, **_k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.URLError("geçici DNS sarsıntısı")
        return _Response(_payload())

    monkeypatch.setattr(oc.urllib.request, "urlopen", _flaky)
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert (failures, unverified) == ([], None)
    assert calls["n"] == 2, "tek sarsıntıda pes edilmez"


def test_retries_are_bounded_and_report_the_last_error(monkeypatch):
    calls = {"n": 0}

    def _always_down(*_a, **_k):
        calls["n"] += 1
        raise urllib.error.URLError("kapalı")

    monkeypatch.setattr(oc.urllib.request, "urlopen", _always_down)
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert failures == []
    assert unverified is not None and "unreachable" in unverified
    assert calls["n"] == oc._LIVE_MAX_ATTEMPTS, "deneme sayısı sabit ve sınırlı"


# ─────────────────────────────────────────────────────────────────────────────
# 5) KOPYALAR ARASI TUTARLILIK (kök onarım)
# ─────────────────────────────────────────────────────────────────────────────
def test_pinned_prices_agree_in_every_copy():
    """Aynı fiyat DÖRT yerde yaşıyor; dördü de aynı olmak ZORUNDA.

    Neden bu test var: 2026-10-14'te canlı kontrol, sol-pro'nun fiyatının
    $2/$10'dan $4/$20'ye çıktığını gösterdi. Fiyat şu dört kopyada duruyordu ve
    aralarındaki tutarlılığı denetleyen HİÇBİR şey yoktu:

      1. ``scripts/verify_openrouter_catalog.py`` → ``REQUIRED_OPENROUTTER`` (pin)
      2. ``config/provider_catalog.json`` → ``openrouter/<id>``
      3. ``agent_core/services/llm_gateway.py`` → ``LLMGateway.MODEL_PRICING``
         (harcama sayacı/spend cap BUNA bakar)
      4. ``agent_core/services/final_routing_policy.py`` → ``ROUTES[<id>@openrouter]``

    Kopyalardan biri güncellenip diğeri unutulursa harcama sayacı sessizce
    yanlış sayar (ölçülen: sol-pro'da tam 2×). Bu kilit o sınıfı kapatır.

    Kapsam dürüstçe: yalnız CANLI KONTROL EDİLEN pinli küme için eşitlik
    aranır (nous-research gibi kanal-indirimli fiyatlar bilinçli olarak farklı
    kanalları gösterir ve bu testin dışındadır).
    """
    from agent_core.services.final_routing_policy import ROUTES
    from agent_core.services.llm_gateway import LLMGateway

    catalog = json.loads(oc.CATALOG_PATH.read_text(encoding="utf-8"))
    katalog = {}
    for provider in catalog["providers"]:
        if provider["id"] != "openrouter":
            continue
        for model in provider.get("models", []):
            pricing = model.get("pricing") or {}
            katalog[model["id"]] = (
                pricing.get("input_per_million_usd"),
                pricing.get("output_per_million_usd"),
            )

    sorunlar: list[str] = []
    for model_id, pin in oc.REQUIRED_OPENROUTTER.items():
        if katalog.get(model_id) != pin:
            sorunlar.append(f"katalog[openrouter/{model_id}]={katalog.get(model_id)} != pin{tuple(pin)}")
        gateway = LLMGateway.MODEL_PRICING.get(model_id)
        if gateway is None or (gateway["in"], gateway["out"]) != tuple(pin):
            sorunlar.append(f"MODEL_PRICING[{model_id}]={gateway} != pin{tuple(pin)}")
        route = ROUTES.get(f"{model_id}@openrouter")
        if route is not None and (route.input_per_million_usd, route.output_per_million_usd) != tuple(pin):
            sorunlar.append(
                f"ROUTES[{model_id}@openrouter]="
                f"({route.input_per_million_usd}, {route.output_per_million_usd}) != pin{tuple(pin)}"
            )
    assert not sorunlar, "fiyat kopyaları ayrışmış:\n  " + "\n  ".join(sorunlar)


def test_pinned_live_coverage_includes_the_spend_cap_models():
    """Doğrulama kapsamı boşaltılamaz: harcama sayacının taşıdığı modeller pinli.

    ``anthropic/claude-sonnet-5`` · ``deepseek/deepseek-v4-flash`` ·
    ``deepseek/deepseek-v4-pro`` harcama tablosunda fiyatlıydı ama hiçbir canlı
    kontrol yoktu — yani "inanç" olarak duruyorlardı. Bu test, kapsamın sessizce
    daraltılmasını engeller (ölçülen inanç ≠ doğrulama).
    """
    from agent_core.services.llm_gateway import LLMGateway

    beklenen = {
        "anthropic/claude-sonnet-5",
        "deepseek/deepseek-v4-flash",
        "deepseek/deepseek-v4-pro",
        "upstage/solar-pro4",
        "inclusionai/ling-3.0-flash",
        "z-ai/glm-5.2",
        "x-ai/grok-4.6",
    }
    assert beklenen <= set(oc.REQUIRED_OPENROUTTER), (
        "bu modeller harcama sayacında fiyatlı ama canlı kontrolden çıkarılmış"
    )
    for model_id in beklenen:
        assert model_id in LLMGateway.MODEL_PRICING, model_id


def test_catalog_openrouter_pricing_is_fully_pinned():
    """Katalogun `openrouter` bölümündeki HER fiyatlı kayıt pinli olmalı.

    Katalog "bu modeli OR bize şu fiyattan verir" diye İDDİA eder; iddia ya
    doğrulanır ya kaldırılır. Ara durum (beyan var, kontrol yok) yasak —
    2026-10-14'te kapsam dışı kalan dört kayıt tam bu ara durumdaydı.
    """
    catalog = json.loads(oc.CATALOG_PATH.read_text(encoding="utf-8"))
    for provider in catalog["providers"]:
        if provider["id"] != "openrouter":
            continue
        for model in provider.get("models", []):
            pricing = model.get("pricing") or {}
            if not pricing:
                continue  # fiyat beyanı yoksa doğrulanacak iddia da yok
            assert model["id"] in oc.REQUIRED_OPENROUTTER, (
                f"katalogda fiyatlı ama canlı kontrolde yok: {model['id']}"
            )


def test_uncovered_priced_models_are_named_not_silent():
    """Ücretlendirilen ama doğrulanamayan modeller ADIYLA kayıtlı olmalı.

    Bunlar harcama sayacında fiyatlı (`MODEL_PRICING`) ama katalogda beyan
    edilmedikleri için canlı kontrole alınamıyorlar. Sessiz kalmak yerine
    isimleri sabitlenir: yeni bir "fiyatlı ama doğrulanamaz" model eklenirse
    bu test kırmızı olur ve karar (katalogda yetkilendir → pinle, ya da kaydı
    düşür) zorunlu hâle gelir.
    """
    from agent_core.services.llm_gateway import LLMGateway

    catalog = json.loads(oc.CATALOG_PATH.read_text(encoding="utf-8"))
    katalogdaki_or = set()
    for provider in catalog["providers"]:
        if provider["id"] == "openrouter":
            katalogdaki_or |= {m["id"] for m in provider.get("models", [])}

    ucretli = {
        model_id
        for model_id, rates in LLMGateway.MODEL_PRICING.items()
        if (rates["in"] or rates["out"])  # $0 hatları (pineal-*, :free) kapsam dışı
    }
    pinli = set(oc.REQUIRED_OPENROUTTER)
    kapsam_disi = ucretli - pinli
    assert kapsam_disi == set(oc.UNCOVERED_PRICED_MODELS), (
        f"kapsam dışı ücretli model kümesi değişti: {sorted(kapsam_disi)} — "
        "her yeni üye ya katalogda yetkilendirilip pinlenmeli ya da buradaki "
        "adlandırılmış boşluk listesine gerekçesiyle eklenmeli"
    )
    for model_id in oc.UNCOVERED_PRICED_MODELS:
        assert model_id not in katalogdaki_or, (
            f"{model_id} artık katalogda — pini eklenip kapsam genişletilmeli"
        )


# ─────────────────────────────────────────────────────────────────────────────
# 4) CI ADIMI SEBEBİ YAYINLIYOR MU (bir daha kör kalmayalım)
# ─────────────────────────────────────────────────────────────────────────────
def test_ci_step_captures_stderr_and_publishes_the_reason():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    step = workflow.split("Verify provider catalog contract", 1)[1].split("- name:", 1)[0]
    assert "verify_openrouter_catalog.py 2>&1" in step, (
        "stderr yakalanmazsa düşüşün sebebi yine görünmez"
    )
    assert "::error title=catalog-contract" in step, (
        "kırılma sebebi annotation olarak yayınlanmalı (api.github.com'dan okunur)"
    )
    assert "::warning title=catalog-unverified" in step, (
        "doğrulanamayan koşu yüksek sesle işaretlenmeli"
    )


def test_live_price_failure_uses_the_same_unit_on_both_sides(monkeypatch):
    """API token başına döner; hata mesajındaki iki taraf da /1M olmalı."""
    monkeypatch.setattr(
        oc.urllib.request, "urlopen",
        lambda *a, **k: _Response(_payload({"google/gemini-3.7-flash": (0.99, 4.4)})),
    )
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert failures == [
        "google/gemini-3.7-flash: live input price $0.99/1M != $0.75/1M",
        "google/gemini-3.7-flash: live output price $4.4/1M != $3.75/1M",
    ]


@pytest.mark.parametrize("output, probe_rc, expected_rc, annotation", [
    ("PASS: local catalog contract verified + live OpenRouter models verified", 0, 0, None),
    ("SKIP: live OpenRouter check (OPENROUTER_API_KEY not configured)", 0, 1,
     "::error title=catalog-drift-no-key::"),
    ("UNVERIFIED: live OpenRouter unreachable", 0, 1,
     "::error title=catalog-drift-unverified::"),
    ("FAIL: model: live output price $4.4/1M != $7/1M", 1, 1,
     "::error title=catalog-drift::"),
    ("Traceback: unexpected failure", 1, 1, "::error title=catalog-drift::"),
])
def test_nightly_workflow_shell_requires_live_verification(
    tmp_path, output, probe_rc, expected_rc, annotation,
):
    """Gerçek workflow shell'i yürütülür; yalnız ağ betiği sahteleştirilir.

    Anahtar eksikliği/kesinti yeşil olamaz. Bu test canlı fiyat kanıtı değildir.
    """
    import os
    import subprocess
    import sys

    import yaml

    if sys.platform == "win32":
        try:
            check_bash = subprocess.run(
                ["bash", "-c", "echo ok"], capture_output=True, text=True, timeout=2
            )
            if check_bash.returncode != 0 or "ok" not in check_bash.stdout:
                pytest.skip("Functional bash not available on Windows (e.g. WSL distro missing)")
        except Exception:
            pytest.skip("Functional bash not available on Windows")

    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/catalog-drift.yml").read_text(encoding="utf-8")
    )
    shell = workflow["jobs"]["drift"]["steps"][-1]["run"]
    fake_python = tmp_path / "python"
    fake_python.write_text('#!/bin/sh\nprintf "%s\\n" "$PROBE_OUTPUT"\nexit "$PROBE_RC"\n')
    fake_python.chmod(0o755)
    result = subprocess.run(
        ["bash", "-e", "-o", "pipefail", "-c", shell],
        cwd=tmp_path,
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}",
             "PROBE_OUTPUT": output, "PROBE_RC": str(probe_rc)},
        capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == expected_rc, result.stdout + result.stderr
    assert output in result.stdout
    if annotation:
        assert annotation in result.stdout
    else:
        assert "::error" not in result.stdout


# ─────────────────────────────────────────────────────────────────────────────
# SALINAN MODELLER: "ölçülmüş durum kümesi" sözleşmesi (2026-10-16)
#
# Neden: `z-ai/glm-5.2` ve `deepseek/deepseek-v4-pro` canlı katalogda iki
# günde DÖRT ayrı fiyat okundu (CI 38833598719/38840573018/38843226709/
# 38851706200 → 38866434547/38867016705 → 38870244950). Tek pinde çalışan
# bekçi bu modelde art arda yanlış alarm üretti. Bekçi artık "canlı fiyat
# BİLİNEN bir ÖLÇÜLMÜŞ durum mu?" diye sorar; YENİ bir fiyat yine FAIL eder.
# ─────────────────────────────────────────────────────────────────────────────


def test_observed_states_contain_the_primary_pin():
    """Her salınan modelin durum kümesi, sayacın pinini İÇERMELİ.

    Aksi hâlde "ölçülmüş durum" listesi tutarsız olur ve bekçi, kendi
    pinimize ölçülmüş değer diye itiraz ederdi.
    """
    for model_id, states in oc.OBSERVED_OPENROUTER_STATES.items():
        pin = oc.REQUIRED_OPENROUTTER.get(model_id)
        assert pin is not None, f"{model_id}: durum kümesi var ama pin yok"
        assert tuple(pin) in states, f"{model_id}: pin {pin} durum kümesinde yok"


def test_observed_states_are_positive_pairs():
    """Durum kümesi boş/negatif olamaz (fiyat $0 veya eksi olamaz)."""
    for model_id, states in oc.OBSERVED_OPENROUTER_STATES.items():
        assert states, f"{model_id}: boş durum kümesi"
        for state_in, state_out in states:
            assert state_in > 0 and state_out > 0, f"{model_id}: {state_in}/{state_out}"


def test_known_measured_state_passes_even_when_it_is_not_the_pin(monkeypatch):
    """BİLİNEN ölçülmüş durum → kapı KIRMIZI değil (yalnız uyarı yazılır)."""
    # [2026-11-24] Pin artık $0.62/$2.42'ye hizalandığı için uyarıyı hâlâ
    # tetikleyen BAŞKA bir bilinen durum kullanılıyor ($0.037/$7.00, CI 38821301808).
    monkeypatch.setattr(
        oc.urllib.request, "urlopen",
        lambda *a, **k: _Response(_payload({"z-ai/glm-5.2": (0.037, 7.0)})),
    )
    failures, warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert failures == [], failures
    assert any("z-ai/glm-5.2" in w for w in warnings), warnings


def test_jitter_within_tolerance_of_a_measured_state_passes(monkeypatch):
    """Kotasyon salınımı: bilinen durumun ±%2 bandındaki fiyat → KIRMIZI değil.

    Ölçüm (2026-10-23): iki ardışık CI koşusu aynı model için $0.894012 ve
    $0.892272 okudu (%0.19 fark). Tam eşitlik listesi yakınsamadığı için bant
    eklendi; bu test bandın ÇALIŞTIĞINI kanıtlar.
    """
    jittered_in = 0.894012 * 1.0019
    jittered_out = 1.78802 * 1.0019
    monkeypatch.setattr(
        oc.urllib.request, "urlopen",
        lambda *a, **k: _Response(
            _payload({"deepseek/deepseek-v4-pro": (jittered_in, jittered_out)})
        ),
    )
    failures, warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert failures == [], failures
    assert any("jitter" in w for w in warnings), warnings


def test_drift_beyond_tolerance_still_fails(monkeypatch):
    """Bandın dışındaki gerçek fiyat değişimi → kapı KIRMIZI kalır."""
    monkeypatch.setattr(
        oc.urllib.request, "urlopen",
        lambda *a, **k: _Response(
            _payload({"deepseek/deepseek-v4-pro": (0.894012 * 1.2, 1.78802 * 1.2)})
        ),
    )
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert any("NOT a measured state" in f for f in failures), failures


def test_jitter_tolerance_is_small():
    """Bant küçük kalmalı: %5'i aşarsa kapı fiilen kapanmış olur."""
    assert 0 < oc.STATE_JITTER_TOLERANCE <= 0.05, oc.STATE_JITTER_TOLERANCE


def test_jitter_band_does_not_apply_to_non_oscillating_models(monkeypatch):
    """Bant YALNIZ salınan modellere uygulanır; diğerleri tam fiyat ister."""
    # x-ai/grok-4.6 pinli ($2.00/$6.00) ve OBSERVED listesinde DEĞİL.
    monkeypatch.setattr(
        oc.urllib.request, "urlopen",
        lambda *a, **k: _Response(
            _payload({"x-ai/grok-4.6": (2.0 * 1.001, 6.0 * 1.001)})
        ),
    )
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert failures, "pinli modelde %0.1 sapma kabul edilmemeli"


def test_unknown_price_state_still_fails(monkeypatch):
    """YENİ (hiç ölçülmemiş) bir fiyat → kapı yine KIRMIZI (güçlendirme yok)."""
    monkeypatch.setattr(
        oc.urllib.request, "urlopen",
        lambda *a, **k: _Response(_payload({"z-ai/glm-5.2": (0.05, 8.0)})),
    )
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert any("NOT a measured state" in f for f in failures), failures


def test_measured_state_must_match_input_and_output_together(monkeypatch):
    """Girdi ve çıktı AYRI ayrı ölçülmüş durumlardan geliyorsa GEÇERMEZ.

    Karışık eşleşme kabul edilirse bekçi, hiç ölçülmemiş bir fiyat
    çiftini "ölçülmüş" diye kabul ederdi.
    """
    monkeypatch.setattr(
        oc.urllib.request, "urlopen",
        lambda *a, **k: _Response(_payload({"z-ai/glm-5.2": (0.62, 9.0)})),
    )
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert any("NOT a measured state" in f for f in failures), failures


# ─────────────────────────────────────────────────────────────────────────────
# GÖZLENEN FİYAT REJİMİ (2026-10-24)
#
# Neden: `deepseek/deepseek-v4-pro` iki günde $0.2088..$0.95526 aralığında on
# bir ayrı değer verdi (her okumada çıktı = girdi × 2). İki ardışık ölçüm
# arasındaki %22'lik atlama ±%2 bandının dışında kaldı ve kapı yine kırmızı
# oldu. "Her yeni değeri listeye ekle" yaklaşımı yakınsamıyor; kural artık
# REJİM + ORAN kontrolü. Aşağıdaki testler rejimin hem kabul hem ret
# tarafını donduruyor: kural gevşetilirse (her şeyi kabul) veya sıkılaşırsa
# (rejim içi kotasyonu reddet) test kırmızı olur.
# ─────────────────────────────────────────────────────────────────────────────


def test_price_inside_the_observed_regime_passes_with_a_warning(monkeypatch):
    """Rejim içi, ölçülmüş bir duruma eşit OLMAYAN fiyat → geçer + uyarı.

    $0.50/$1.00 deepseek'in gözlenen aralığında (0.2088..0.95526) ve oranı
    (0.5) gözlenmiş oranlarla (hepsi 0.5) uyumlu → kotasyon sayılır.
    """
    monkeypatch.setattr(
        oc.urllib.request, "urlopen",
        lambda *a, **k: _Response(
            _payload({"deepseek/deepseek-v4-pro": (0.5, 1.0)})
        ),
    )
    failures, warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert failures == [], failures
    assert any("observed price regime" in w for w in warnings), warnings


def test_price_outside_the_observed_regime_still_fails(monkeypatch):
    """Rejim DIŞI fiyat → kırmızı (gerçek rejim değişimi).

    $1.50/$3.00 ölçülen en yüksek girdinin ($0.95526) çok üstünde.
    """
    monkeypatch.setattr(
        oc.urllib.request, "urlopen",
        lambda *a, **k: _Response(
            _payload({"deepseek/deepseek-v4-pro": (1.50, 3.00)})
        ),
    )
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert any("NOT a measured state" in f for f in failures), failures
    assert any("outside the observed price regime" in f for f in failures), failures


def test_broken_price_structure_fails_even_inside_the_regime(monkeypatch):
    """Rejim içinde ama GİRDİ/ÇIKTI ORANI hiç gözlenmemiş → kırmızı.

    $0.50/$0.55 rejim aralığında; ama oran 0.909 — deepseek'te her okuma
    girdi:çıktı = 1:2 verdi. Oran bozulduysa sağlayıcı BAŞKA bir şey
    fiyatlıyordur; bu bir kotasyon değil yapı değişikliğidir.
    """
    monkeypatch.setattr(
        oc.urllib.request, "urlopen",
        lambda *a, **k: _Response(
            _payload({"deepseek/deepseek-v4-pro": (0.5, 0.55)})
        ),
    )
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert any("STRUCTURE changed" in f for f in failures), failures


def test_zero_output_price_fails_instead_of_dividing_by_zero(monkeypatch):
    """Çıktı fiyatı 0 gelirse oran hesaplanamaz — sessizce geçmemeli."""
    monkeypatch.setattr(
        oc.urllib.request, "urlopen",
        lambda *a, **k: _Response(
            _payload({"deepseek/deepseek-v4-pro": (0.5, 0.0)})
        ),
    )
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert failures, "sıfır çıktı fiyatı kabul edildi"


def test_observed_price_regime_covers_every_recorded_state():
    """Rejim hesabı kayıtlı durumların tamamını kapsar (uçlar dâhil)."""
    for model_id, states in oc.OBSERVED_OPENROUTER_STATES.items():
        lo_in, hi_in, lo_out, hi_out = oc.observed_price_regime(states)
        for state_in, state_out in states:
            assert lo_in <= state_in <= hi_in, f"{model_id}: {state_in} rejim dışı"
            assert lo_out <= state_out <= hi_out, f"{model_id}: {state_out} rejim dışı"


def test_current_ci_observed_prices_are_consistent_across_catalog_and_accounting():
    """Two CI runs measured these OpenRouter prices; the spend table must agree."""
    from agent_core.services.llm_gateway import LLMGateway

    expected = {
        # [2026-11-11] CI 43841655576 canlı katalogda v4-pro için $0.9/$1.5
        # (girdi/çıktı oranı 1:2 DEĞİL, 0.6) ve v4-flash için $0.09/$0.18
        # okudu; üç yer (pin · katalog · harcama tablosu) birlikte güncellendi.
        "deepseek/deepseek-v4-pro": (1.28, 2.56),
        "z-ai/glm-5.2": (0.62, 2.42),
    }
    catalog = oc._catalog_models(oc._load_catalog())
    for model, price in expected.items():
        assert oc.REQUIRED_OPENROUTTER[model] == price
        assert oc._pricing(catalog[f"openrouter/{model}"]) == price
        assert (LLMGateway.MODEL_PRICING[model]["in"], LLMGateway.MODEL_PRICING[model]["out"]) == price


def test_current_pin_is_accepted_without_widening_historical_regime(monkeypatch):
    """A new measured pin passes exactly; intervening unseen prices still fail."""
    pins = dict(oc.REQUIRED_OPENROUTTER)
    pins.update({"deepseek/deepseek-v4-pro": (1.6, 3.2), "z-ai/glm-5.2": (0.006, 6.8)})
    monkeypatch.setattr(oc, "REQUIRED_OPENROUTTER", pins)
    monkeypatch.setattr(oc.urllib.request, "urlopen", lambda *a, **k: _Response(_payload()))
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert failures == []
    monkeypatch.setattr(oc.urllib.request, "urlopen", lambda *a, **k: _Response(
        _payload({"deepseek/deepseek-v4-pro": (1.5, 3.0)})
    ))
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert any("NOT a measured state" in failure for failure in failures)
    monkeypatch.setattr(oc.urllib.request, "urlopen", lambda *a, **k: _Response(
        _payload({"deepseek/deepseek-v4-pro": (1.6016, 3.2032)})
    ))
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert any("NOT a measured state" in failure for failure in failures)


@pytest.mark.parametrize(
    "pair",
    [
        (0.888188, 1.5887),  # CI 45921582992 (2026-11-26 main push)
        (0.888188, 1.5082),  # CI 45998438252 (2026-11-27 catalog-drift)
        (0.89, 1.5069),      # CI 46141632578 & 46190631154 (2026-11-28)
        (0.89 * 0.998, 1.5069 * 1.002),  # ±%2 kotasyon titremesi
    ],
)
def test_nov_26_28_ci_measured_deepseek_states_pass_with_warning(monkeypatch, pair):
    """2026-11-26..28 canlı CI koşularında ölçülen ~$0.89/$1.50..$1.59 durumları geçmeli."""
    monkeypatch.setattr(
        oc.urllib.request,
        "urlopen",
        lambda *a, **k: _Response(
            _payload({"deepseek/deepseek-v4-pro": pair, "z-ai/glm-5.2": (0.007, 6.8)})
        ),
    )
    failures, warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert failures == [], failures
    assert any("deepseek/deepseek-v4-pro" in w for w in warnings), warnings
    assert any("z-ai/glm-5.2" in w for w in warnings), warnings


def test_historical_regime_bounds_do_not_widen_and_unseen_ratios_still_fail(monkeypatch):
    """EXACT_ONLY uçlar hariç tarihsel aralık genişlemez ve yabancı oran yine reddedilir."""
    exact_only = oc.EXACT_ONLY_OBSERVED_OPENROUTER_STATES["deepseek/deepseek-v4-pro"]
    historical = tuple(
        s for s in oc.OBSERVED_OPENROUTER_STATES["deepseek/deepseek-v4-pro"]
        if s not in exact_only
    )
    assert oc.observed_price_regime(historical) == (0.2088, 0.95526, 0.4176, 1.91052)

    # Aralık içinde ama hiç gözlenmemiş girdi/çıktı oranı (2:3 = 0.6667) yine FAIL etmeli.
    monkeypatch.setattr(
        oc.urllib.request,
        "urlopen",
        lambda *a, **k: _Response(_payload({"deepseek/deepseek-v4-pro": (0.50, 0.75)})),
    )
    failures, _warnings, unverified = oc.verify_live_openrouter("key")
    assert unverified is None
    assert any("STRUCTURE changed" in f for f in failures), failures



def test_pr205_ci_measured_glm_state_passes_exact_only(monkeypatch):
    """CI 46653935822 (PR #205): glm-5.2 $0.007/$5.8 ölçüldü — tam eşleşme geçer, ±%2 genişlemez."""
    def run(glm_pair):
        monkeypatch.setattr(
            oc.urllib.request,
            "urlopen",
            lambda *a, **k: _Response(
                _payload({"deepseek/deepseek-v4-pro": (0.86711, 1.5228), "z-ai/glm-5.2": glm_pair})
            ),
        )
        return oc.verify_live_openrouter("key")

    failures, _warnings, unverified = run((0.007, 5.8))
    assert unverified is None
    assert failures == [], failures
    assert (0.007, 5.8) in oc.EXACT_ONLY_OBSERVED_OPENROUTER_STATES["z-ai/glm-5.2"]

    failures, _warnings, _ = run((0.007, 5.8 * 0.985))
    assert any("z-ai/glm-5.2" in f for f in failures), "EXACT_ONLY durum ±%2 bandı kazanmamalı"


def test_pr206_deepseek_v4_flash_flips_between_two_exact_states(monkeypatch):
    """CI 47017501022 (PR #206): v4-flash $0.09/$0.18'e geri döndü (PR #205'te $0.12/$0.17).

    İki durum da tam eşleşmeyle geçer; ±%2 bandı ya da rejim enterpolasyonu YOK —
    üçüncü bir fiyat (aradaki bir değer dahil) çökmeden `FAIL:` üretir.
    """
    def run(flash_pair):
        monkeypatch.setattr(
            oc.urllib.request,
            "urlopen",
            lambda *a, **k: _Response(
                _payload({
                    "deepseek/deepseek-v4-pro": (0.86711, 1.5228),
                    "z-ai/glm-5.2": (0.007, 5.8),
                    "deepseek/deepseek-v4-flash": flash_pair,
                })
            ),
        )
        return oc.verify_live_openrouter("key")

    for pair in ((0.09, 0.18), (0.12, 0.17)):
        failures, _warnings, unverified = run(pair)
        assert unverified is None
        assert not any("deepseek-v4-flash" in f for f in failures), failures

    for pair in ((0.105, 0.175), (0.09 * 1.01, 0.18)):
        failures, _warnings, unverified = run(pair)
        assert unverified is None
        assert any("deepseek/deepseek-v4-flash" in f and "NOT a measured state" in f for f in failures), failures


def test_pr208_new_deepseek_pro_quote_family_is_recorded_without_widening_regime(monkeypatch):
    """PR #208: v4-pro iki koşuda $0.63389/$1.5792 ve $0.62375/$1.5086 okundu.

    İkisi de tam eşleşmeyle geçer; aile içindeki yeni bir kotasyon (ör.
    $0.628/$1.54, oran 0.4078) uyarıyla kabul edilir; rejim tavan/tabanı
    değişmez ve aile dışı bir oran (0.30) yine `STRUCTURE changed` ile düşer.
    """
    def run(pro_pair):
        monkeypatch.setattr(
            oc.urllib.request,
            "urlopen",
            lambda *a, **k: _Response(
                _payload({"deepseek/deepseek-v4-pro": pro_pair, "z-ai/glm-5.2": (0.007, 5.8)})
            ),
        )
        return oc.verify_live_openrouter("key")

    for measured in ((0.63389, 1.5792), (0.62375, 1.5086)):
        failures, _warnings, unverified = run(measured)
        assert unverified is None
        assert failures == [], (measured, failures)

    failures, warnings, _ = run((0.628, 1.54))
    assert failures == [], failures
    assert any("deepseek/deepseek-v4-pro" in w for w in warnings), warnings

    failures, _warnings, _ = run((0.45, 1.5))
    assert any("STRUCTURE changed" in f for f in failures), failures

    exact_only = oc.EXACT_ONLY_OBSERVED_OPENROUTER_STATES["deepseek/deepseek-v4-pro"]
    historical = tuple(
        s for s in oc.OBSERVED_OPENROUTER_STATES["deepseek/deepseek-v4-pro"] if s not in exact_only
    )
    assert oc.observed_price_regime(historical) == (0.2088, 0.95526, 0.4176, 1.91052)
