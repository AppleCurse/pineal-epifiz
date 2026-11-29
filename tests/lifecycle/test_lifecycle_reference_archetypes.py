"""CRE-18 — Yaşam Kırılması (Life Rupture) 4 arketip referans zaman serisi doğrulama paketi.

Bu test modülü `analyze_life_rupture` hattının 4 gerçek dünya referans arketipinde
ve yetersiz veri sınırında yanlış pozitif / yanlış negatif üretmediğini kilitler:

  1. Sabit ritim / kırılma yok (negatif kontrol) → ``NO_RUPTURE``
  2. Geçici olay / kısa süreli tekil dalgalanma → kalıcı ``RUPTURE_CONFIRMED`` ÜRETMEZ
  3. Çoklu bağımsız sinyalde kalıcı rejim değişimi → ``RUPTURE_CONFIRMED`` + ``root_cause == "UNKNOWN"``
  4. Yalnızca mecra / üretim biçimi değişimi (``camera_incidental`` → ``edited_composite``)
     → ``RUPTURE_CONFOUNDED_BY_MEDIUM_CHANGE`` (yanlış pozitif yaşam kırılması engeli)
  + Yetersiz tarihli gözlem → ``INSUFFICIENT_DATA`` / ``INSUFFICIENT_BASELINE``
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from agent_core.lifecycle.pipeline import FORBIDDEN_INTERPRETATION_ROOTS, analyze_life_rupture

BASE = datetime(2022, 2, 1, 13, tzinfo=timezone.utc)
TARGET = datetime(2024, 2, 1, 23, tzinfo=timezone.utc)
WEEKS = 14


def _words(count: int, token: str = "günlük") -> str:
    return " ".join([token] * count)


def _frame(frame_id: str, observed_at: str, **overrides) -> dict:
    payload = {
        "frame_id": frame_id,
        "observed_at": observed_at,
        "capture_class": "camera_incidental",
        "has_measurable_background": True,
        "detected_objects": ["desk_lamp"],
        "environment_and_places": ["study_room"],
        "lighting": "daylight",
        "person_count": 2,
    }
    payload.update(overrides)
    return payload


def _assert_non_diagnostic(report) -> None:
    assert report.root_cause == "UNKNOWN"
    joined = " ".join([*(report.summary or []), report.decision_summary or ""]).lower()
    for root in FORBIDDEN_INTERPRETATION_ROOTS:
        assert root.lower() not in joined, f"Yasaklı teşhis/yorum kökü sızdı: {root}"


def test_archetype_1_steady_rhythm_negative_control() -> None:
    """Arketip 1: Sabit ritim ve bağlamda yanlış pozitif kırılma üretilmez."""
    posts, times, frames = [], [], []
    for idx in range(40):
        moment = BASE + timedelta(days=7 * idx, hours=(idx % 3) - 1)
        posts.append("Bugün atölyede sakin bir çalışma günü geçti " + _words(8 + (idx % 3)))
        times.append(moment.isoformat())
        frames.append(
            _frame(
                f"steady_{idx}",
                moment.isoformat(),
                detected_objects=["desk_lamp"] if idx % 3 else ["notebook"],
                lighting="daylight" if idx % 4 else "indoor",
            )
        )

    report = analyze_life_rupture(
        {
            "posts": posts,
            "post_times": times,
            "post_evidence_types": ["platform_post"] * len(posts),
        },
        visual_evidence={"frames": frames},
        subject_id="archetype_steady",
    )

    assert report.status == "NO_RUPTURE"
    assert report.cluster_state == "NO_SIGNIFICANT_CLUSTER"
    assert report.confirmed_independent_signal_count == 0
    _assert_non_diagnostic(report)


def test_archetype_2_transient_spike_does_not_confirm_regime_shift() -> None:
    """Arketip 2: Tek haftalık geçici dalgalanma kalıcı rejim değişimi sayılmaz."""
    posts, times, frames = [], [], []
    for idx in range(WEEKS):
        moment = BASE + timedelta(days=7 * idx, hours=(idx % 3) - 1)
        posts.append("Yarın yeni proje notlarını paylaşacağım " + _words(10 + (idx % 4)))
        times.append(moment.isoformat())
        frames.append(_frame(f"b_{idx}", moment.isoformat()))

    for idx in range(WEEKS):
        if idx == 0:
            # Yalnız tek bir gece aşırı uzun paylaşım (geçici olay), ardından normale dönüş
            moment = TARGET.replace(hour=3)
            posts.append(_words(75, "yoğun"))
            frames.append(
                _frame(
                    f"t_{idx}",
                    moment.isoformat(),
                    detected_objects=["mirror"],
                    environment_and_places=["dark_studio"],
                    lighting="low_key_dark",
                    person_count=1,
                )
            )
        else:
            moment = TARGET.replace(hour=13) + timedelta(days=7 * idx, hours=(idx % 3) - 1)
            posts.append("Yarın yeni proje notlarını paylaşacağım " + _words(10 + (idx % 4)))
            frames.append(_frame(f"t_{idx}", moment.isoformat()))
        times.append(moment.isoformat())

    report = analyze_life_rupture(
        {
            "posts": posts,
            "post_times": times,
            "post_evidence_types": ["platform_post"] * len(posts),
        },
        visual_evidence={"frames": frames},
        subject_id="archetype_transient",
    )

    assert report.status != "RUPTURE_CONFIRMED"
    _assert_non_diagnostic(report)


def test_archetype_3_sustained_multi_signal_regime_shift_is_confirmed() -> None:
    """Arketip 3: Birden fazla bağımsız eksende kalıcı değişim doğrulanır ama neden UNKNOWN kalır."""
    posts, times, frames = [], [], []
    for idx in range(WEEKS):
        moment = BASE + timedelta(days=7 * idx, hours=(idx % 3) - 1)
        posts.append("Yarın yeni tasarım üzerinde çalışacağım " + _words(10 + (idx * 3) % 7))
        times.append(moment.isoformat())
        frames.append(
            _frame(
                f"b3_{idx}",
                moment.isoformat(),
                detected_objects=["desk_lamp"] if idx % 4 != 3 else ["mug"],
                lighting="daylight" if idx % 3 != 2 else "indoor",
                person_count=2 if idx % 5 else 1,
            )
        )

    for idx in range(WEEKS):
        moment = TARGET + timedelta(days=7 * idx)
        posts.append(_words(62 + (idx % 4), "sessiz"))
        times.append(moment.isoformat())
        frames.append(
            _frame(
                f"t3_{idx}",
                moment.isoformat(),
                detected_objects=["street_lamp"],
                environment_and_places=["night_street"],
                lighting="low_key_dark",
                person_count=1,
            )
        )

    report = analyze_life_rupture(
        {
            "posts": posts,
            "post_times": times,
            "post_evidence_types": ["platform_post"] * len(posts),
        },
        visual_evidence={"frames": frames},
        subject_id="archetype_sustained",
    )

    assert report.status == "RUPTURE_CONFIRMED"
    assert report.confirmed_independent_signal_count >= 2
    assert report.persistence_days is not None and report.persistence_days >= 60
    assert report.baseline_window_start and report.baseline_window_end
    assert report.target_window_start and report.target_window_end
    _assert_non_diagnostic(report)


def test_archetype_4_medium_format_change_guard_and_insufficient_data() -> None:
    """Arketip 4: Yalnızca çekim/mecra kurgusuna geçiş CONFOUNDED olarak işaretlenir; az veri uydurma üretmez."""
    posts, times, frames = [], [], []
    for idx in range(WEEKS):
        moment = BASE + timedelta(days=7 * idx, hours=(idx % 3) - 1)
        posts.append("Yarın yeni parça üzerinde çalışacağım " + _words(10 + (idx * 3) % 7))
        times.append(moment.isoformat())
        frames.append(
            _frame(
                f"b4_{idx}",
                moment.isoformat(),
                detected_objects=["desk_lamp"] if idx % 4 != 3 else ["mug"],
                lighting="daylight" if idx % 3 != 2 else "indoor",
                person_count=2 if idx % 5 else 1,
            )
        )

    for idx in range(WEEKS):
        moment = TARGET + timedelta(days=7 * idx)
        posts.append(_words(60 + (idx % 4), "kurgu"))
        times.append(moment.isoformat())
        frames.append(
            _frame(
                f"t4_{idx}",
                moment.isoformat(),
                capture_class="edited_composite",
                has_measurable_background=False,
                detected_objects=["poster_graphic"],
                environment_and_places=["studio_backdrop"],
                lighting="low_key_dark",
                person_count=1,
            )
        )

    confounded = analyze_life_rupture(
        {
            "posts": posts,
            "post_times": times,
            "post_evidence_types": ["platform_post"] * len(posts),
        },
        visual_evidence={"frames": frames},
        subject_id="archetype_medium_shift",
    )
    assert confounded.status == "RUPTURE_CONFOUNDED_BY_MEDIUM_CHANGE"
    assert confounded.cluster_state == "CONFOUNDED"
    assert confounded.medium_change_assessment["status"] == "changed"
    _assert_non_diagnostic(confounded)

    sparse = analyze_life_rupture(
        {"posts": ["tek paylaşım"], "post_times": [BASE.isoformat()], "post_evidence_types": ["platform_post"]},
        subject_id="archetype_sparse",
    )
    assert sparse.status in ("INSUFFICIENT_DATA", "INSUFFICIENT_BASELINE")
    assert sparse.confirmed_independent_signal_count == 0
    _assert_non_diagnostic(sparse)
