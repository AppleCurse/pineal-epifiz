"""One-shot, task-originated authorization for cross-platform research.

A grant is bound to the exact target URL and room operator, expires quickly,
and is consumed by at most one subsequent mission. Public-web-search approvals
are executed immediately and never create a reusable room-wide grant.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

AUTHORIZATION_TTL_SECONDS = 300
CROSS_PLATFORM_ALTERNATIVE = "cross_platform"
ALTERNATIVE_AUTHORIZATION_OPTIONS: tuple[str, ...] = ("public_web_search", "cross_platform")


def room_operator_id(room: dict[str, Any], principal_getter: Any = None) -> str:
    """Resolve the room's operator identity (falls back to 'anonymous' only when auth is disabled)."""
    principal = principal_getter() if callable(principal_getter) else None
    return str(room.get("_owner") or principal or "anonymous")


def offer_alternative_authorization(
    room: dict[str, Any],
    *,
    url: str | None,
    task_id: str | None,
    reason: str,
    principal_getter: Any = None,
    broadcast_log: Any = None,
    client_id: str | None = None,
) -> bool:
    """Attach a target- and operator-bound approval offer to the room without granting access."""
    target = (url or "").strip()
    if not target:
        return False
    room["pending_alternative_authorization"] = {
        "url": target,
        "task_id": task_id,
        "operator_id": room_operator_id(room, principal_getter),
        "reason": reason,
        "requested_at": datetime.now(timezone.utc).isoformat(),
        "alternatives": list(ALTERNATIVE_AUTHORIZATION_OPTIONS),
    }
    if callable(broadcast_log) and client_id:
        broadcast_log(
            client_id,
            "INFO",
            "ONAY TEKLİFİ: açık web araştırması veya çapraz platform taraması için "
            "operatör onayı bekleniyor (POST /api/scraper/authorize-alternative).",
        )
    return True


def _now(value: datetime | None = None) -> datetime:
    current = value or datetime.now(timezone.utc)
    if current.tzinfo is None:
        return current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc)


def _expires_at(record: dict[str, Any]) -> datetime | None:
    raw = record.get("expires_at")
    if not isinstance(raw, str) or not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return _now(parsed)


def pending_authorization_is_fresh(
    pending: dict[str, Any], now: datetime | None = None
) -> bool:
    """Reject stale or malformed approval prompts (same five-minute window)."""
    raw = pending.get("requested_at")
    if not isinstance(raw, str) or not raw:
        return False
    try:
        requested = _now(datetime.fromisoformat(raw))
    except ValueError:
        return False
    current = _now(now)
    age = (current - requested).total_seconds()
    return 0 <= age <= AUTHORIZATION_TTL_SECONDS


def _active_records(room: dict[str, Any], now: datetime) -> list[dict[str, Any]]:
    records = room.get("authorized_alternatives")
    if not isinstance(records, list):
        room.pop("authorized_alternatives", None)
        return []
    active = [
        item for item in records
        if isinstance(item, dict)
        and (_expires_at(item) is not None)
        and (_expires_at(item) > now)
    ]
    if active:
        room["authorized_alternatives"] = active
    else:
        room.pop("authorized_alternatives", None)
    return active


def grant_room_authorization(
    room: dict[str, Any],
    *,
    alternative: str,
    url: str,
    operator_id: str,
    source_task_id: str | None,
    now: datetime | None = None,
) -> bool:
    """Promote the matching pending approval into a short-lived one-shot grant."""
    pending = room.get("pending_alternative_authorization")
    target = (url or "").strip()
    operator = (operator_id or "").strip()
    if (
        alternative != CROSS_PLATFORM_ALTERNATIVE
        or not isinstance(pending, dict)
        or not target
        or pending.get("url") != target
        or not operator
        or not (pending.get("task_id") or source_task_id)
        or not pending_authorization_is_fresh(pending, now)
        or str(pending.get("operator_id") or operator) != operator
        or alternative not in (pending.get("alternatives") or [])
    ):
        return False

    issued = _now(now)
    expires = issued + timedelta(seconds=AUTHORIZATION_TTL_SECONDS)
    record = {
        "alternative": alternative,
        "url": target,
        "operator_id": operator,
        "source_task_id": pending.get("task_id") or source_task_id,
        "granted_at": issued.isoformat(),
        "expires_at": expires.isoformat(),
    }
    records = _active_records(room, issued)
    records.append(record)
    room["authorized_alternatives"] = records
    room.pop("pending_alternative_authorization", None)
    return True


def has_room_authorization(
    room: dict[str, Any],
    *,
    alternative: str,
    url: str,
    operator_id: str,
    now: datetime | None = None,
) -> bool:
    """Read-only eligibility check; does not consume the one-shot grant."""
    current = _now(now)
    target = (url or "").strip()
    operator = (operator_id or "").strip()
    if not target or not operator:
        return False
    return any(
        item.get("alternative") == alternative
        and item.get("url") == target
        and item.get("operator_id") == operator
        for item in _active_records(room, current)
    )


def consume_room_authorization(
    room: dict[str, Any],
    *,
    alternative: str,
    url: str,
    operator_id: str,
    task_id: str | None,
    now: datetime | None = None,
) -> bool:
    """Consume exactly one unexpired grant matching target and operator."""
    current = _now(now)
    target = (url or "").strip()
    operator = (operator_id or "").strip()
    records = _active_records(room, current)
    if not target or not operator:
        return False

    for index, item in enumerate(records):
        if (
            item.get("alternative") == alternative
            and item.get("url") == target
            and item.get("operator_id") == operator
        ):
            records.pop(index)
            if records:
                room["authorized_alternatives"] = records
            else:
                room.pop("authorized_alternatives", None)
            audit = room.setdefault("_consumed_alternative_authorizations", [])
            if isinstance(audit, list):
                audit.append({
                    "alternative": alternative,
                    "url": target,
                    "operator_id": operator,
                    "source_task_id": item.get("source_task_id"),
                    "consumed_by_task_id": task_id,
                    "consumed_at": current.isoformat(),
                })
                del audit[:-50]
            return True
    return False
