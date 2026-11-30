"""Unit tests for Instagram category/post-detail extraction and complementary web verification."""

from types import SimpleNamespace
import pytest

from agent_core.agents.autonomous_verifier import AutonomousVerifier
from agent_core.scraper.instagram_ghost import InstagramGhostScraper


def test_parse_real_profile_includes_category_name_in_biography():
    scraper = InstagramGhostScraper()
    html = (
        '<html><head>'
        '<meta property="og:title" content="Özlem Leman Davran (@lemandavran) • Instagram">'
        '<meta property="og:description" content="80.4K Followers, 460 Following, 50 Posts - '
        'on Instagram: &quot;Özlem Leman Davran 🗝️\\n💫 🎈&quot;">'
        '</head><body>'
        '<script>{"category_name":"Oyuncu","is_private":false}</script>'
        '</body></html>'
    )
    profile = scraper._parse_real_profile({}, html, "lemandavran")
    assert profile.biography is not None
    assert "Oyuncu" in profile.biography
    assert "Özlem Leman Davran" in profile.biography


def test_extract_post_detail_reads_visible_time_and_og_description():
    html = (
        '<html><head>'
        '<meta property="og:image" content="https://cdn.example.com/p1.jpg">'
        '<meta property="og:description" content="120 likes, 5 comments - lemandavran on November 10, 2026: &quot;Yeni set gunu&quot;">'
        '</head><body>'
        '<a href="/p/ABC12345/">post</a>'
        '<time datetime="2026-11-10T12:30:00.000Z">10 Kasım</time>'
        '</body></html>'
    )
    detail = InstagramGhostScraper._extract_post_detail(html, "ABC12345")
    assert detail.get("taken_at") is not None
    assert detail.get("caption") == "Yeni set gunu"
    assert detail.get("post_type") == "image"


@pytest.mark.asyncio
async def test_autonomous_verifier_runs_complementary_open_web_search_when_no_claims():
    calls = []

    class _FakeSearch:
        tavily_key = "tvly-test-0001"
        serpapi_key = None
        exa_key = None

        async def search(self, query, num_results=2):
            calls.append((query, num_results))
            return SimpleNamespace(
                available=True,
                results=[
                    SimpleNamespace(
                        title="Özlem Leman Davran - Oyuncu",
                        url="https://example.com/ozlem-leman-davran",
                        snippet="Seksenler dizisinde Dilara rolüyle tanınan Türk oyuncu.",
                    )
                ],
            )

    class _FakeGateway:
        async def query_json_chain(self, prompt, schema, **kwargs):
            return schema(claims=[])

    verifier = AutonomousVerifier(_FakeSearch())
    report = await verifier._verify_bio_claims(
        {"target_profile": {"name": "Özlem Leman Davran", "username": "lemandavran", "bio": "💫 🎈"}},
        None,
        _FakeGateway(),
    )
    assert len(calls) == 1
    assert "Özlem Leman Davran" in calls[0][0]
    assert len(report.verifications) == 1
    assert report.verifications[0].decision_rule == "acik_web_tamamlayici_arama"
    assert "Açık Web Bulgusu" in report.verifications[0].contradiction_detail
