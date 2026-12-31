"""GENESIS G2.2 — Sosyal medya arşiv içe aktarma (Instagram JSON, X/Twitter tweets.js, CSV/JSONL).

Harici ağ çağrısı yapmadan yerel dışa aktarma dosyalarını kanonik ``target_profile``
yapısına (``posts``, ``post_times``, ``post_ids``, ``post_evidence_types=["platform_post"]*N``,
``posts_meta``, ``archive_format``, ``archive_sha256``) dönüştürür.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from typing import Any

__all__ = ["ArchiveParseError", "parse_archive_payload"]


class ArchiveParseError(ValueError):
    """Desteklenmeyen veya bozuk arşiv verisi."""


def _iso_from_any(raw: Any) -> str:
    if raw is None or raw == "":
        return ""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        val = float(raw)
        if val > 1e12:  # milisaniye
            val /= 1000.0
        if val < 946684800:  # 2000-01-01 öncesi reddedilir
            return ""
        return datetime.fromtimestamp(val, tz=timezone.utc).isoformat()
    text = str(raw).strip()
    if not text:
        return ""
    if text.isdigit():
        return _iso_from_any(int(text))
    # Twitter format: "Wed Oct 10 20:19:24 +0000 2018"
    for fmt in ("%a %b %d %H:%M:%S %z %Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(text, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).isoformat()
        except ValueError:
            pass
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError:
        return ""


def _fix_ig_mojibake(text: str) -> str:
    """Instagram JSON dışa aktarmalarındaki UTF-8/latin1 çift kodlamayı onarır."""
    if not text:
        return ""
    try:
        if any(ord(c) > 127 for c in text) and not any(c in "ğüşöçıİĞÜŞÖÇ" for c in text):
            repaired = text.encode("latin-1").decode("utf-8")
            return repaired
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    return text


def _rows_to_profile(
    rows: list[tuple[str, str, str, dict[str, Any]]],
    *,
    archive_format: str,
    archive_sha256: str,
    username: str = "",
) -> dict[str, Any]:
    if not rows:
        raise ArchiveParseError("Arşivde geçerli gönderi kaydı bulunamadı.")
    # Kronolojik sıralama (tarihsizler sona, kararlı sıra)
    rows_sorted = sorted(rows, key=lambda r: (0 if r[0] else 1, r[0], r[2]))
    return {
        "username": username or "archive_subject",
        "posts": [r[1] for r in rows_sorted],
        "post_times": [r[0] for r in rows_sorted],
        "post_ids": [r[2] for r in rows_sorted],
        "post_evidence_types": ["platform_post"] * len(rows_sorted),
        "posts_meta": [r[3] for r in rows_sorted],
        "archive_format": archive_format,
        "archive_sha256": archive_sha256,
    }


def _parse_instagram(obj: Any) -> list[tuple[str, str, str, dict[str, Any]]]:
    items = obj.get("ig_media") if isinstance(obj, dict) else obj
    if isinstance(obj, dict) and items is None:
        items = obj.get("media") or obj.get("posts") or []
    if not isinstance(items, list):
        return []
    rows: list[tuple[str, str, str, dict[str, Any]]] = []
    for idx, entry in enumerate(items):
        if not isinstance(entry, dict):
            continue
        media_list = entry.get("media")
        if isinstance(media_list, list) and media_list and isinstance(media_list[0], dict):
            first = media_list[0]
            ts = _iso_from_any(first.get("creation_timestamp") or entry.get("creation_timestamp"))
            title = _fix_ig_mojibake(str(entry.get("title") or first.get("title") or "")).strip()
            uri = str(first.get("uri") or "")
        else:
            ts = _iso_from_any(entry.get("creation_timestamp") or entry.get("timestamp"))
            title = _fix_ig_mojibake(str(entry.get("title") or entry.get("caption") or "")).strip()
            uri = str(entry.get("uri") or "")
        if not title and not uri:
            continue
        pid = str(entry.get("id") or f"ig_{idx}")
        rows.append((ts, title, pid, {"source": "instagram_archive", "uri": uri}))
    return rows


def _parse_twitter(obj: Any) -> list[tuple[str, str, str, dict[str, Any]]]:
    if not isinstance(obj, list):
        return []
    rows: list[tuple[str, str, str, dict[str, Any]]] = []
    for idx, entry in enumerate(obj):
        if not isinstance(entry, dict):
            continue
        tw = entry.get("tweet") if isinstance(entry.get("tweet"), dict) else entry
        text = str(tw.get("full_text") or tw.get("text") or "").strip()
        ts = _iso_from_any(tw.get("created_at"))
        if not text:
            continue
        pid = str(tw.get("id_str") or tw.get("id") or f"tw_{idx}")
        meta = {
            "source": "twitter_archive",
            "like_count": int(tw.get("favorite_count") or 0),
            "retweet_count": int(tw.get("retweet_count") or 0),
        }
        rows.append((ts, text, pid, meta))
    return rows


def _parse_canonical_rows(items: list[dict[str, Any]]) -> list[tuple[str, str, str, dict[str, Any]]]:
    rows: list[tuple[str, str, str, dict[str, Any]]] = []
    for idx, row in enumerate(items):
        if not isinstance(row, dict):
            continue
        text = str(row.get("text") or row.get("caption") or row.get("content") or "").strip()
        ts = _iso_from_any(row.get("timestamp") or row.get("created_at") or row.get("post_time"))
        if not text and not ts:
            continue
        pid = str(row.get("post_id") or row.get("id") or f"row_{idx}")
        meta: dict[str, Any] = {"source": "canonical_archive"}
        if row.get("like_count") is not None:
            meta["like_count"] = int(row["like_count"])
        if row.get("comment_count") is not None:
            meta["comment_count"] = int(row["comment_count"])
        rows.append((ts, text, pid, meta))
    return rows


def parse_archive_payload(
    raw_payload: bytes | str | dict[str, Any] | list[Any],
    *,
    filename: str = "",
    format_hint: str = "",
    username: str = "",
) -> dict[str, Any]:
    """Instagram, X/Twitter (tweets.js/JSON), JSONL veya CSV arşivini kanonik ``target_profile``'a çevirir."""
    if isinstance(raw_payload, (dict, list)):
        raw_bytes = json.dumps(raw_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        obj: Any = raw_payload
        raw_text = ""
    else:
        raw_bytes = raw_payload if isinstance(raw_payload, bytes) else str(raw_payload).encode("utf-8")
        raw_text = raw_bytes.decode("utf-8", errors="replace").strip()
        obj = None

    archive_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    hint = (format_hint or "").strip().lower()
    fname = (filename or "").strip().lower()

    if obj is None:
        if not raw_text:
            raise ArchiveParseError("Boş arşiv verisi.")
        # Twitter tweets.js ön eki: window.YTD.tweets.part0 = [...]
        if "window.YTD." in raw_text and "=" in raw_text:
            _, rhs = raw_text.split("=", 1)
            raw_text = rhs.strip().rstrip(";")
            hint = hint or "twitter"
        # JSON / JSONL
        if raw_text.startswith("{") or raw_text.startswith("["):
            try:
                obj = json.loads(raw_text)
            except json.JSONDecodeError:
                # JSONL dene
                lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
                try:
                    obj = [json.loads(ln) for ln in lines]
                    hint = hint or "jsonl"
                except json.JSONDecodeError as exc:
                    raise ArchiveParseError(f"Geçersiz JSON/JSONL arşiv: {exc}") from exc
        elif fname.endswith(".csv") or hint == "csv" or "," in raw_text.splitlines()[0]:
            reader = csv.DictReader(io.StringIO(raw_text))
            rows = _parse_canonical_rows(list(reader))
            return _rows_to_profile(rows, archive_format="csv", archive_sha256=archive_sha256, username=username)
        else:
            raise ArchiveParseError("Tanınmayan arşiv biçimi (JSON, tweets.js, JSONL veya CSV bekleniyor).")

    # JSON nesnesinden format tespiti
    if isinstance(obj, dict) and ("posts" in obj and isinstance(obj["posts"], list)) and (
        "post_times" in obj or all(isinstance(x, str) for x in obj["posts"])
    ):
        # Zaten target_profile biçiminde ise normalize et
        posts = obj.get("posts") or []
        times = obj.get("post_times") or []
        ids = obj.get("post_ids") or []
        metas = obj.get("posts_meta") or []
        rows = [
            (
                _iso_from_any(times[i]) if i < len(times) else "",
                str(posts[i] or ""),
                str(ids[i]) if i < len(ids) else f"json_{i}",
                metas[i] if i < len(metas) and isinstance(metas[i], dict) else {"source": "json_profile"},
            )
            for i in range(len(posts))
        ]
        return _rows_to_profile(
            rows,
            archive_format="canonical_json",
            archive_sha256=archive_sha256,
            username=username or str(obj.get("username") or ""),
        )

    if hint == "instagram" or (
        isinstance(obj, dict) and ("ig_media" in obj or "media" in obj)
    ) or (
        isinstance(obj, list) and obj and isinstance(obj[0], dict) and ("creation_timestamp" in obj[0] or "media" in obj[0])
    ):
        rows = _parse_instagram(obj)
        return _rows_to_profile(rows, archive_format="instagram_json", archive_sha256=archive_sha256, username=username)

    if hint == "twitter" or (
        isinstance(obj, list) and obj and isinstance(obj[0], dict) and ("tweet" in obj[0] or "full_text" in obj[0])
    ):
        rows = _parse_twitter(obj)
        return _rows_to_profile(rows, archive_format="twitter_archive", archive_sha256=archive_sha256, username=username)

    if isinstance(obj, list):
        rows = _parse_canonical_rows(obj)
        return _rows_to_profile(rows, archive_format="canonical_jsonl", archive_sha256=archive_sha256, username=username)

    raise ArchiveParseError("Arşiv şeması tanınamadı.")
