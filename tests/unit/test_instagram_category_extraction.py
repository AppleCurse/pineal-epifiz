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
    assert report.verifications[0].evidence_url == "https://example.com/ozlem-leman-davran"
    assert "Açık Web Bulgusu" in report.verifications[0].contradiction_detail
    assert report.status == "UNVERIFIED"
    assert report.data_confidence is False
    assert report.confidence == 0.0


def test_parse_real_profile_parses_turkish_thousands_and_millions():
    scraper = InstagramGhostScraper()
    html = (
        '<html><head>'
        '<meta property="og:title" content="Özlem Leman Davran 🗝️ (@lemandavran) • Instagram">'
        '<meta property="og:description" content="80,4 B Takipçi, 875 Takip edilen, 439 Gönderi - '
        'Özlem Leman Davran Instagram\'da: &quot;🎭 🎈&quot;">'
        '</head><body>'
        '<script>{"category_name":"Oyuncu","is_private":false}</script>'
        '</body></html>'
    )
    profile = scraper._parse_real_profile({}, html, "lemandavran")
    assert profile.follower_count == 80_400
    assert profile.following_count == 875
    assert profile.post_count == 439
    assert profile.biography == "Kategori: Oyuncu\n🎭 🎈"


@pytest.mark.asyncio
async def test_autonomous_verifier_supports_real_search_result_fields():
    from agent_core.services.search_engine import SearchResult

    class _RealFieldSearch:
        tavily_key = "tvly-test-real"
        serpapi_key = None
        exa_key = None

        async def search(self, query, num_results=2):
            return SimpleNamespace(
                available=True,
                results=[
                    SearchResult(
                        query=query,
                        source_url="https://www.sinematurk.com/kisi/ozlem-leman-davran",
                        content="Özlem Leman Davran tiyatro, sinema ve dizi oyuncusudur.",
                    )
                ],
            )

    class _EmptyClaimGateway:
        async def query_json_chain(self, prompt, schema, **kwargs):
            return schema(claims=[])

    verifier = AutonomousVerifier(_RealFieldSearch())
    report = await verifier._verify_bio_claims(
        {"target_profile": {"name": "Özlem Leman Davran 🗝️", "username": "lemandavran", "bio": "🎭 🎈"}},
        None,
        _EmptyClaimGateway(),
    )
    assert report.status == "UNVERIFIED"
    assert report.data_confidence is False
    assert report.confidence == 0.0
    assert len(report.verifications) == 1
    assert report.verifications[0].evidence_url == "https://www.sinematurk.com/kisi/ozlem-leman-davran"
    assert "oyuncusudur" in report.verifications[0].contradiction_detail


@pytest.mark.asyncio
async def test_declared_category_oyuncu_is_verified_via_five_source_panel():
    from agent_core.agents.autonomous_verifier import VerificationResult
    from agent_core.services.search_engine import SearchResult

    src_url = "https://www.sinematurk.com/kisi/ozlem-leman-davran"
    src_text = "Özlem Leman Davran tiyatro, sinema ve dizi oyuncusudur."
    queries = []

    class _FiveSourceSearch:
        tavily_key = "tvly-test-five"
        serpapi_key = None
        exa_key = None

        async def search(self, query, num_results=2):
            queries.append((query, num_results))
            return SimpleNamespace(
                available=True,
                results=[SearchResult(query=query, source_url=src_url, content=src_text)],
            )

    class _CategoryPanelGateway:
        def get_agent_chain(self, agent_name, task):
            if agent_name == "autonomous_verifier":
                return ["anthropic/claude-sonnet-5"]
            raise KeyError(agent_name)

        async def query_json_chain(self, prompt, schema, **kwargs):
            agent_name = kwargs.get("agent_name", "")
            if agent_name == "autonomous_verifier_extract":
                return schema(claims=[])  # LLM tek kelimelik kategoriyi atlasa bile yakalanmalı
            if str(agent_name).startswith("pineal_juror"):
                return VerificationResult(
                    claim_text="Oyuncu",
                    truth_status="DOĞRULANDI",
                    evidence_url=src_url,
                    evidence_quote="tiyatro, sinema ve dizi oyuncusudur",
                )
            raise AssertionError(f"beklenmeyen ajan: {agent_name}")

    verifier = AutonomousVerifier(_FiveSourceSearch())
    report = await verifier.execute(
        {
            "target_profile": {
                "name": "Özlem Leman Davran 🗝️",
                "username": "lemandavran",
                "bio": "Kategori: Oyuncu\n🎭 🎈",
            }
        },
        None,
        _CategoryPanelGateway(),
    )
    assert queries == [("Özlem Leman Davran Oyuncu", 5)]
    assert report.status == "VERIFIED"
    assert report.data_confidence is True
    assert report.overall_authenticity_score == 1.0
    assert report.verifications[0].claim_text == "Oyuncu"
    assert report.verifications[0].truth_status == "DOĞRULANDI"
    assert report.verifications[0].evidence_url == src_url


@pytest.mark.asyncio
async def test_human_behavior_local_image_path_does_not_raise_nameerror(tmp_path):
    import cv2
    import numpy as np
    from agent_core.agents.human_behavior import DigitalColdReading, HumanBehaviorAnalyzer

    img_path = tmp_path / "post_0.jpg"
    img = np.full((80, 80, 3), 120, dtype=np.uint8)
    cv2.imwrite(str(img_path), img)

    class _FakeHBGateway:
        async def query_json_chain(self, prompt, schema, **kwargs):
            return DigitalColdReading(
                observations=["Görsel incelendi"],
                possible_interpretations=["Sakin kompozisyon"],
                confidence=0.75,
            )

    analyzer = HumanBehaviorAnalyzer()
    reading = await analyzer.execute(
        {
            "target_profile": {
                "bio": "Kategori: Oyuncu",
                "posts": ["Yeni oyun provası"],
                "post_times": ["20:30"],
                "images": [str(img_path)],
            }
        },
        None,
        _FakeHBGateway(),
    )
    assert reading.data_confidence is True
    assert len(reading.micro_signals) >= 1



@pytest.mark.asyncio
async def test_category_field_only_profile_is_still_web_verified_and_tagged():
    """[P0] Bio boş, yalnız `category="Oyuncu"` → iddia yakalanır, dış web
    araması koşar, sonuç `claim_category="meslek"` ve dürüst kaynakla etiketlenir."""
    from agent_core.agents.autonomous_verifier import VerificationResult
    from agent_core.services.search_engine import SearchResult

    src_url = "https://www.sinematurk.com/kisi/ornek-kisi"
    queries = []

    class _Search:
        tavily_key = "tvly-test-cat"
        serpapi_key = None
        exa_key = None

        async def search(self, query, num_results=2):
            queries.append(query)
            return SimpleNamespace(
                available=True,
                results=[SearchResult(query=query, source_url=src_url, content="Örnek Kişi dizi oyuncusudur.")],
            )

    class _Gateway:
        def get_agent_chain(self, agent_name, task):
            if agent_name == "autonomous_verifier":
                return ["anthropic/claude-sonnet-5"]
            raise KeyError(agent_name)

        async def query_json_chain(self, prompt, schema, **kwargs):
            agent_name = kwargs.get("agent_name", "")
            if agent_name == "autonomous_verifier_extract":
                return schema(claims=[])
            return VerificationResult(
                claim_text="Oyuncu", truth_status="DOĞRULANDI",
                evidence_url=src_url, evidence_quote="dizi oyuncusudur",
            )

    report = await AutonomousVerifier(_Search()).execute(
        {"target_profile": {"name": "Örnek Kişi", "username": "ornek", "bio": "", "category": "Oyuncu"}},
        None,
        _Gateway(),
    )
    assert queries == ["Örnek Kişi Oyuncu"]
    v = report.verifications[0]
    assert v.claim_text == "Oyuncu"
    assert v.claim_category == "meslek"
    assert v.claim_source_refs == ["target_profile.category"]
    assert report.status == "VERIFIED"


def test_unverified_report_can_never_carry_confidence():
    """[P0 · KIRMIZI ÇİZGİ] status=UNVERIFIED → data_confidence=False, confidence=0.0."""
    from agent_core.agents.autonomous_verifier import VerifierReport

    report = VerifierReport(status="UNVERIFIED", data_confidence=True, confidence=0.8)
    assert report.data_confidence is False
    assert report.confidence == 0.0
    assert report.fallback_reason == "unverified_confidence_cleared"
    kept = VerifierReport(status="UNVERIFIED", confidence=0.4, fallback_reason="no_claims")
    assert kept.confidence == 0.0 and kept.fallback_reason == "no_claims"
    verified = VerifierReport(status="VERIFIED", data_confidence=True, confidence=0.9)
    assert verified.confidence == 0.9 and verified.data_confidence is True
