"""[P1] PostUnit çok-kipli gönderi kartları + görsel-başı (media_id) etiketleme."""
from datetime import datetime, timezone

import pytest

from agent_core.agents.target_psyche_profiler import TargetPsycheProfiler
from agent_core.domain.post_units import (
    MediaVisualLabel,
    build_post_units,
    extract_hashtags,
    extract_mentions,
    render_post_cards,
    sampling_window_for,
    split_hashtags,
)
from agent_core.scraper.instagram_ghost import InstagramGhostScraper, InstagramPost, InstagramProfile
from agent_core.services.platform_registry import ig_target_profile_update
from agent_core.services.vision_analyzer import VisionAnalyzer, VisualEvidence, map_media_labels


def _profile():
    return InstagramProfile(
        username="ornek",
        biography="Kategori: Oyuncu",
        is_private=False,
        post_count=439,
        posts=[
            InstagramPost(
                shortcode="PIN1", display_url="https://cdn.test/pin.jpg",
                caption="2019 ödül gecesi @festival #ödül #Keşfet",
                taken_at=datetime(2019, 3, 1, tzinfo=timezone.utc),
                like_count=9000, comment_count=300, is_pinned=True,
            ),
            InstagramPost(
                shortcode="P2", display_url="https://cdn.test/p2.jpg",
                caption="Setten bir kare 🎬 @yonetmen.x #dizi #fyp #kamerarkasi",
                taken_at=datetime(2026, 11, 20, 21, 0, tzinfo=timezone.utc),
                like_count=1200, comment_count=40, tagged_users=["yonetmen.x", "partner_y"],
            ),
            InstagramPost(shortcode="P3", display_url="https://cdn.test/p3.jpg"),
        ],
    )


def test_hashtag_split_and_mentions():
    tags = extract_hashtags("Gün batımı #Keşfet #istanbul #FYP #kesfetteyiz #sahne, #reels!")
    assert tags == ["Keşfet", "istanbul", "FYP", "kesfetteyiz", "sahne", "reels"]
    reach, topic = split_hashtags(tags)
    assert reach == ["Keşfet", "FYP", "kesfetteyiz", "reels"]
    assert topic == ["istanbul", "sahne"]
    assert extract_mentions("teşekkürler @yonetmen.x ve @ekip_1. mail: a@b.com") == ["yonetmen.x", "ekip_1"]


def test_ig_payload_builds_index_aligned_post_cards():
    payload = ig_target_profile_update(_profile())
    assert payload["post_ids"] == ["PIN1", "P2", "P3"]
    assert payload["posts_pinned"] == [True, None, None]  # bilinmiyor ≠ False
    assert payload["total_posts_declared"] == 439
    assert set(payload["posts_meta"][0]) == {"like_count", "comment_count"}  # [025] kilidi

    units = build_post_units(payload)
    assert [u.post_id for u in units] == ["PIN1", "P2", "P3"]
    pin, setp, empty = units
    assert pin.is_pinned is True and setp.is_pinned is None
    assert pin.reach_hashtags == ["Keşfet"] and pin.topic_hashtags == ["ödül"]
    assert setp.reach_hashtags == ["fyp"] and setp.topic_hashtags == ["dizi", "kamerarkasi"]
    assert setp.mentions == ["yonetmen.x"]
    assert setp.tagged_users == ["yonetmen.x", "partner_y"]
    assert setp.media_ids == ["P2#m0"] and setp.media_urls == ["https://cdn.test/p2.jpg"]
    assert setp.engagement == 1240
    assert empty.text == "" and empty.like_count is None and empty.engagement is None


def test_sampling_window_flags_low_power_and_pinned_outlier():
    payload = ig_target_profile_update(_profile())
    window = sampling_window_for(build_post_units(payload), payload["total_posts_declared"])
    assert window.posts_captured == 3
    assert window.coverage_ratio == pytest.approx(3 / 439, abs=1e-6)
    assert window.has_pinned_outlier is True
    assert window.is_low_power() is True


def test_search_snippets_never_become_post_cards():
    units = build_post_units({
        "posts": ["gerçek gönderi", "arama sonucu"],
        "post_evidence_types": ["platform_post", "search_snippet"],
    })
    assert [u.text for u in units] == ["gerçek gönderi"]


def test_scraper_reads_pinned_and_tagged_users_without_inventing():
    raw = {"items": [
        {"shortcode": "A", "display_url": "https://x.test/a.jpg", "pinned_for_users": [{"id": "1"}],
         "edge_media_to_tagged_user": {"edges": [{"node": {"user": {"username": "dost"}}}]},
         "video_view_count": 77},
        {"shortcode": "B", "display_url": "https://x.test/b.jpg", "timeline_pinned_user_ids": []},
        {"shortcode": "C", "display_url": "https://x.test/c.jpg"},
    ]}
    by_code = {n["shortcode"]: n for n in InstagramGhostScraper._collect_structured_posts(raw)}
    assert by_code["A"]["is_pinned"] is True
    assert by_code["A"]["tagged_users"] == ["dost"]
    assert by_code["A"]["view_count"] == 77
    assert by_code["B"]["is_pinned"] is False  # alan var, boş → ölçülmüş "hayır"
    assert by_code["C"]["is_pinned"] is None   # alan yok → bilinmiyor
    InstagramPost(**by_code["A"])  # şema extra="forbid" ile uyumlu


def test_map_media_labels_binds_each_image_to_its_post_and_fails_closed():
    records = [
        {"source_url": "https://cdn.test/pin.jpg", "sha256": "aa"},
        {"source_url": "https://cdn.test/p2.jpg", "sha256": "bb"},
        {"source_url": "https://cdn.test/p3.jpg", "sha256": "cc"},
    ]
    index = {
        "https://cdn.test/pin.jpg": {"media_id": "PIN1#m0", "post_id": "PIN1"},
        "https://cdn.test/p2.jpg": {"media_id": "P2#m0", "post_id": "P2"},
    }
    per_image = [
        {"image": 2, "visual_category": "set", "cues": ["kamera", "ışık standı"]},
        {"image": 1, "visual_category": "EDITORIAL", "cues": ["stüdyo"]},
        {"image": 2, "visual_category": "personal"},          # yinelenen sıra yok sayılır
        {"image": 3, "visual_category": "selfie-ish"},        # sözlük dışı → unknown
        {"image": 9, "visual_category": "portrait"},          # olmayan görsel
    ]
    labels = map_media_labels(records, per_image, index)
    assert [(lab["media_id"], lab["post_id"], lab["visual_category"]) for lab in labels] == [
        ("PIN1#m0", "PIN1", "editorial"),
        ("P2#m0", "P2", "set"),
        ("img_cc", None, "unknown"),
    ]
    assert labels[1]["cues"] == ["kamera", "ışık standı"]
    assert labels[2]["cues"] == []
    assert all(lab["epistemic_type"] == "inference" for lab in labels)


@pytest.mark.asyncio
async def test_analyze_images_emits_per_media_labels(monkeypatch):
    async def _fake(self, url, client=None):
        return {"source_url": url, "status": "downloaded", "reason": "", "sha256": url[-6:-4],
                "mime": "image/jpeg", "bytes": 3, "b64": "QUJD"}

    monkeypatch.setattr(VisionAnalyzer, "_download_image_record", _fake)

    class _GW:
        async def query_json_chain(self, prompt, schema, **kwargs):
            assert "per_image" in prompt and "editorial" in prompt
            return VisualEvidence(
                detected_objects=["kamera"], visual_evidence_summary="set ortamı",
                per_image=[{"image": 1, "visual_category": "set", "cues": ["kamera"]}],
            )

    res = await VisionAnalyzer(_GW()).analyze_images(
        ["https://cdn.test/p2.jpg"],
        media_index={"https://cdn.test/p2.jpg": {"media_id": "P2#m0", "post_id": "P2"}},
    )
    assert res.media_labels[0]["media_id"] == "P2#m0"
    assert res.media_labels[0]["visual_category"] == "set"


def test_profiler_prompt_uses_post_cards_with_visual_labels():
    payload = ig_target_profile_update(_profile())
    visual = {"media_labels": [
        MediaVisualLabel(media_id="P2#m0", post_id="P2", visual_category="set", cues=["kamera"]).model_dump(),
    ]}
    _, posts_text, *_ = TargetPsycheProfiler._extract_target_context(
        {"target_profile": payload, "visual_evidence": visual}
    )
    assert "GÖNDERİ KARTLARI" in posts_text
    assert "[gönderi PIN1] · SABİTLENMİŞ" in posts_text
    assert "erişim etiketleri (algoritma, içerik DEĞİL): #fyp" in posts_text
    assert "görsel P2#m0: set [yorum] (kamera)" in posts_text


def test_profiler_falls_back_to_corpus_when_cards_carry_nothing():
    _, posts_text, *_ = TargetPsycheProfiler._extract_target_context(
        {"target_profile": {"posts": ["", ""], "images": ["https://cdn.test/a.jpg", "https://cdn.test/b.jpg"]}}
    )
    assert posts_text == "Gönderi metni bulunamadı."


def test_render_post_cards_keeps_unknowns_explicit():
    text = render_post_cards(build_post_units({"posts": ["merhaba"]}))
    assert "tarih yok" in text and "beğeni" not in text
