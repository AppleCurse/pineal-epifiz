"""[P1 · PR #205] PostUnit kartları — PR #204 omurgası (`services.post_units`) üzerinde.

PR #205'in PostUnit katkıları bu modüle taşındı; bu dosya onları kilitler:

* kazıyıcının açık sabitleme bayrağı (``posts_pinned``) kartlara ve örneklem
  penceresine ulaşır; bilinmiyor (None) "hayır" sayılmaz;
* etiketlenen hesaplar ve video izlenmesi kartta durur; bilinmeyen sayaç
  ``None`` kalır, etkileşim uydurulmaz;
* arama sonucu (``search_snippet``) asla gönderi kartı / örneklem olmaz;
* görsel rol bir YORUMDUR: sözlük dışı rol, olmayan kare ve yinelenen sıra
  fail-closed elenir; URL'li kare sıra yedeğiyle yanlış karta bağlanmaz.
"""
from datetime import datetime, timezone

import pytest

from agent_core.agents.target_psyche_profiler import TargetPsycheProfiler
from agent_core.scraper.instagram_ghost import InstagramGhostScraper, InstagramPost, InstagramProfile
from agent_core.services.platform_registry import ig_target_profile_update
from agent_core.services.post_units import (
    attach_visual_to_post_units,
    build_post_units,
    build_sampling_window,
    render_post_units_for_prompt,
    split_caption_and_hashtags,
)
from agent_core.services.vision_analyzer import VisionAnalyzer, VisualEvidence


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
                view_count=5000,
            ),
            InstagramPost(shortcode="P3", display_url="https://cdn.test/p3.jpg"),
        ],
    )


def test_reach_hashtags_fold_case_and_turkish():
    clean, topic, reach, mentions = split_caption_and_hashtags(
        "Gün batımı #Keşfet #istanbul #FYP #kesfetteyiz #sahne #reels @yonetmen.x"
    )
    assert [t.casefold() for t in reach] == ["keşfet", "fyp", "kesfetteyiz", "reels"]
    assert topic == ["istanbul", "sahne"]
    assert mentions == ["yonetmen.x"]
    assert "#Keşfet" not in clean and "#istanbul" in clean


def test_ig_payload_builds_index_aligned_post_cards():
    payload = ig_target_profile_update(_profile())
    assert payload["post_ids"] == ["PIN1", "P2", "P3"]
    assert payload["posts_pinned"] == [True, None, None]  # bilinmiyor ≠ False
    assert payload["total_posts_declared"] == 439
    assert set(payload["posts_meta"][0]) == {"like_count", "comment_count"}  # [025] kilidi

    pin, setp, empty = build_post_units(payload)
    assert [pin.post_id, setp.post_id, empty.post_id] == ["PIN1", "P2", "P3"]
    assert pin.is_pinned is True and setp.is_pinned is False
    assert setp.content_hashtags == ["dizi", "kamerarkasi"] and setp.reach_hashtags == ["fyp"]
    assert setp.mentions == ["yonetmen.x"]
    assert setp.tagged_users == ["yonetmen.x", "partner_y"]
    assert setp.view_count == 5000 and setp.engagement == 1240
    assert setp.media_urls == ["https://cdn.test/p2.jpg"]
    assert empty.caption_clean == "" and empty.like_count is None and empty.engagement is None
    assert payload["post_units"][1]["tagged_users"] == ["yonetmen.x", "partner_y"]


def test_explicit_scraper_pin_reaches_sampling_window():
    window = build_sampling_window(ig_target_profile_update(_profile()))
    assert window.posts_captured == 3
    assert window.coverage_ratio == pytest.approx(3 / 439, abs=1e-4)
    assert window.has_pinned_outlier is True and window.pinned_count == 1
    assert window.low_power is True and window.is_low_power() is True


def test_search_snippets_never_become_post_cards_or_sample():
    tp = {
        "posts": ["gerçek gönderi", "arama sonucu"],
        "post_evidence_types": ["platform_post", "search_snippet"],
        "post_count": 10,
    }
    units = build_post_units(tp)
    assert [u.caption_clean for u in units] == ["gerçek gönderi"]
    assert build_sampling_window(tp).posts_captured == 1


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


def test_url_bound_visual_never_falls_back_to_wrong_card_by_index():
    units = build_post_units({
        "posts": ["a", "b"], "images": ["https://cdn.test/a.jpg", "https://cdn.test/b.jpg"],
    })
    out = attach_visual_to_post_units(units, {"post_visual_items": [
        # İndirme sırası 0 ama URL hiçbir karta ait değil → hiçbir karta bağlanmaz.
        {"image_index": 0, "source_url": "https://cdn.test/zzz.jpg", "visual_role": "set"},
    ]})
    assert [u.visual_role for u in out] == ["unknown", "unknown"]


@pytest.mark.asyncio
async def test_vision_items_fail_closed(monkeypatch):
    async def _fake(self, url, client=None):
        return {"source_url": url, "status": "downloaded", "reason": "", "sha256": url[-6:-4],
                "mime": "image/jpeg", "bytes": 3, "b64": "QUJD"}

    monkeypatch.setattr(VisionAnalyzer, "_download_image_record", _fake)

    class _GW:
        async def query_json_chain(self, prompt, schema, **kwargs):
            return VisualEvidence(
                detected_objects=["kamera"], visual_evidence_summary="set ortamı",
                post_visual_items=[
                    {"image_index": 1, "visual_role": "SET", "summary": "kamera arkası"},
                    {"image_index": 1, "visual_role": "personal"},      # yinelenen sıra
                    {"image_index": 0, "visual_role": "selfie-ish"},    # sözlük dışı
                    {"image_index": 9, "visual_role": "portrait"},      # olmayan kare
                ],
            )

    res = await VisionAnalyzer(_GW()).analyze_images(["https://cdn.test/p1.jpg", "https://cdn.test/p2.jpg"])
    items = res.post_visual_items
    assert [(i["image_index"], i["source_url"], i["visual_role"]) for i in items] == [
        (1, "https://cdn.test/p2.jpg", "set"),
        (0, "https://cdn.test/p1.jpg", "unknown"),
    ]
    assert all(i["epistemic_type"] == "inference" for i in items)


def test_profiler_prompt_uses_post_cards_with_visual_roles_as_interpretation():
    payload = ig_target_profile_update(_profile())
    visual = {"post_visual_items": [
        {"image_index": 1, "source_url": "https://cdn.test/p2.jpg", "visual_role": "set", "summary": "kamera"},
    ]}
    _, posts_text, *_ = TargetPsycheProfiler._extract_target_context(
        {"target_profile": payload, "visual_evidence": visual}
    )
    assert "[ÖRNEKLEM PENCERESİ:" in posts_text and "DÜŞÜK ÖRNEKLEM GÜCÜ" in posts_text
    assert "PIN1 |" in posts_text and "SABİTLENMİŞ" in posts_text
    assert "görsel_rol=set [yorum]" in posts_text
    assert "etiketlenen=@yonetmen.x,@partner_y" in posts_text and "izlenme=5000" in posts_text


def test_profiler_falls_back_to_corpus_when_cards_carry_nothing():
    _, posts_text, *_ = TargetPsycheProfiler._extract_target_context(
        {"target_profile": {"posts": ["", ""], "images": ["https://cdn.test/a.jpg", "https://cdn.test/b.jpg"]}}
    )
    assert posts_text == "Gönderi metni bulunamadı."


def test_render_keeps_unknowns_explicit():
    text = render_post_units_for_prompt(build_post_units({"posts": ["merhaba"]}))
    assert "tarihsiz" in text and "beğeni" not in text and "izlenme" not in text
