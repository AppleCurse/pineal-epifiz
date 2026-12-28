"""[GENESIS G1] Epistemik sızıntı kapatma — WIP'te dokunulup özgün test kilitlenmemiş 5 modül.

Bu dosya, 86a1001 WIP commit'inde değişen ama özgün birim testi eklenmemiş
G1 modüllerinin davranışını kilitler:

    1. timing_forensics._circular_mean_hour — gece yarısı (23+1) dairesel kayma
    2. graph_builder._host_of — iç motor referansı sahte "alan adı" sayılmaz
    3. dark_triad._real_number + non_diagnostic_notice — klinik teşhis iddiası yok
    4. quote_guard — LLM görsel çıktısı ham kaynak korpusa dahil edilmez
    5. theme_cluster — n==1 ne tekrar ne anomali + Türkçe İ/I katlaması

Bu testler yeni G1 özelliği eklemez; WIP'in yarım kalan test kapsamını
kapatır ve fazı mühürler.
"""

from __future__ import annotations

import math
import pytest

from agent_core.psychology.dark_triad import (
    DarkTriadAnalyzer,
    _real_number,
)
from agent_core.services.graph_builder import _host_of
from agent_core.services.theme_cluster import cluster_texts
from agent_core.services.timing_forensics import _circular_mean_hour
from agent_core.services.quote_guard import guard_report


# --- 1 · timing_forensics: dairesel saat ortalaması ------------------------


def test_circular_mean_midnight_not_broken() -> None:
    """23:00 ve 01:00 ortalaması 00:00 (gece yarısı) olmalı; 12:00 değil."""
    # 24.0 == 0.0 (gece yarısı, 24 saatlik çevrede aynı açı); mod-24 ile karşılaştır\nassert (_circular_mean_hour([23, 1]) % 24.0) == pytest.approx(0.0, abs=0.01)


def test_circular_mean_evening() -> None:
    assert _circular_mean_hour([21, 23, 22]) == pytest.approx(22.0, abs=0.01)


def test_circular_mean_workday() -> None:
    assert _circular_mean_hour([9, 10, 11]) == pytest.approx(10.0, abs=0.01)


def test_circular_mean_uniform_falls_back_to_median() -> None:
    """Tam simetrik (sin/cos toplamı ~0) → sıralı medyan'a düşer, çökmez."""
    # 0,6,12,18 saatleri birim vektör toplamı sıfıra yakındır
    result = _circular_mean_hour([0, 6, 12, 18])
    assert 0.0 <= result < 24.0


# --- 2 · graph_builder: iç referans alan adı uydurması ---------------------


def test_internal_ref_prefixes_are_not_hosts() -> None:
    for ref in (
        "post:platform:2026-01-01T00:00:00",
        "void:interest",
        "corpus_tokens:abc",
        "gravity:well",
        "strata:fossil",
        "seismos:event",
        "pulse:rhythm",
        "key:synthesized",
        "frequency:day",
        "frame:media.frame_1",
        "wave_2",
        "post_0001",
        "fr_abc",
        "ev_123",
    ):
        assert _host_of(ref) == "", ref


def test_real_host_still_resolved() -> None:
    assert _host_of("https://www.instagram.com/p/xyz") == "instagram.com"
    assert _host_of("instagram.com") == "instagram.com"


def test_engine_scheme_key_not_a_host() -> None:
    """`motor:anahtar` şeması (iki parça, iki nokta, nokta yok) alan adı değil."""
    assert _host_of("seismos:event") == ""
    assert _host_of("frame:media.frame_3") == ""


# --- 3 · dark_triad: klinik teşhis iddiası taşımaz -------------------------


def test_real_number_rejects_bool() -> None:
    """bool, int alt-sınıfıdır; _real_number True/False'u sayı olarak kabul etmez."""
    assert _real_number(True) is None
    assert _real_number(False) is None


def test_real_number_accepts_numbers() -> None:
    assert _real_number(0.5) == 0.5
    assert _real_number(1) == 1.0
    assert _real_number(3.2) == 3.2


def test_real_number_rejects_non_numbers() -> None:
    assert _real_number(None) is None
    assert _real_number("0.5") is None
    assert _real_number([0.5]) is None


def test_profile_carries_non_diagnostic_notice() -> None:
    """Profil her zaman non-diagnostic uyarısını taşır (teşhis iddiası yok)."""
    profile = DarkTriadAnalyzer().analyze({"posts": ["korktum"], "bio": ""})
    assert profile.non_diagnostic_notice
    assert "Klinik" in profile.non_diagnostic_notice or "teşhis" in profile.non_diagnostic_notice


def test_no_evidence_scores_are_zero() -> None:
    """Kanıt yoksa skorlar 0; exploitability 0; measured False."""
    profile = DarkTriadAnalyzer().analyze({"posts": [], "bio": ""})
    assert profile.trait_scores_measured is False
    assert profile.exploitability == 0.0
    assert profile.narcissism == 0.0 and profile.machiavellianism == 0.0 and profile.psychopathy == 0.0


# --- 4 · quote_guard: LLM görsel çıktısı kaynak korpusa girmez -------------


def test_llm_visual_outputs_not_in_source_corpus() -> None:
    """[GENESIS G1.1] detected_objects / aesthetic_style / visual_evidence_summary
    LLM çıktısıdır; ikinci bir LLM'in "birebir alıntı" kanıtı olamaz.
    Sadece frames[].caption (gerçek kullanıcı metni) korpusa girer.

    Davranış testi: LLM'in ürettiği bir alıntı (sahte_llm_nesnesi), korpusa
    dahil edilmediği için QuoteGuard tarafından "uydurma alıntı" sayılıp
    DÜŞÜRÜLMELİ; gerçek caption (gerçek kare altyazısı) ise KALMALI."""
    # LLM görsel çıktısını kanıt gibi sunan rapor
    report = {
        "reality_findings": [
            {"topic": "tema", "evidence_quotes": ["sahte_llm_nesnesi"]},
            {"topic": "tema2", "evidence_quotes": ["gerçek kare altyazısı"]},
        ],
        "contradictions": [],
        "unverified_quotes": [],
    }
    input_data = {
        "target_profile": {"bio": "gerçek bio", "posts": ["gerçek gönderi"]},
        "visual_evidence": {
            "detected_objects": ["sahte_llm_nesnesi"],
            "aesthetic_style": "sahte_llm_stil",
            "visual_evidence_summary": "sahte_llm_ozet",
            "frames": [
                {"caption": "gerçek kare altyazısı", "detected_objects": ["llm1"], "environment_and_places": ["llm2"]}
            ],
        },
    }
    guarded, stats = guard_report(report, input_data)
    # LLM uydurma alıntı DÜŞÜLDÜ (kaynak korpusa giremedi):
    assert stats["dropped_fake_quote"] >= 1, (
        "LLM görsel çıktısı (detected_objects) kaynak korpusa girdi — G1.1 ihlali"
    )
    # Gerçek kullanıcı caption'ı kanıtlı alıntı olarak KORUNDU:
    kept = guarded.get("reality_findings", [])
    kept_quotes = [q for f in kept for q in f.get("evidence_quotes", [])]
    assert any("gerçek kare altyazısı" in q for q in kept_quotes), kept_quotes


# --- 5 · theme_cluster: n==1 ve Türkçe katlama ------------------------------


def test_single_text_is_neither_repetition_nor_anomaly() -> None:
    """[GENESIS G1.3] Tek metin ne "tekrar"dır ne de "izole anomali"dir."""
    result = cluster_texts(["tek bir metin"])
    assert result["n_texts"] == 1
    assert result["anomaly_indices"] == []
    assert result["isolated_anomaly_count"] == 0
    assert result["repetition_score"] == 0.0


def test_two_identical_texts_are_repetition() -> None:
    result = cluster_texts(["ayni konu", "ayni konu"])
    assert result["anomaly_indices"] == []
    assert result["repetition_score"] > 0.0


def test_turkish_uppercase_i_fold() -> None:
    """İ ve I Türkçe fold'u: "İ" -> "i", "I" -> "ı"."""
    upper = cluster_texts(["SEVGİLİ", "sevgili"])
    lower = cluster_texts(["sevgili", "sevgili"])
    # Aynı kümeye düşmeli (Türkçe katlaması sayesinde)
    assert upper["n_themes"] == lower["n_themes"] == 1
    assert upper["repetition_score"] == lower["repetition_score"]
