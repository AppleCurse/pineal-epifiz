"""[P1 · PR #205] IdentityContext eklemeleri (PR #204 omurgası üzerinde).

PR #204 sendikasyon kopyalarını tekilleştirir ve adaşları karantinaya alır.
PR #205 bunun üzerine:

1. Hedefin KENDİ biyografisini kopyalayan ayna/görüntüleyici sayfalar bağımsız
   kaynak sayılmaz (``bio_similarity >= 0.60``, kapsama-duyarlı).
2. Çok kısa biyografide (yalnız ad) kopya kontrolü yapılmaz — aksi hâlde adı
   geçen her sayfa "kopya" görünürdü.
3. Beyan edilen kategori tek yerden okunur (``declared_category_of``) ve OSINT
   dosyasında isimle birlikte aranır.
"""
from types import SimpleNamespace

import pytest

from agent_core.services.identity_context import (
    BIO_COPY_JACCARD,
    bio_similarity,
    build_identity_context_from_results,
    declared_category_of,
    enrich_public_identity_context,
)
from backend.services.osint_dossier import run_osint_dossier

BIO = "Kategori: Oyuncu\nTiyatro ve dizi oyuncusu. İstanbul Devlet Tiyatrosu. Menajer iletişim için DM."
PROFILE = {
    "username": "@ornekoyuncu",
    "name": "Ayşe Örnek",
    "bio": BIO,
    "category": "Oyuncu",
}


def test_bio_similarity_catches_mirror_pages_with_headers():
    mirror = "ornekoyuncu Instagram profile viewer — " + BIO + " — 439 posts"
    assert bio_similarity(BIO, mirror) >= BIO_COPY_JACCARD
    assert bio_similarity(BIO, "Ayşe Örnek yeni dizinin başrolünde; çekimler Kapadokya'da sürüyor.") < 0.2


def test_short_bio_never_marks_name_pages_as_copies():
    short_bio = "Özlem Leman Davran\nKategori: Oyuncu"
    assert bio_similarity(short_bio, "Özlem Leman Davran tiyatro oyuncusudur.") == 0.0


def test_bio_mirror_is_kept_but_not_counted_as_independent():
    results = [
        {"url": "https://picuki.example/ornekoyuncu", "title": "ornekoyuncu", "snippet": "ornekoyuncu profile — " + BIO},
        {"url": "https://haber.example/a", "title": "Ayşe Örnek", "snippet": "Ayşe Örnek tiyatro oyuncusu yeni oyunla sahnede."},
    ]
    ctx = build_identity_context_from_results(results, PROFILE)
    by_url = {c["primary_url"]: c for c in ctx["clusters"]}
    assert by_url["https://picuki.example/ornekoyuncu"]["bio_copy"] is True
    assert by_url["https://haber.example/a"]["bio_copy"] is False
    assert ctx["independent_source_count"] == 1
    assert ctx["bio_copy_count"] == 1
    assert ctx["independent_domains"] == ["haber.example"]


def test_only_bio_mirrors_means_zero_independent_sources():
    ctx = build_identity_context_from_results(
        [{"url": "https://imginn.example/x", "title": "ornekoyuncu", "snippet": "ornekoyuncu — " + BIO}],
        PROFILE,
    )
    assert ctx["independent_source_count"] == 0 and ctx["bio_copy_count"] == 1


@pytest.mark.asyncio
async def test_enrich_does_not_count_mirrors():
    class _Search:
        tavily_key = "k"
        serpapi_key = None
        exa_key = None

        async def search(self, q, num_results=5):
            return SimpleNamespace(available=True, results=[
                {"url": "https://picuki.example/ornekoyuncu", "title": "ornekoyuncu", "snippet": "ornekoyuncu — " + BIO},
            ])

    ctx = await enrich_public_identity_context(dict(PROFILE), _Search())
    assert ctx["independent_source_count"] == 0


def test_declared_category_from_field_or_bio():
    assert declared_category_of({"category": "Doktor"}) == "Doktor"
    assert declared_category_of({"business_category_name": "Sanatçı"}) == "Sanatçı"
    assert declared_category_of({"bio": "Kategori: Oyuncu\n🎭"}) == "Oyuncu"
    assert declared_category_of({"category": "None", "bio": "merhaba"}) == ""
    assert declared_category_of(None) == ""


@pytest.mark.asyncio
async def test_dossier_searches_declared_category_with_name():
    queries: list[str] = []

    class _Search:
        async def search(self, q, num_results=6):
            queries.append(q)
            return SimpleNamespace(available=True, error=None, results=[])

    tp = {"username": "ornekoyuncu", "name": "Ayşe Örnek", "bio": BIO}
    await run_osint_dossier(
        url="https://www.instagram.com/ornekoyuncu/",
        effective_type="cross",
        x_sensor_reason="",
        target_profile=tp,
        executor=SimpleNamespace(search_engine=_Search()),
        scrape_instagram=None,
        cookie="",
        log=lambda *a: None,
    )
    assert any(q.endswith(" Oyuncu") for q in queries), queries


class _KeylessSearch:
    """Anahtarsız arama motoru: yalnız SearXNG bayrağı ile ayrışır."""

    tavily_key = None
    serpapi_key = None
    exa_key = None

    def __init__(self, searxng: bool):
        self._searx = searxng
        self.queries: list[str] = []

    def _searxng_enabled(self) -> bool:
        return self._searx

    async def search(self, q, num_results=5):
        self.queries.append(q)
        return SimpleNamespace(available=True, results=[])


@pytest.mark.asyncio
async def test_keyless_searxng_still_verifies_declared_occupation():
    """[2026-12-01] Anahtarsız kurulumda SearXNG açıksa meslek beyanı ARANIR."""
    engine = _KeylessSearch(searxng=True)
    ctx = await enrich_public_identity_context(
        {"username": "ayse_oyuncu", "name": "Ayşe Yılmaz", "bio": "Kategori: Oyuncu"}, engine
    )
    assert any("Oyuncu" in q for q in engine.queries), engine.queries
    assert ctx["declared_category"] == "Oyuncu"


@pytest.mark.asyncio
async def test_without_any_configured_provider_identity_search_stays_off():
    """Davranış korunur: ne anahtar ne SearXNG varsa kazıma yedeğiyle aranmaz."""
    engine = _KeylessSearch(searxng=False)
    ctx = await enrich_public_identity_context(
        {"username": "ayse_oyuncu", "name": "Ayşe Yılmaz", "bio": "Kategori: Oyuncu"}, engine
    )
    assert ctx == {} and engine.queries == []
