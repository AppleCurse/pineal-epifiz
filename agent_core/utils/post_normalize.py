"""Kanonik gönderi metni normalleştirici (`list[str]` ve `list[dict]` uyumlu).

Kazıyıcı ve arşiv akışları `target_profile["posts"]` alanını bazen düz dize listesi
(`["metin"]`), bazen de sözlük listesi (`[{"caption": "...", "text": "..."}]`) olarak
iletir. Tüm deterministik ve psikodinamik motorlar bu tek yardımcıyı kullanarak
sözlük biçimli gönderilerin sessizce düşmesini önler.
"""

from __future__ import annotations

from typing import Any, List, Mapping


def extract_post_text(item: Any) -> str:
    """Tek bir gönderi öğesinden (`str` veya `Mapping`) temizlenmiş metni çıkarır."""
    if isinstance(item, str):
        return item.strip()
    if isinstance(item, Mapping):
        for key in ("text", "caption", "content", "body", "full_text"):
            val = item.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return ""


def extract_post_texts(raw_posts: Any) -> List[str]:
    """`posts` alanından (`str`, `list[str]`, `list[dict]`) boş olmayan metin listesi üretir."""
    if isinstance(raw_posts, str):
        cleaned = raw_posts.strip()
        return [cleaned] if cleaned else []
    if not isinstance(raw_posts, (list, tuple)):
        return []
    out: List[str] = []
    for item in raw_posts:
        text = extract_post_text(item)
        if text:
            out.append(text)
    return out
