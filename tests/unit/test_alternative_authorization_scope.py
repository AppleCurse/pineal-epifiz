from datetime import datetime, timedelta, timezone

from backend.services.alternative_authorization import (
    AUTHORIZATION_TTL_SECONDS,
    consume_room_authorization,
    pending_authorization_is_fresh,
    grant_room_authorization,
    has_room_authorization,
)


def _room(now=None):
    issued = now or datetime.now(timezone.utc)
    return {
        "_owner": "operator-A",
        "pending_alternative_authorization": {
            "url": "https://x.com/example-user",
            "task_id": "origin-task-001",
            "operator_id": "operator-A",
            "requested_at": issued.isoformat(),
            "alternatives": ["public_web_search", "cross_platform"],
        },
    }


def test_grant_is_bound_to_exact_target_and_originating_task():
    now = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
    room = _room(now)

    assert grant_room_authorization(
        room,
        alternative="cross_platform",
        url="https://x.com/example-user",
        operator_id="operator-A",
        source_task_id="origin-task-001",
        now=now,
    )
    grant = room["authorized_alternatives"][0]
    assert grant["source_task_id"] == "origin-task-001"
    assert grant["operator_id"] == "operator-A"
    assert grant["url"] == "https://x.com/example-user"
    assert grant["expires_at"] == (now + timedelta(seconds=AUTHORIZATION_TTL_SECONDS)).isoformat()
    assert "pending_alternative_authorization" not in room


def test_grant_cannot_be_issued_for_another_url_or_operator():
    now = datetime.now(timezone.utc)
    room = _room(now)
    assert not grant_room_authorization(
        room,
        alternative="cross_platform",
        url="https://x.com/different-user",
        operator_id="operator-A",
        source_task_id="origin-task-001",
    )
    assert not grant_room_authorization(
        room,
        alternative="cross_platform",
        url="https://x.com/example-user",
        operator_id="operator-B",
        source_task_id="origin-task-001",
    )
    assert "authorized_alternatives" not in room


def test_grant_is_visible_only_to_same_url_and_same_operator():
    now = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
    room = _room(now)
    assert grant_room_authorization(
        room,
        alternative="cross_platform",
        url="https://x.com/example-user",
        operator_id="operator-A",
        source_task_id="origin-task-001",
        now=now,
    )
    assert has_room_authorization(
        room,
        alternative="cross_platform",
        url="https://x.com/example-user",
        operator_id="operator-A",
        now=now + timedelta(seconds=1),
    )
    assert not has_room_authorization(
        room,
        alternative="cross_platform",
        url="https://x.com/another-user",
        operator_id="operator-A",
        now=now + timedelta(seconds=1),
    )
    assert not has_room_authorization(
        room,
        alternative="cross_platform",
        url="https://x.com/example-user",
        operator_id="operator-B",
        now=now + timedelta(seconds=1),
    )


def test_grant_is_consumed_once_and_records_the_retry_task():
    now = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
    room = _room(now)
    assert grant_room_authorization(
        room,
        alternative="cross_platform",
        url="https://x.com/example-user",
        operator_id="operator-A",
        source_task_id="origin-task-001",
        now=now,
    )

    assert consume_room_authorization(
        room,
        alternative="cross_platform",
        url="https://x.com/example-user",
        operator_id="operator-A",
        task_id="retry-task-002",
        now=now + timedelta(seconds=1),
    )
    assert not consume_room_authorization(
        room,
        alternative="cross_platform",
        url="https://x.com/example-user",
        operator_id="operator-A",
        task_id="retry-task-003",
        now=now + timedelta(seconds=2),
    )
    assert "authorized_alternatives" not in room
    audit = room["_consumed_alternative_authorizations"]
    assert audit[-1]["source_task_id"] == "origin-task-001"
    assert audit[-1]["consumed_by_task_id"] == "retry-task-002"


def test_grant_expires_and_is_not_consumable():
    now = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
    room = _room(now)
    assert grant_room_authorization(
        room,
        alternative="cross_platform",
        url="https://x.com/example-user",
        operator_id="operator-A",
        source_task_id="origin-task-001",
        now=now,
    )
    later = now + timedelta(seconds=AUTHORIZATION_TTL_SECONDS + 1)
    assert not consume_room_authorization(
        room,
        alternative="cross_platform",
        url="https://x.com/example-user",
        operator_id="operator-A",
        task_id="late-task",
        now=later,
    )
    assert "authorized_alternatives" not in room


def test_public_web_search_is_not_a_reusable_cross_platform_grant():
    now = datetime.now(timezone.utc)
    room = _room(now)
    assert not grant_room_authorization(
        room,
        alternative="public_web_search",
        url="https://x.com/example-user",
        operator_id="operator-A",
        source_task_id="origin-task-001",
    )
    assert "authorized_alternatives" not in room



def test_pending_approval_expires_after_five_minutes():
    now = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
    pending = {"requested_at": now.isoformat()}
    assert pending_authorization_is_fresh(pending, now + timedelta(seconds=AUTHORIZATION_TTL_SECONDS))
    assert not pending_authorization_is_fresh(pending, now + timedelta(seconds=AUTHORIZATION_TTL_SECONDS + 1))
    assert not pending_authorization_is_fresh({"requested_at": "not-a-date"}, now)
    assert not pending_authorization_is_fresh({}, now)
