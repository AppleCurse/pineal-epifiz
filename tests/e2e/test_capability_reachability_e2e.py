"""YETENEK ERİŞİLEBİLİRLİĞİ — her yetenek GERÇEK bir kullanıcı girişinden koşar mı?

Mimari haritada yetenekler için S3 (uçtan uca) sütunu uzun süre ``0/28`` idi:
her yeteneğin ``run()`` gövdesi bir testte çalışıyordu (S2) ama hiçbiri
gerçek bir kullanıcı akışının içinden geçmiyordu. Yani "bu yetenek ürünün
içinden gerçekten tetikleniyor mu?" sorusunun cevabı yoktu.

Bu dosya cevabı ölçer. Her test, kullanıcının bastığı GERÇEK girişten başlar:

  * ``POST /api/initiate`` → ``run_mission`` → X sensörü → görev yürütücüsü →
    OSINT ajanı → derin profil çözümleyici → kimlik bağlamı araması,
  * operatör onayı: ``/api/initiate`` (çapraz arama kapalı) → onay teklifi →
    ``/api/scraper/authorize-alternative`` → açık web araştırması,
  * araç uçları (``/api/media/analyze``, ``/api/company/scan`` …).

Kasa, gerçek ``/api/vault`` + ``/api/vault/unlock`` HTTP akışıyla açılır;
hiçbir kapı (kasa, çocuk kilidi, rıza, ``ENABLE_*``) atlanmaz. Taklit edilen
TEK şey dış dünyadır, ve yalnız en alt katmanda:

  * HTTP: ``httpx.AsyncClient`` → ``MockTransport`` (SearXNG JSON'u, profil
    sayfaları); başka her adres 404.
  * Ham soket: gerçek ağa bağlanma girişimi ``ConnectionRefusedError`` olur
    (bu test internete ÇIKAMAZ — ölçülür, varsayılmaz).
  * DNS: sabit bir public adres (SSRF kontrolleri gerçek kodla koşar).
  * Üçüncü taraf kütüphane/CLI: ``twscrape`` / ``instagrapi`` sahte modül,
    ``agent-reach`` sahte CLI betiği (gerçek alt süreç), maigret/holehe'nin
    3000+ siteyi tarayan servis fonksiyonu.

Her yeteneğin ``run()`` gövdesine girildiği bir casusla kaydedilir. Sonuç
haritanın S3 sütununa yansır. Dört giriş akışı (ana analiz · operatör onayı ·
X ikinci okuma yolu · araç uçları) defterdeki 28 yeteneğin TAMAMINI kapsar;
kapsanmayan yetenek ``ORPHANS`` içinde sebebiyle yazılmak ZORUNDADIR.

Bu ölçüm iki gerçek kusur buldu (ikisi de bu değişiklikte düzeltildi):

  1. Anahtarsız kurulumda (yalnız SearXNG) biyografideki meslek beyanı HİÇ
     dış aramaya gitmiyordu (``identity_context``).
  2. ``/api/scraper/authorize-alternative`` ucunun beklediği onay teklifini
     yazan kod FAZ A'da silinmişti: uç ölüydü, temiz metin omurgası
     (trafilatura → crawl4ai → scrapling) hiçbir akıştan tetiklenmiyordu.
"""

from __future__ import annotations

import asyncio
import importlib.machinery
import socket
import sqlite3
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from agent_core.capabilities import bootstrap
from agent_core.capabilities.registry import default_registry

ROOM = "e2e_yetenek"
LOCKED_ROOM = "e2e_kilitli_oda"
VAULT_KEY = "sk-or-v1-9f8e7d6c5b4a3210fedcba9876543210"
HANDLE = "ayse_oyuncu"
EMAIL = "ayse.iletisim@ornek.com"
BIO = (
    f"Oyuncu · tiyatro ve dizi. İletişim: {EMAIL} "
    f"https://www.instagram.com/{HANDLE}/ https://www.linkedin.com/in/{HANDLE}"
)

#: Ana analiz akışının (``/api/initiate``) uçtan uca ulaştığı yetenekler.
MISSION_CAPABILITIES = frozenset({
    "sensor.x.twscrape",            # X sensörü (run_x_dispatch)
    "sensor.identity.maigret",      # OSINT ajanı · kullanıcı adı taraması
    "sensor.identity.handle_probe",  # OSINT ajanı · platform yoklaması
    "sensor.identity.holehe",       # OSINT ajanı · biyografideki e-posta
    "sensor.ig.instagrapi",         # derin profil · biyografideki IG adresi
    "extractor.identity.socid",     # derin profil · biyografideki LinkedIn adresi
    "sensor.search.searxng",        # kimlik bağlamı / meslek doğrulama araması
})

#: Operatör onayıyla açılan açık web araştırmasının ulaştığı yetenekler
#: (temiz metin omurgası: trafilatura → crawl4ai → scrapling).
CONSENT_CAPABILITIES = frozenset({
    "extractor.web.trafilatura",
    "extractor.web.crawl4ai",
    "extractor.web.scrapling",
})

#: Haber sayfaları: her biri omurganın FARKLI bir kademesinde kanıt üretir.
NEWS_HOST = "haber.ornek.org"
NEWS_PAGES = {
    f"/{HANDLE}-roportaj": "trafilatura",   # birinci kademe metni üretir
    f"/{HANDLE}-elestiri": "crawl4ai",      # trafilatura boş → ikinci kademe
    f"/{HANDLE}-arsiv": "scrapling",        # ilk ikisi düşer → üçüncü kademe
}
TRAFILATURA_EMPTY = "<!-- trafilatura-bos -->"

_REAL_ASYNC_CLIENT = httpx.AsyncClient
_REAL_CONNECT = socket.socket.connect


# ----------------------------------------------------------------- casus
@pytest.fixture()
def reached(monkeypatch):
    """Her yeteneğin ``run()`` gövdesine girişi kaydeder (gerçek gövde koşar)."""
    bootstrap()
    log: dict[str, list] = {}
    for cap_id in default_registry.ids():
        cls = type(default_registry.get(cap_id))
        original = cls.run

        async def spy(self, ctx, _original=original):
            result = await _original(self, ctx)
            log.setdefault(self.id, []).append(result)
            return result

        monkeypatch.setattr(cls, "run", spy)
    return log


# ------------------------------------------------------------- dış dünya
def _guard_connect(self, address):
    host = address[0] if isinstance(address, tuple) else address
    if isinstance(host, str) and (
        host.startswith("127.") or host in {"::1", "localhost"} or host.startswith("/")
    ):
        return _REAL_CONNECT(self, address)
    raise ConnectionRefusedError(f"e2e: gerçek ağ yasak ({host})")


def _searx_results(query: str) -> dict:
    return {
        "query": query,
        "results": [
            {
                "url": f"https://www.imdb.com/name/{HANDLE}/",
                "title": "Ayşe Yılmaz — Oyuncu",
                "content": f"@{HANDLE} Ayşe Yılmaz oyuncu; tiyatro ve dizi rolleri.",
                "engine": "duckduckgo",
            },
            {
                "url": f"https://www.instagram.com/{HANDLE}/",
                "title": f"Ayşe Yılmaz (@{HANDLE})",
                "content": "Oyuncu · tiyatro ve dizi.",
                "engine": "bing",
            },
        ],
    }


_PUBLIC_IP = "93.184.216.34"
_HITS: dict[str, int] = {}
_SEARX_OVERRIDE: dict[str, list] = {}


def _news_page(request: httpx.Request) -> httpx.Response:
    """Haber sayfası; ``scrapling`` sayfası omurganın 2. indirmesinde
    (crawl4ai kademesi) 503 döner. Sayılan yalnız temiz metin omurgasının
    güvenli indiricisidir (socid zenginleştirmesinin isteği sayılmaz)."""
    path = request.url.path
    tier = NEWS_PAGES[path]
    if request.headers.get("user-agent") == "PinealResearchBot/1.0":
        _HITS[path] = _HITS.get(path, 0) + 1
    if tier == "scrapling" and _HITS.get(path) == 2:
        return httpx.Response(503, text="geçici hata")
    marker = "" if tier == "trafilatura" else TRAFILATURA_EMPTY
    body = (
        f"<html><head><title>Ayşe Yılmaz söyleşisi ({tier})</title></head><body>{marker}"
        f"<article><h1>Ayşe Yılmaz</h1><p>@{HANDLE} oyuncu Ayşe Yılmaz yeni oyununu "
        "anlattı: tiyatro sahnesinde üç perdelik bir dram.</p></article></body></html>"
    )
    return httpx.Response(200, text=body, headers={"content-type": "text/html; charset=utf-8"})


def _wav(seconds: float = 1.0) -> bytes:
    import io
    import wave

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"\x00\x00" * int(8000 * seconds))
    return buffer.getvalue()


def _local_engine(request: httpx.Request) -> httpx.Response:
    """Makinedeki yerel motorlar (TTS/STT/çeviri/jüri/yazıya döküm) taklidi.

    Bunlar ``127.0.0.1`` adresli YEREL uçlardır; ürün uzak adresi zaten reddeder.
    """
    import json

    path = request.url.path
    if path == "/tts":
        return httpx.Response(200, content=_wav(1.2), headers={"content-type": "audio/wav"})
    if path in {"/stt", "/transcribe"}:
        return httpx.Response(200, json={"text": "Mösyö, bu hedefin son iki haftasını göster."})
    if path == "/translate":
        return httpx.Response(200, json={"text": "Hello, the weather is very nice today."})
    if path.endswith("/chat/completions"):
        content = json.dumps({"vote": "DOĞRULANDI", "confidence": 0.6, "reason": "arşiv kaydı"})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})
    return httpx.Response(404, text="yok")


def _company_site(request: httpx.Request) -> httpx.Response:
    person = (
        '<script type="application/ld+json">{"@type": "Person", "name": "Deniz Kaya", '
        '"jobTitle": "Genel Müdür"}</script>'
    )
    if request.url.path in {"/", ""}:
        body = (
            "<html lang='tr'><head><title>Örnek Kurum AŞ</title>"
            "<meta name='description' content='Kurumsal'></head>"
            f"<body>{person}<a href='/ekibimiz'>Ekibimiz</a></body></html>"
        )
        return httpx.Response(200, text=body, headers={"content-type": "text/html"})
    if request.url.path in {"/ekibimiz", "/hakkimizda", "/about", "/team"}:
        body = f"<html><head><title>Ekibimiz</title></head><body>{person}</body></html>"
        return httpx.Response(200, text=body, headers={"content-type": "text/html"})
    return httpx.Response(404, text="yok")


def _router(request: httpx.Request) -> httpx.Response:
    host = request.url.host
    if host == _PUBLIC_IP:
        # DNS-sabitlenmiş istek (safe_get): adres IP'dir, asıl ad Host başlığında.
        host = request.headers.get("host", host).split(":", 1)[0]
    if host == "searx.ornek.org":
        query = request.url.params.get("q", "")
        if "results" in _SEARX_OVERRIDE:
            return httpx.Response(200, json={"query": query, "results": _SEARX_OVERRIDE["results"]})
        return httpx.Response(200, json=_searx_results(query))
    if host == NEWS_HOST and request.url.path in NEWS_PAGES:
        return _news_page(request)
    if host == "127.0.0.1":
        return _local_engine(request)
    if host in {"ornek-kurum.com", "www.ornek-kurum.com"}:
        return _company_site(request)
    if host in {"github.com", "www.instagram.com"} and HANDLE in request.url.path:
        return httpx.Response(
            200,
            text=f"<html><head><title>{HANDLE}</title></head><body>@{HANDLE}</body></html>",
            headers={"content-type": "text/html"},
        )
    if host == "www.linkedin.com":
        return httpx.Response(
            200,
            text=(
                "<html><head><title>Ayşe Yılmaz - Oyuncu | LinkedIn</title>"
                '<meta property="og:title" content="Ayşe Yılmaz - Oyuncu"></head>'
                "<body></body></html>"
            ),
            headers={"content-type": "text/html"},
        )
    return httpx.Response(404, text="yok")


@pytest.fixture()
def offline(monkeypatch):
    _HITS.clear()
    _SEARX_OVERRIDE.clear()
    monkeypatch.setattr(socket.socket, "connect", _guard_connect)
    def fake_dns(host, port, *a, **k):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (_PUBLIC_IP, port or 443))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_dns)
    # SSRF denetleyicisi çözücüyü varsayılan argüman olarak import anında
    # bağlar; sahte DNS'i oraya da veririz (denetim kodu GERÇEK koşar).
    from agent_core.utils import security

    monkeypatch.setattr(
        security.resolve_public_url, "__kwdefaults__", {"resolver": fake_dns}
    )
    monkeypatch.setattr(security._resolved_addresses, "__defaults__", (fake_dns,))

    class _OfflineClient(_REAL_ASYNC_CLIENT):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(_router)
            kwargs.pop("proxy", None)
            kwargs.pop("proxies", None)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", _OfflineClient)


# ------------------------------------------------- sahte üçüncü taraf araçlar
def _fake_twscrape(db_path: str) -> types.ModuleType:
    module = types.ModuleType("twscrape")
    module.__spec__ = importlib.machinery.ModuleSpec("twscrape", None)

    class _Pool:
        async def get_all(self):
            return [types.SimpleNamespace(active=True, username="operator")]

    class API:
        def __init__(self, pool=None):
            self.pool = _Pool()

        async def user_by_login(self, login):
            return types.SimpleNamespace(id=42, username=login, description=BIO)

        async def user_tweets(self, user_id, limit=50):
            for i in range(3):
                yield types.SimpleNamespace(
                    id=1000 + i,
                    date=datetime(2026, 11, 20 + i, 21, 0, tzinfo=timezone.utc),
                    rawContent=f"Bu akşam sahnedeyiz, oyun #{i + 1} — gelin!",
                    likeCount=10 + i,
                    retweetCount=1,
                    replyCount=2,
                    quoteCount=0,
                )

    async def gather(agen):
        return [item async for item in agen]

    module.API = API
    module.gather = gather
    return module


def _fake_instagrapi() -> types.ModuleType:
    module = types.ModuleType("instagrapi")
    module.__spec__ = importlib.machinery.ModuleSpec("instagrapi", None)

    class Client:
        def login(self, username, password):
            return True

        def login_by_sessionid(self, session_id):
            return True

        def user_id_from_username(self, username):
            return "777"

        def user_info(self, user_id):
            return types.SimpleNamespace(
                biography="Oyuncu · tiyatro", full_name="Ayşe Yılmaz", external_url=None,
                follower_count=5300, following_count=410, is_private=False, media_count=2,
            )

        def user_medias(self, user_id, limit):
            return [
                types.SimpleNamespace(
                    id="m1", code="C1", caption_text="Prova günü.",
                    taken_at=datetime(2026, 11, 18, 19, 0, tzinfo=timezone.utc),
                    like_count=120, comment_count=8, media_type=1,
                )
            ]

    module.Client = Client
    return module


def _fake_trafilatura() -> types.ModuleType:
    """Ayrıştırıcı kütüphane taklidi (ağa ÇIKMAZ; HTML'i gerçek kod indirir)."""
    import re

    module = types.ModuleType("trafilatura")
    module.__spec__ = importlib.machinery.ModuleSpec("trafilatura", None)

    def extract(html, **_kwargs):
        if TRAFILATURA_EMPTY in html:
            return None
        return re.sub(r"<[^>]+>", " ", html.split("<body>", 1)[-1]).strip()

    def extract_metadata(html):
        match = re.search(r"<title>(.*?)</title>", html)
        return types.SimpleNamespace(title=match.group(1) if match else "")

    module.extract = extract
    module.extract_metadata = extract_metadata
    return module


def _fake_scrapling() -> types.ModuleType:
    import re

    module = types.ModuleType("scrapling")
    module.__spec__ = importlib.machinery.ModuleSpec("scrapling", None)

    class Selector:
        def __init__(self, html, url=None, adaptive=False):
            self._html = html

        def get_all_text(self, separator="\n", strip=True):
            body = self._html.split("<body>", 1)[-1]
            return separator.join(t.strip() for t in re.split(r"<[^>]+>", body) if t.strip())

    module.Selector = Selector
    return module


def _accounts_db(path: Path) -> str:
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE accounts (username TEXT, active INTEGER)")
        conn.execute("INSERT INTO accounts VALUES ('operator', 1)")
    return str(path)


@pytest.fixture()
def world(monkeypatch, tmp_path, offline):
    """Bayraklar açık, araçlar sahte, kasa dosyası geçici — kapılar GERÇEK."""
    from agent_core.services import holehe_scanner, maigret_scanner
    from backend import api

    for flag in (
        "MAIGRET", "HOLEHE", "CROSS_PLATFORM", "SEARXNG",
        "X_SENSOR", "IG_SECONDARY", "AGENT_REACH", "CRAWL4AI", "SCRAPLING",
    ):
        monkeypatch.setenv(f"ENABLE_{flag}", "1")
    monkeypatch.setenv("SEARXNG_BASE_URL", "https://searx.ornek.org")
    monkeypatch.setenv("IG_USERNAME", "operator")
    monkeypatch.setenv("IG_PASSWORD", "parola")
    monkeypatch.setenv("PINEAL_X_ACCOUNTS_DB", _accounts_db(tmp_path / "accounts.db"))
    monkeypatch.setitem(sys.modules, "twscrape", _fake_twscrape(str(tmp_path / "accounts.db")))
    monkeypatch.setitem(sys.modules, "instagrapi", _fake_instagrapi())
    monkeypatch.setitem(sys.modules, "trafilatura", _fake_trafilatura())
    monkeypatch.setitem(sys.modules, "scrapling", _fake_scrapling())
    monkeypatch.setenv("CRAWL4AI_RESEARCH_LIMIT", str(len(NEWS_PAGES)))

    async def scan_username(username, limit=None, site_timeout=None):
        return maigret_scanner.MaigretScanResult(
            requested_username=username, available=True,
            found_sites=[maigret_scanner.MaigretSiteHit(site="GitHub", url=f"https://github.com/{username}")],
            scanned_count=500, db_source="e2e", db_sites=500,
        )

    async def scan_email(email, limit=None, site_timeout=None):
        return holehe_scanner.HoleheScanResult(
            requested_email=email, available=True,
            found_sites=[holehe_scanner.HoleheSiteHit(site="spotify", domain="spotify.com")],
            scanned_count=120,
        )

    monkeypatch.setattr(maigret_scanner, "scan_username", scan_username)
    monkeypatch.setattr(holehe_scanner, "scan_email", scan_email)
    monkeypatch.setattr(api, "VAULT_FILE", str(tmp_path / "vault.json"))
    yield api
    # Odalar süreç geneli bellektir: açık kasa / onay kaydı başka teste SIZMAZ.
    for room in (ROOM, LOCKED_ROOM):
        api.app.state.rooms.pop(room, None)


async def _open_vault(client: httpx.AsyncClient) -> None:
    sealed = await client.post("/api/vault", json={"client_id": ROOM, "api_key": VAULT_KEY})
    assert sealed.status_code == 200, sealed.text
    unlocked = await client.post("/api/vault/unlock", json={"client_id": ROOM})
    assert unlocked.status_code == 200, unlocked.text


async def _initiate_and_wait(
    api, client: httpx.AsyncClient, url: str, tmp_path: Path, scraper_type: str = "x"
) -> dict:
    from agent_core.services.canonical_memory import CanonicalMemory

    api.get_executor(ROOM).memory = CanonicalMemory(storage_path=str(tmp_path / "hafiza"))
    started = await client.post(
        "/api/initiate",
        json={"client_id": ROOM, "url": url, "scraper_type": scraper_type, "subject_consent": True},
    )
    assert started.status_code == 200, started.text
    task_id = started.json()["task_id"]
    mission = api.get_room(ROOM)["mission_tasks"].get(task_id)
    if mission is None:
        # Erken dönen görev (ör. kapalı kapı) yanıt dönmeden BİTMİŞ ve kendi
        # kaydını silmiş olabilir; bu bir hata değil. Bir tur verip geçeriz.
        await asyncio.sleep(0)
        return {"task_id": task_id}
    await asyncio.wait_for(mission, timeout=240)
    assert mission.exception() is None, repr(mission.exception())
    return {"task_id": task_id}


def _ran(log: dict, cap_id: str) -> list:
    return log.get(cap_id, [])


# ======================================================== ana analiz akışı
@pytest.mark.asyncio
async def test_initiate_mission_reaches_every_pipeline_capability(world, reached, tmp_path):
    api = world
    async with _REAL_ASYNC_CLIENT(
        transport=httpx.ASGITransport(app=api.app), base_url="http://e2e"
    ) as client:
        await _open_vault(client)
        await _initiate_and_wait(api, client, f"https://x.com/{HANDLE}", tmp_path)

    missing = sorted(MISSION_CAPABILITIES - set(reached))
    assert not missing, f"/api/initiate akışı bu yeteneklere ULAŞMADI: {missing}"

    # Ulaşmak yetmez: X sensörü ve sosyal sensörler GERÇEK kanıt üretti.
    x_runs = _ran(reached, "sensor.x.twscrape")
    assert any(r.available and r.items for r in x_runs), [r.unavailable_reason for r in x_runs]
    ig_runs = _ran(reached, "sensor.ig.instagrapi")
    assert any(r.available and r.items for r in ig_runs), [r.unavailable_reason for r in ig_runs]
    # Biyografideki e-posta holehe'ye, kullanıcı adı maigret'e TAŞINDI.
    assert any(r.available for r in _ran(reached, "sensor.identity.holehe"))
    assert any(r.available for r in _ran(reached, "sensor.identity.maigret"))
    # Meslek beyanı ("Oyuncu") dış aramayla doğrulanmaya gitti (SearXNG).
    searx = _ran(reached, "sensor.search.searxng")
    assert any(r.available and r.items for r in searx), [r.unavailable_reason for r in searx]


# ================================================ operatör onayı (çapraz arama)
@pytest.mark.asyncio
async def test_operator_consent_offer_reaches_the_clean_text_spine(
    world, reached, tmp_path, monkeypatch
):
    """Çapraz arama KAPALIYKEN duran görev operatöre onay teklifi bırakır;
    operatör onaylayınca açık web araştırması temiz metin omurgasını koşar.

    [2026-12-01] Bu test yazılana dek teklifi yazan kod YOKTU (FAZ A'da
    silinmişti): uç her zaman ``no_pending_authorization`` dönüyor, üç web
    çıkarıcı yeteneği hiçbir kullanıcı akışından tetiklenmiyordu.
    """
    api = world
    monkeypatch.delenv("ENABLE_CROSS_PLATFORM", raising=False)
    _SEARX_OVERRIDE["results"] = [
        {
            "url": f"https://{NEWS_HOST}{path}",
            "title": f"Ayşe Yılmaz ({tier})",
            "content": f"@{HANDLE} oyuncu Ayşe Yılmaz röportajı.",
            "engine": "duckduckgo",
        }
        for path, tier in NEWS_PAGES.items()
    ]
    target = f"https://ornekblog.org/{HANDLE}"
    async with _REAL_ASYNC_CLIENT(
        transport=httpx.ASGITransport(app=api.app), base_url="http://e2e"
    ) as client:
        await _open_vault(client)
        await _initiate_and_wait(api, client, target, tmp_path, scraper_type="auto")

        room = api.get_room(ROOM)
        offer = room.get("pending_alternative_authorization")
        assert offer is not None, "kapalı çapraz aramada operatöre onay teklifi YAZILMADI"
        assert offer["url"] == target
        assert set(offer["alternatives"]) == {"public_web_search", "cross_platform"}
        # Teklif tek başına hiçbir yeteneği koşturmaz (dış istek yok).
        assert not (CONSENT_CAPABILITIES & set(reached))

        answer = await client.post(
            "/api/scraper/authorize-alternative",
            json={"client_id": ROOM, "alternative": "public_web_search", "approved": True},
        )
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["status"] == "research_completed", body
    assert "pending_alternative_authorization" not in room
    assert not room.get("authorized_alternatives"), (
        "tek seferlik public-web araştırma kalıcı oda yetkisi bırakamaz"
    )

    missing = sorted(CONSENT_CAPABILITIES - set(reached))
    assert not missing, f"onaylı araştırma bu yeteneklere ULAŞMADI: {missing}"
    providers = {
        row["crawl"]["provider"] for row in body["research"]["results"] if "crawl" in row
    }
    # Her kademe kendi sayfasında GERÇEK metin üretti (hangisinin ürettiği yazılı).
    assert providers == CONSENT_CAPABILITIES, providers


# ======================================================== X ikinci okuma yolu
@pytest.mark.asyncio
async def test_x_without_session_pool_falls_back_to_agent_reach(
    world, reached, tmp_path, monkeypatch
):
    """twscrape kütüphanesi yokken X görevi ``agent-reach`` CLI'ına düşer."""
    api = world
    monkeypatch.setitem(sys.modules, "twscrape", None)
    script = tmp_path / "agent_reach_cli.py"
    script.write_text(
        "import sys\n"
        "assert sys.argv[1] == 'read'\n"
        f"print('@{HANDLE} — Oyuncu. Bu akşam sahnedeyiz; tiyatro ve dizi.')\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("PINEAL_AGENT_REACH_CMD", f"{sys.executable} {script}")
    async with _REAL_ASYNC_CLIENT(
        transport=httpx.ASGITransport(app=api.app), base_url="http://e2e"
    ) as client:
        await _open_vault(client)
        await _initiate_and_wait(api, client, f"https://x.com/{HANDLE}", tmp_path)

    assert "sensor.x.twscrape" not in reached  # kütüphane yok → gövdeye girilmez
    runs = _ran(reached, "sensor.web.agent_reach")
    assert any(r.available and r.items for r in runs), [r.unavailable_reason for r in runs]


# =========================================================== araç uçları
#: Operatörün araç panellerindeki uçlardan (medya, kurum, dil, ses, jüri,
#: rapor, telefon) GERÇEK HTTP isteğiyle ulaşılan yetenekler.
TOOL_CAPABILITIES = frozenset({
    "sensor.media.fetch", "analyzer.media.frames", "analyzer.media.similarity",
    "extractor.media.transcript",
    "sensor.company.harvester", "sensor.company.seo", "sensor.company.people",
    "extractor.text.language", "extractor.text.translate_local",
    "voice.tts.local", "voice.stt.local", "voice.report.script",
    "verifier.jury.local",
    "renderer.report.pdf", "renderer.report.diagram", "renderer.report.video",
    "sensor.identity.phone_probe",
})


def _cli(tmp_path: Path, name: str, body: str) -> Path:
    """Gerçek alt süreç olarak koşan sahte CLI (python betiği)."""
    import os

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    if os.name == "nt":
        py_script = bin_dir / f"{name}.py"
        py_script.write_text(body, encoding="utf-8")
        cmd_script = bin_dir / f"{name}.cmd"
        cmd_script.write_text(
            f'@echo off\r\n"{sys.executable}" "{py_script}" %*\r\n',
            encoding="utf-8",
        )
        return cmd_script
    script = bin_dir / name
    script.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
    script.chmod(0o755)
    return script


@pytest.fixture()
def tools(world, tmp_path, monkeypatch):
    """Araç uçlarının kapıları AÇIK; motorlar yerel (127.0.0.1) ya da sahte CLI."""
    import os

    for flag in (
        "MEDIA_FORENSICS", "COMPANY_TARGETING", "LOCAL_TRANSLATE", "LOCAL_TTS",
        "LOCAL_STT", "LOCAL_JURY", "REPORT_FACTORY",
    ):
        monkeypatch.setenv(f"ENABLE_{flag}", "1")
    local = "http://127.0.0.1:8765"
    monkeypatch.setenv("PINEAL_TRANSLATE_URL", f"{local}/translate")
    monkeypatch.setenv("PINEAL_TTS_URL", f"{local}/tts")
    monkeypatch.setenv("PINEAL_STT_URL", f"{local}/stt")
    monkeypatch.setenv("PINEAL_TRANSCRIBE_URL", f"{local}/transcribe")
    monkeypatch.setenv("PINEAL_JURY_LOCAL_URL", f"{local}/v1")
    monkeypatch.setenv("PINEAL_JURY_LOCAL_MODELS", "m1,m2,m3")
    # Yerel medya yetenekleri, geçici dizindeki örnek medyayı okuyabilsin.
    monkeypatch.setenv("PINEAL_MEDIA_LOCAL_ROOTS", str(tmp_path))
    for name in ("MEDIA", "SPEECH", "REPORT"):
        monkeypatch.setenv(f"PINEAL_{name}_DIR", str(tmp_path / name.lower()))
    harvester = _cli(
        tmp_path, "theHarvester",
        "import json, sys\n"
        "prefix = sys.argv[sys.argv.index('-f') + 1]\n"
        "json.dump({'emails': ['iletisim@ornek-kurum.com'], 'hosts': ['www.ornek-kurum.com']},"
        " open(prefix + '.json', 'w'))\n",
    )
    monkeypatch.setenv("PINEAL_HARVESTER_CMD", str(harvester))
    # ffmpeg taklidi: son argümana (çıktı yolu) küçük bir dosya yazar.
    _cli(tmp_path, "ffmpeg", "import sys\nopen(sys.argv[-1], 'wb').write(b'\\x00' * 64)\n")
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}")
    return world


def _tool_calls(tmp_path: Path, room: str) -> dict[str, tuple[str, dict]]:
    from PIL import Image

    photo = tmp_path / "foto.png"
    Image.new("RGB", (120, 90), (30, 120, 200)).save(photo)
    voice = tmp_path / "ses.wav"
    voice.write_bytes(_wav(1.0))
    evidence = [{
        "evidence_id": "ev_" + "a" * 20,
        "epistemic_type": "observation",
        "source_engine": "twscrape",
        "content": "Gönderi: 'Bu akşam sahnedeyiz'",
        "provenance_refs": [f"https://x.com/{HANDLE}/status/1000"],
    }]
    calls = {
        "media_photo": ("/api/media/analyze", {
            "source": str(photo), "client_id": room, "modes": ["fetch", "frames", "similarity"],
        }),
        "media_voice": ("/api/media/analyze", {
            "source": str(voice), "client_id": room, "modes": ["transcript"],
        }),
        "company": ("/api/company/scan", {
            "domain": "ornek-kurum.com", "client_id": room, "modes": ["harvester", "seo", "people"],
        }),
        "detect": ("/api/language/detect", {
            "text": "Bugün hava çok güzel, yarın tiyatroya gideceğiz.", "client_id": room,
        }),
        "translate": ("/api/language/translate", {
            "text": "Bugün hava çok güzel.", "target": "en", "client_id": room,
        }),
        "say": ("/api/speech/say", {"text": "Rapor hazır, Mösyö.", "client_id": room}),
        "report_voice": ("/api/speech/report", {
            "client_id": room, "report": {"target": HANDLE, "status": "COMPLETED"},
        }),
        "jury": ("/api/jury/vote", {
            "claim": "Hedef hesap 2021'den beri aktif.",
            "evidence": "Arşiv kaydı: ilk gönderi 2021-03-04.", "client_id": room,
        }),
        "report": ("/api/report/build", {
            "title": "Örnek Rapor", "subject": HANDLE, "client_id": room,
            "evidence": evidence, "formats": ["pdf", "diagram", "video"],
        }),
        "phone": ("/api/commander/phone-probe", {
            "phone": "+90 552 956 87 63", "client_id": room, "subject_consent": True,
        }),
    }
    return calls


async def _call_tools(
    api, tmp_path: Path, *, unlock: bool, room: str = ROOM
) -> dict[str, httpx.Response]:
    answers: dict[str, httpx.Response] = {}
    async with _REAL_ASYNC_CLIENT(
        transport=httpx.ASGITransport(app=api.app), base_url="http://e2e"
    ) as client:
        if unlock:
            await _open_vault(client)
        for name, (path, body) in _tool_calls(tmp_path, room).items():
            answers[name] = await client.post(path, json=body)
        answers["listen"] = await client.post(
            f"/api/speech/listen?client_id={room}",
            files={"file": ("mic.wav", _wav(1.0), "audio/wav")},
        )
    return answers


@pytest.mark.asyncio
async def test_operator_tool_endpoints_reach_their_capabilities(tools, reached, tmp_path):
    answers = await _call_tools(tools, tmp_path, unlock=True)
    for name, response in answers.items():
        assert response.status_code == 200, (name, response.status_code, response.text[:300])

    missing = sorted(TOOL_CAPABILITIES - set(reached))
    assert not missing, f"araç uçları bu yeteneklere ULAŞMADI: {missing}"
    # Ulaşmak yetmez: her yetenek yerel motor/araçla GERÇEK sonuç üretti.
    failed = {
        cap: [(r.unavailable_reason, r.error) for r in reached[cap]]
        for cap in TOOL_CAPABILITIES
        if not any(r.available for r in reached[cap])
    }
    assert not failed, failed


@pytest.mark.asyncio
async def test_locked_vault_keeps_every_tool_capability_closed(tools, reached, tmp_path):
    """Aynı istekler kasa KİLİTLİYKEN: hiçbir yeteneğin gövdesine girilmez."""
    # Ayrı oda: kasa ODA bazlıdır; başka testin açtığı kasa buraya sızmaz.
    answers = await _call_tools(tools, tmp_path, unlock=False, room=LOCKED_ROOM)
    entered = sorted(TOOL_CAPABILITIES & set(reached))
    assert not entered, f"kasa kilitliyken koşan yetenek(ler): {entered}"
    for name, response in answers.items():
        body = response.text.lower()
        assert response.status_code == 423 or "vault" in body or "kasa" in body, (
            name, response.status_code, response.text[:300]
        )


@pytest.mark.asyncio
async def test_locked_vault_blocks_initiate_mission(world, reached, tmp_path):
    """Kasa kilitliyken /api/initiate IG, X ve çapraz/desteklenmeyen hedeflerde hiçbir yeteneğe giremez."""
    api = world
    async with _REAL_ASYNC_CLIENT(
        transport=httpx.ASGITransport(app=api.app), base_url="http://e2e"
    ) as client:
        for target in (
            f"https://www.instagram.com/{HANDLE}/",
            f"https://x.com/{HANDLE}",
            f"https://ornekblog.org/{HANDLE}",
        ):
            r = await client.post("/api/initiate", json={
                "url": target,
                "scraper_type": "auto",
                "client_id": LOCKED_ROOM,
                "subject_consent": True,
                "report_path": str(tmp_path / "locked_report.md"),
            })
            assert r.status_code == 423 or "vault" in r.text.lower() or "kasa" in r.text.lower(), (
                target, r.status_code, r.text[:300]
            )
    assert not reached, f"kasa kilitliyken /api/initiate üzerinden koşan yetenekler: {sorted(reached)}"


@pytest.mark.asyncio
async def test_locked_vault_blocks_alternative_authorization(world, reached):
    """Kasa kilitliyken /api/scraper/authorize-alternative onay veremez ve dış araştırma başlatamaz."""
    from datetime import datetime, timezone

    api = world
    room = api.get_room(LOCKED_ROOM)
    room["pending_alternative_authorization"] = {
        "url": f"https://ornekblog.org/{HANDLE}",
        "task_id": "locked-task-01",
        "operator_id": "anonymous",
        "requested_at": datetime.now(timezone.utc).isoformat(),
        "alternatives": ["public_web_search", "cross_platform"],
    }
    async with _REAL_ASYNC_CLIENT(
        transport=httpx.ASGITransport(app=api.app), base_url="http://e2e"
    ) as client:
        for alt in ("public_web_search", "cross_platform"):
            r = await client.post("/api/scraper/authorize-alternative", json={
                "client_id": LOCKED_ROOM,
                "alternative": alt,
                "approved": True,
            })
            assert r.status_code == 423 or "vault" in r.text.lower() or "kasa" in r.text.lower(), (
                alt, r.status_code, r.text[:300]
            )
    assert not reached, f"kasa kilitliyken onay ucundan koşan yetenekler: {sorted(reached)}"
    assert not room.get("authorized_alternatives"), "kasa kilitliyken yetki kaydı yazılamaz"


# ================================================================ defter
FALLBACK_CAPABILITIES = frozenset({"sensor.web.agent_reach"})

#: Hiçbir kullanıcı girişinden ulaşılamayan yetenekler (sebebiyle). BOŞ.
#: Yeni bir yetenek eklenip hiçbir akışa bağlanmazsa buraya sebebiyle yazılmalı
#: ya da yukarıdaki kümelerden birine (ve bir teste) girmelidir.
ORPHANS: dict[str, str] = {}


def test_every_registered_capability_has_an_end_to_end_entry_point():
    bootstrap()
    covered = MISSION_CAPABILITIES | CONSENT_CAPABILITIES | TOOL_CAPABILITIES | FALLBACK_CAPABILITIES
    registered = set(default_registry.ids())
    unknown = sorted(covered - registered)
    assert not unknown, f"defterde olmayan yetenek adı (yazım hatası?): {unknown}"
    orphan = sorted(registered - covered - set(ORPHANS))
    assert not orphan, f"uçtan uca giriş noktası olmayan yetenek(ler): {orphan}"
    # Kümeler ayrık: her yetenek TEK bir giriş akışına yazılır (çift sayım yok).
    sets = (MISSION_CAPABILITIES, CONSENT_CAPABILITIES, TOOL_CAPABILITIES, FALLBACK_CAPABILITIES)
    assert sum(len(x) for x in sets) == len(covered)
