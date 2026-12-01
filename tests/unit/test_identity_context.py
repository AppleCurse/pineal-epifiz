"""[P1] IdentityContext: bio-kopya süzgeci, adaş derecelendirmesi, IG başarılıyken zenginleştirme."""
from types import SimpleNamespace

import pytest

from agent_core.services.identity_context import (
    BIO_COPY_JACCARD,
    bio_similarity,
    build_identity_context,
    declared_category_of,
    grade_entity_match,
)
from backend.services.osint_dossier import run_osint_dossier

BIO = "Kategori: Oyuncu\nTiyatro ve dizi oyuncusu. İstanbul Devlet Tiyatrosu. Menajer iletişim için DM."
PROFILE = {
    "username": "@ornekoyuncu",
    "name": "Ayşe Örnek",
    "bio": BIO,
    "posts": ["Setten bir kare"],
    "followers": 80400,
    "external_urls": ["https://ornekajans.com/ayse"],
}


def _r(url, content):
    return SimpleNamespace(source_url=url, content=content, provider="test")


def test_bio_similarity_catches_mirror_pages_with_headers():
    mirror = "ornekoyuncu Instagram profile viewer — " + BIO + " — 439 posts"
    assert bio_similarity(BIO, mirror) >= BIO_COPY_JACCARD
    assert bio_similarity(BIO, "Ayşe Örnek yeni dizinin başrolünde; çekimler Kapadokya'da sürüyor.") < 0.2


def test_entity_match_grades():
    ctx = {"oyuncu", "tiyatro", "ornekajans"}
    kw = {"handle": "ornekoyuncu", "name": "Ayşe Örnek", "context_tokens": ctx}
    assert grade_entity_match("", "https://x.com/ornekoyuncu", **kw) == "handle"
    assert grade_entity_match("profil: ornekoyuncu_fan", "https://f.test", **kw) == "none"
    assert grade_entity_match("Ayse Ornek tiyatro sahnesinde", "https://n.test", **kw) == "name_and_context"
    assert grade_entity_match("Ayşe Örnek, muhasebe uzmanı", "https://l.test", **kw) == "name_only"
    assert grade_entity_match("Ayşe Yılmaz oyuncu", "https://n.test", **kw) == "none"


def test_identity_context_separates_copies_homonyms_and_independent_sources():
    ctx = build_identity_context(
        [
            _r("https://picuki.example/ornekoyuncu", "ornekoyuncu profile — " + BIO),
            _r("https://imginn.example/ornekoyuncu", "ornekoyuncu posts — " + BIO + " Bio"),  # sendikasyon kopyası
            _r("https://haber.example/a", "Ayşe Örnek tiyatro oyuncusu yeni oyunla sahnede."),
            _r("https://www.haber.example/b", "Ayşe Örnek'in oyuncu olarak rol aldığı dizi yayında."),
            _r("https://linkedin.example/ayse", "Ayşe Örnek — muhasebe uzmanı, Ankara."),
            _r("https://unrelated.example", "Tamamen alakasız bir sayfa içeriği burada duruyor."),
        ],
        target_profile=PROFILE,
        handle="ornekoyuncu",
        mode="enrich",
    )
    by_url = {s.url: s for s in ctx.sources}
    assert "https://imginn.example/ornekoyuncu" not in by_url  # yakın-kopya tekilleştirildi
    picuki = by_url["https://picuki.example/ornekoyuncu"]
    assert picuki.bio_copy and picuki.entity_match_grade == "handle" and not picuki.independent
    assert by_url["https://haber.example/a"].independent
    assert by_url["https://linkedin.example/ayse"].entity_match_grade == "name_only"
    assert not by_url["https://linkedin.example/ayse"].independent
    # aynı host (www. farkı) tek bağımsız kaynak sayılır
    assert ctx.independent_source_count == 1
    assert ctx.bio_copy_count == 1
    assert ctx.status == "OK" and ctx.homonym_risk is False
    assert ctx.declared_category == "Oyuncu"


def test_status_when_only_copies_or_homonyms():
    copies = build_identity_context(
        [_r("https://picuki.example/x", "ornekoyuncu — " + BIO)], target_profile=PROFILE, handle="ornekoyuncu",
    )
    assert copies.status == "BIO_COPIES_ONLY" and copies.independent_source_count == 0
    homonym = build_identity_context(
        [_r("https://l.example", "Ayşe Örnek — muhasebe uzmanı.")], target_profile=PROFILE, handle="ornekoyuncu",
    )
    assert homonym.status == "HOMONYM_ONLY" and homonym.homonym_risk is True
    down = build_identity_context([], target_profile=PROFILE, handle="x", search_available=False)
    assert down.status == "UNAVAILABLE"


def test_declared_category_from_field_or_bio():
    assert declared_category_of({"category": "Doktor"}) == "Doktor"
    assert declared_category_of({"bio": "Kategori: Oyuncu\n🎭"}) == "Oyuncu"
    assert declared_category_of({"bio": "merhaba"}) == ""


class _Search:
    def __init__(self):
        self.queries = []

    async def search(self, q, num_results=6):
        self.queries.append(q)
        return SimpleNamespace(
            available=True, error=None,
            results=[_r("https://haber.example/a", "Ayşe Örnek tiyatro oyuncusu yeni oyunla sahnede.")],
        )


@pytest.mark.asyncio
async def test_enrich_mode_keeps_scraped_profile_and_adds_identity_context():
    search = _Search()
    tp = dict(PROFILE)
    logs = []

    async def _no_scrape(*a, **k):
        raise AssertionError("bu testte işletme kazıması beklenmiyor")

    result = await run_osint_dossier(
        url="https://www.instagram.com/ornekoyuncu/",
        effective_type="instagram",
        x_sensor_reason="",
        target_profile=tp,
        executor=SimpleNamespace(search_engine=search),
        scrape_instagram=_no_scrape,
        cookie="",
        log=lambda lvl, msg: logs.append(msg),
        mode="enrich",
    )
    # Kazınan alanlar EZİLMEDİ
    assert tp["bio"] == BIO and tp["posts"] == ["Setten bir kare"] and tp["followers"] == 80400
    assert "search_snippets" not in tp
    ic = tp["identity_context"]
    assert ic["mode"] == "enrich" and ic["status"] == "OK" and ic["independent_source_count"] == 1
    # Beyan edilen meslek isimle birlikte aranır
    assert "Ayşe Örnek Oyuncu" in search.queries
    assert result.channel_rows
    assert any("KİMLİK BAĞLAMI" in m for m in logs)


@pytest.mark.asyncio
async def test_enrich_mode_search_failure_does_not_destroy_profile():
    class _Boom:
        async def search(self, q, num_results=6):
            raise RuntimeError("down")

    tp = dict(PROFILE)
    await run_osint_dossier(
        url="https://www.instagram.com/ornekoyuncu/", effective_type="instagram", x_sensor_reason="",
        target_profile=tp, executor=SimpleNamespace(search_engine=_Boom()),
        scrape_instagram=None, cookie="", log=lambda *a: None, mode="enrich",
    )
    assert tp["bio"] == BIO and tp["posts"] == ["Setten bir kare"]
    assert tp["identity_context"]["status"] == "UNAVAILABLE"
