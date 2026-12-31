"""FAZ D · D5 — RAPOR FABRİKASI: kanıt bağlantılı, hash'li rapor paketi.

Rapor UYDURULMAZ: paket yalnız kanonik kanıt zaman çizelgesinden
(``evidence_timeline.build_evidence_timeline``) beslenir. Sıra, epistemik tür ve
kaynak notu oradan gelir; üretilen her şey geri kanıta bağlanabilir.

Dört çıktı, tek sözleşme:

    markdown  → her zaman üretilir (bağımlılık yok)
    pdf       → reportlab (yoksa dürüst `dependency_missing:reportlab`)
    diagram   → Pillow ile deterministik PNG zaman çizelgesi
    video     → kare kare PNG → ffmpeg (yoksa `dependency_missing:ffmpeg`)

Bütünlük (hash'li mühür):
    * Her eser için ``sha256``.
    * ``manifest.json``: eser listesi + kanıt kimlikleri + epistemik sayımlar.
    * Manifestin kendi gövdesi de hash'lenir (``manifest_sha256``) — böylece
      paket sonradan değiştirilirse mühür tutmaz.

Bu bir KRİPTOGRAFİK İMZA DEĞİLDİR: anahtar yoktur, yalnız bütünlük mührüdür.
Yalan söylenmez; manifest de bunu açıkça yazar.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import shutil
import subprocess
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from agent_core.domain.evidence_models import EvidenceItem
from agent_core.services.evidence_timeline import build_evidence_timeline

__all__ = [
    "GATE",
    "MANIFEST_SCHEMA",
    "ReportArtifact",
    "ReportPackage",
    "report_dir",
    "availability",
    "slugify",
    "build_report",
    "verify_report_package",
]

GATE = "ENABLE_REPORT_FACTORY"
MANIFEST_SCHEMA = "pineal.report.v2"

_FORMATS = ("markdown", "pdf", "diagram", "video")

#: Epistemik tür → diyagram rengi (görsel ayrım; anlam değişmez).
_TYPE_COLORS = {
    "observation": (56, 189, 248),
    "absence": (251, 191, 36),
    "inference": (167, 139, 250),
}


def report_dir() -> Path:
    """Raporları kimliği doğrulanmış operatörün kendi dizininde saklar."""
    from agent_core.utils.operator_scope import active_operator_namespace

    raw = os.getenv("PINEAL_REPORT_DIR", "").strip()
    if raw:
        base = Path(raw).expanduser()
    else:
        mem_root = os.getenv("PINEAL_MEMORY_PATH", "").strip()
        base = (Path(mem_root).expanduser() if mem_root else Path("memory")) / "reports"
    namespace = active_operator_namespace()
    return base / "ops" / namespace if namespace else base


def slugify(value: str, *, limit: int = 48) -> str:
    """Dosya adı için güvenli kısa ad (Türkçe karakterler sadeleşir)."""
    table = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    text = (value or "").translate(table).lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return (text or "rapor")[:limit]


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def availability() -> dict[str, tuple[bool, str]]:
    """Her format için dürüst durum: (var mı, sebep)."""
    pdf_ok = _module_available("reportlab")
    pillow_ok = _module_available("PIL")
    ffmpeg = shutil.which("ffmpeg")
    return {
        "markdown": (True, ""),
        "pdf": (pdf_ok, "" if pdf_ok else "dependency_missing:reportlab"),
        "diagram": (pillow_ok, "" if pillow_ok else "dependency_missing:Pillow"),
        "video": (
            bool(ffmpeg) and pillow_ok,
            "" if (ffmpeg and pillow_ok) else ("dependency_missing:ffmpeg" if not ffmpeg else "dependency_missing:Pillow"),
        ),
    }


def _module_available(name: str) -> bool:
    """Tek kaynak: `optional_deps.module_available` (noktalı ad güvenli)."""
    from agent_core.utils.optional_deps import module_available

    return module_available(name)


@dataclass
class ReportArtifact:
    name: str
    available: bool
    reason: str = ""
    path: str = ""
    sha256: str = ""
    bytes: int = 0


@dataclass
class ReportPackage:
    available: bool
    reason: str = ""
    title: str = ""
    subject: str = ""
    created_at: str = ""
    evidence_ids: tuple[str, ...] = ()
    artifacts: tuple[ReportArtifact, ...] = ()
    manifest_path: str = ""
    manifest_sha256: str = ""
    notes: dict[str, Any] = field(default_factory=dict)

    def artifact(self, name: str) -> ReportArtifact | None:
        for item in self.artifacts:
            if item.name == name:
                return item
        return None


# --------------------------------------------------------------- metin üretimi
_COMPUTED_ENGINES = frozenset({
    "frequency",
    "seismos",
    "void",
    "strata",
    "gravity",
    "pulse",
    "key",
    "key_engine",
    "timing_forensics",
    "media_forensics",
    "analyzer.media.frames",
    "analyzer.media.similarity",
    "resonance_calculator",
    "life_rupture",
})


def _has_direct_source_provenance(entry: Any) -> bool:
    if getattr(entry, "provenance_grounded", None) is True:
        return True
    scope = getattr(entry, "scope", None)
    if isinstance(scope, dict):
        if (
            scope.get("item_provenance") == "not_provided_by_agent_output"
            or scope.get("unreferenced_agent_assertion") is True
        ):
            return False
    refs = getattr(entry, "provenance_refs", None)
    if not isinstance(refs, (list, tuple)):
        return False
    return any(isinstance(ref, str) and ref.strip() for ref in refs)


def _epistemic_badge(entry: Any) -> str:
    """Rapor rozeti. [P0 · EPİSTEMİK KAPI] ``GÖZLEM`` varsayılan DEĞİLDİR.

    Yalnız ``observation`` (ya da kaynaktan okunan ``declaration`` /
    ``verification``) tipli VE doğrudan kaynak referansı taşıyan kayıt GÖZLEM olur. Kaynaksız "gözlem" (ref yok ya da kaynaksız ajan iddiası
    bayraklı) ``KAYNAKSIZ``; tipi tanınmayan kayıt ``BELİRSİZ`` rozeti alır —
    ikisi de "Ne biliyoruz?" bölümüne girmez.
    """
    ep = str(getattr(entry, "epistemic_type", "") or "").lower()
    eng = str(getattr(entry, "source_engine", "") or "").lower()
    if ep == "absence":
        return "EKSİK"
    if ep in ("inference", "hypothesis"):
        return "YORUM"
    if ep not in ("observation", "declaration", "verification"):
        return "BELİRSİZ"
    if any(tok in eng for tok in _COMPUTED_ENGINES):
        return "ÖLÇÜM"
    if not _has_direct_source_provenance(entry):
        return "KAYNAKSIZ"
    return "GÖZLEM"


def _line_text(entry: Any) -> str:
    when = entry.timeline_at.strftime("%Y-%m-%d %H:%M") if entry.timeline_at else "tarihsiz"
    sources = ", ".join(entry.provenance_refs[:4]) if entry.provenance_refs else "kaynak yok"
    badge = _epistemic_badge(entry)
    return (
        f"- **{when}** · **[{badge}]** (`{entry.epistemic_type}`) · {entry.source_engine}\n"
        f"  {entry.content}\n"
        f"  ↳ Kaynak: {sources}\n"
        f"  ↳ Not: {entry.epistemic_note}"
    )


def render_markdown(
    title: str,
    subject: str,
    created_at: str,
    entries: list[Any],
    stats: dict[str, Any],
    channels: list[dict[str, Any]] | None = None,
    wave_engines: dict[str, Any] | None = None,
    life_rupture: dict[str, Any] | None = None,
) -> str:
    raw_observations = [e for e in entries if _epistemic_badge(e) == "GÖZLEM"]
    computed = [e for e in entries if _epistemic_badge(e) == "ÖLÇÜM"]
    observations = [e for e in entries if _epistemic_badge(e) in ("GÖZLEM", "ÖLÇÜM")]
    inferences = [e for e in entries if _epistemic_badge(e) == "YORUM"]
    unsourced = [e for e in entries if _epistemic_badge(e) == "KAYNAKSIZ"]
    absences = [e for e in entries if _epistemic_badge(e) == "EKSİK"]
    blocked = [
        row for row in (channels or [])
        if isinstance(row, dict) and str(row.get("status") or "") in ("not_run", "failed")
    ]
    readiness = (
        "Doğrudan gözlemler mevcut; bulgulara dayanarak kontrollü adım planlanabilir."
        if observations
        else "Doğrudan gözlem henüz sınırlı; kesin karar öncesi ek doğrulama önerilir."
    )

    head = [
        f"# {title}",
        "",
        f"- Hedef: {subject or '—'}",
        f"- Üretim: {created_at}",
        f"- Kanıt: {len(entries)} satır · reddedilen: {stats.get('rejected_item_count', 0)}"
        f" · strateji (çizelge dışı): {stats.get('excluded_strategy_count', 0)}",
        "",
        "> Bu rapor yalnız kanonik kanıt zaman çizelgesinden üretildi; içerik "
        "uydurulmadı. Epistemik notlar kanıt kaydından aynen taşınır.",
        "",
        "## 1. Ne biliyoruz?",
        "",
        *(
            [f"- **[{_epistemic_badge(obs)}]** {obs.content[:240]}" for obs in observations[:8]]
            if observations
            else ["- Doğrudan doğrulanmış gözlem kaydı henüz oluşmadı."]
        ),
        "",
        "## 2. Hangi kanıtla biliyoruz?",
        "",
        f"- **GÖZLEM (Kaynaktan Doğrudan Okunan):** {len(raw_observations)} kayıt",
        f"- **ÖLÇÜM (Deterministik Motor Hesabı):** {len(computed)} kayıt",
        f"- **YORUM (Olası Değerlendirme — kesin kanıt değildir):** {len(inferences)} kayıt",
        f"- **KAYNAKSIZ (Kaynak referansı olmayan beyan — gözlem sayılmaz):** {len(unsourced)} kayıt",
        f"- **EKSİK (Kanıtı Eksik / Çalışmayan Noktalar):** {len(absences) + len(blocked)} kayıt",
        "",
        "## 3. Hangi adımı atabiliriz?",
        "",
        f"- **Karar Durumu:** {readiness}",
        "",
    ]

    if isinstance(wave_engines, dict) and wave_engines:
        head += ["## 4. Yedi Dalga Motoru Özeti", ""]
        for name in ("frequency", "seismos", "void", "strata", "gravity", "pulse", "key"):
            row = wave_engines.get(name)
            if isinstance(row, dict):
                st = row.get("status", "INSUFFICIENT_DATA")
                note = row.get("machine_note") or ""
                head.append(f"- **{name.upper()}** (`{st}`): {note}")
        head.append("")

    if isinstance(life_rupture, dict) and life_rupture:
        head += [
            "## 5. Yaşam Kırılması (7 Eksen Matrisi)",
            "",
            f"- **Durum:** `{life_rupture.get('status', 'UNKNOWN')}` · "
            f"**Kök Neden:** `{life_rupture.get('root_cause', 'UNKNOWN')}` · "
            f"**Bağımsız Aile:** {life_rupture.get('family_count', 0)}",
        ]
        axes = life_rupture.get("axes")
        if isinstance(axes, list):
            for ax in axes:
                if isinstance(ax, dict):
                    head.append(
                        f"  - `{ax.get('axis', '?')}`: {ax.get('status', '?')} "
                        f"(sinyal={ax.get('signal_count', 0)}, sapma={ax.get('deviating_count', 0)})"
                    )
        head.append("")

    head += ["## Kanıt çizelgesi", ""]
    body = [_line_text(entry) for entry in entries] or ["- (kanıt satırı yok)"]
    lines = head + body
    # [P0 · DENETİM 2026-10-16] Koşmayan kanallar raporda da listelenir:
    # "kanıt yok" ile "kanal hiç çalışmadı" ayrımı belgeye taşınır.
    if blocked:
        lines += [
            "",
            "## Koşmayan kanallar",
            "",
            "Bu kanallar kanıt üretmedi; sebep raporda aynen yazılır.",
            "",
        ]
        for row in blocked:
            lines.append(
                f"- `{row.get('channel', '?')}` — {row.get('status', 'not_run')}"
                f" · {row.get('reason') or 'sebep yok'}"
            )
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------- PDF
_TTF_REGULAR = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
_TTF_BOLD = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")


def _register_pdf_fonts() -> tuple[str, str]:
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        if _TTF_REGULAR.is_file():
            if "PinealSans" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("PinealSans", str(_TTF_REGULAR)))
            bold_name = "PinealSans"
            if _TTF_BOLD.is_file():
                if "PinealSans-Bold" not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont("PinealSans-Bold", str(_TTF_BOLD)))
                bold_name = "PinealSans-Bold"
            return "PinealSans", bold_name
    except Exception:
        pass
    return "Helvetica", "Helvetica-Bold"


def _write_pdf(path: Path, title: str, subject: str, created_at: str, entries: list[Any]) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    font_regular, font_bold = _register_pdf_fonts()
    width, height = A4
    pdf = canvas.Canvas(str(path), pagesize=A4)
    pdf.setTitle(title)
    y = height - 25 * mm
    pdf.setFont(font_bold, 16)
    pdf.drawString(20 * mm, y, title[:90])
    y -= 8 * mm
    pdf.setFont(font_regular, 9)
    pdf.drawString(20 * mm, y, f"Hedef: {(subject or '-')[:80]} · Üretim: {created_at}")
    y -= 4 * mm
    pdf.drawString(20 * mm, y, f"Kanıt satırı: {len(entries)} · içerik kanıt kaydından aynen taşınır")
    y -= 6 * mm
    obs_count = sum(1 for e in entries if getattr(e, "epistemic_type", "") == "observation")
    inf_count = sum(1 for e in entries if getattr(e, "epistemic_type", "") == "inference")
    abs_count = sum(1 for e in entries if getattr(e, "epistemic_type", "") == "absence")
    pdf.setFont(font_bold, 10)
    pdf.drawString(20 * mm, y, "1. Ne biliyoruz? · 2. Hangi kanıtla? · 3. Hangi adım?")
    y -= 4 * mm
    pdf.setFont(font_regular, 9)
    pdf.drawString(
        20 * mm,
        y,
        f"Gözlem: {obs_count} · Olası Yorum: {inf_count} · Eksik Kanıt: {abs_count}",
    )
    y -= 7 * mm

    pdf.setFont(font_regular, 9)
    for entry in entries:
        when = entry.timeline_at.strftime("%Y-%m-%d %H:%M") if entry.timeline_at else "tarihsiz"
        header = f"[{when}] ({entry.epistemic_type}) {entry.source_engine}"
        for chunk in _wrap(header, 110):
            pdf.drawString(20 * mm, y, chunk)
            y -= 4 * mm
        for chunk in _wrap(entry.content, 110):
            pdf.drawString(24 * mm, y, chunk)
            y -= 4 * mm
        sources = ", ".join(entry.provenance_refs[:3]) if entry.provenance_refs else "kaynak yok"
        for chunk in _wrap(f"Kaynak: {sources}", 100):
            pdf.setFillGray(0.35)
            pdf.drawString(24 * mm, y, chunk)
            pdf.setFillGray(0)
            y -= 4 * mm
        for chunk in _wrap(f"Not: {entry.epistemic_note}", 100):
            pdf.setFillGray(0.45)
            pdf.drawString(24 * mm, y, chunk)
            pdf.setFillGray(0)
            y -= 4 * mm
        y -= 3 * mm
        if y < 25 * mm:
            pdf.showPage()
            pdf.setFont(font_regular, 9)
            y = height - 20 * mm
    pdf.showPage()
    pdf.save()


def _wrap(text: str, width: int) -> list[str]:
    words = str(text).replace("\n", " ").split()
    lines: list[str] = []
    current = ""
    for word in words:
        if len(current) + len(word) + 1 > width:
            if current:
                lines.append(current)
            current = word[:width]
        else:
            current = f"{current} {word}".strip()
    if current:
        lines.append(current)
    return lines or [""]


# ---------------------------------------------------------------- diyagram
def _write_diagram(path: Path, title: str, entries: list[Any]) -> None:
    from PIL import Image, ImageDraw

    row_h = 46
    header_h = 90
    width = 1000
    height = header_h + max(1, len(entries)) * row_h + 30
    image = Image.new("RGB", (width, height), (12, 16, 28))
    draw = ImageDraw.Draw(image)
    draw.text((24, 24), title[:80], fill=(226, 232, 240))
    draw.text(
        (24, 48),
        f"{len(entries)} kanıt satırı · renk = epistemik tür (gözlem/mavi, yokluk/sarı, çıkarım/mor)",
        fill=(148, 163, 184),
    )
    for index, entry in enumerate(entries):
        top = header_h + index * row_h
        color = _TYPE_COLORS.get(entry.epistemic_type, (148, 163, 184))
        draw.rectangle([20, top + 6, 28, top + row_h - 8], fill=color)
        when = entry.timeline_at.strftime("%Y-%m-%d") if entry.timeline_at else "tarihsiz"
        draw.text((40, top + 8), f"{when} · {entry.epistemic_type} · {entry.source_engine}"[:120], fill=(203, 213, 225))
        draw.text((40, top + 24), entry.content[:130], fill=(148, 163, 184))
    image.save(path, format="PNG")


# ------------------------------------------------------------------- video
def _write_video(path: Path, title: str, entries: list[Any], *, tmp: Path) -> tuple[bool, str]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False, "dependency_missing:ffmpeg"
    if not _module_available("PIL"):
        return False, "dependency_missing:Pillow"

    from PIL import Image, ImageDraw

    frames: list[Path] = []
    cards = [("BAŞLIK", title)] + [
        (entry.epistemic_type, f"{entry.content[:90]} · {entry.source_engine}") for entry in entries[:20]
    ]
    for index, (kind, text) in enumerate(cards):
        frame = Image.new("RGB", (1280, 720), (12, 16, 28))
        draw = ImageDraw.Draw(frame)
        draw.text((80, 300), kind, fill=(56, 189, 248))
        draw.text((80, 360), text[:80], fill=(226, 232, 240))
        target = tmp / f"frame_{index:03d}.png"
        frame.save(target, format="PNG")
        frames.append(target)

    listing = tmp / "frames.txt"
    listing.write_text(
        "".join(f"file '{frame.name}'\nduration 1.0\n" for frame in frames) + f"file '{frames[-1].name}'\n",
        encoding="utf-8",
    )
    try:
        proc = subprocess.run(
            [
                ffmpeg, "-y", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", str(listing),
                "-fps_mode", "vfr", "-pix_fmt", "yuv420p", str(path),
            ],
            capture_output=True,
            timeout=180,
        )
    except Exception as exc:
        return False, f"ffmpeg_failed:{type(exc).__name__}"
    if proc.returncode != 0 or not path.exists():
        return False, f"ffmpeg_failed:rc{proc.returncode}"
    return True, ""


# ------------------------------------------------------------------- paket
def _report_hmac_key() -> bytes:
    raw = (
        os.getenv("PINEAL_AUDIT_HMAC_KEY", "").strip()
        or os.getenv("PINEAL_LEDGER_HMAC_KEY", "").strip()
        or "pineal-default-audit-hmac-v1"
    )
    return raw.encode("utf-8")


def _compute_hmac_signature(payload: dict[str, Any]) -> str:
    body = {k: v for k, v in payload.items() if k != "attestation"}
    canonical = _canonical_json(body).encode("utf-8")
    return hmac.new(_report_hmac_key(), canonical, hashlib.sha256).hexdigest()


def _manifest_payload(
    *,
    title: str,
    subject: str,
    created_at: str,
    entries: list[Any],
    stats: dict[str, Any],
    artifacts: list[ReportArtifact],
    canonical_chain_sha256: str,
    content_manifest_sha256: str,
) -> dict[str, Any]:
    return {
        "schema": MANIFEST_SCHEMA,
        "title": title,
        "subject": subject,
        "created_at": created_at,
        "evidence_ids": [entry.evidence_id for entry in entries],
        "canonical_chain_sha256": canonical_chain_sha256,
        "content_manifest_sha256": content_manifest_sha256,
        "epistemic_counts": stats.get("epistemic_counts", {}),
        "rejected_item_count": stats.get("rejected_item_count", 0),
        "excluded_strategy_count": stats.get("excluded_strategy_count", 0),
        "artifacts": [
            {"name": a.name, "file": Path(a.path).name, "sha256": a.sha256, "bytes": a.bytes}
            for a in artifacts
            if a.available
        ],
        "fidelity": (
            "Yalnız kanonik kanıt zaman çizelgesinden üretildi; içerik uydurulmadı. "
            "manifest_sha256 bir bütünlük mührüdür, kriptografik imza DEĞİLDİR; "
            "attestation alanı HMAC-SHA256 doğrulama imzası taşır."
        ),
    }


def _canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def build_report(
    items: Iterable[EvidenceItem | dict[str, Any]] | None,
    *,
    title: str,
    subject: str = "",
    formats: Iterable[str] = ("markdown", "pdf"),
    out_dir: Path | None = None,
    created_at: datetime | None = None,
    channels: list[dict[str, Any]] | None = None,
    wave_engines: dict[str, Any] | None = None,
    life_rupture: dict[str, Any] | None = None,
) -> ReportPackage:
    """Kanıt satırlarından rapor paketi üretir (markdown + istenen formatlar).

    Hiçbir format zorunlu değildir: üretilemeyen her format kendi
    ``ReportArtifact``ında dürüst sebeple ``available=False`` olur — paket
    yine de teslim edilir (markdown + manifest her zaman yazılır).
    """
    clean_title = (title or "").strip()[:200]
    if not clean_title:
        return ReportPackage(available=False, reason="empty_title")

    timeline = build_evidence_timeline(items)
    entries = list(timeline.entries)
    stats: dict[str, Any] = {
        "rejected_item_count": timeline.rejected_item_count,
        "excluded_strategy_count": timeline.excluded_strategy_count,
        "epistemic_counts": {},
    }
    for entry in entries:
        stats["epistemic_counts"][entry.epistemic_type] = stats["epistemic_counts"].get(entry.epistemic_type, 0) + 1

    moment = (created_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    created = moment.strftime("%Y-%m-%d %H:%M UTC")
    stamp = moment.strftime("%Y%m%d-%H%M%S")

    target_dir = Path(out_dir) if out_dir is not None else report_dir()
    # Identical title and second must not overwrite another report package.
    stem = f"{stamp}-{slugify(clean_title)}-{uuid.uuid4().hex}"
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        return ReportPackage(
            available=False,
            reason="report_dir_unwritable",
            title=clean_title,
            notes={"error": type(exc).__name__},
        )

    wanted = [str(name).strip().lower() for name in formats]
    unknown = [name for name in wanted if name not in _FORMATS]
    if unknown:
        return ReportPackage(available=False, reason=f"unknown_format:{unknown[0]}", title=clean_title)

    artifacts: list[ReportArtifact] = []
    caps = availability()

    def _record(name: str, path: Path) -> None:
        artifacts.append(
            ReportArtifact(
                name=name,
                available=True,
                path=str(path),
                sha256=_sha256_file(path),
                bytes=path.stat().st_size,
            )
        )

    # markdown: her zaman (tek .md per build)
    markdown_path = target_dir / f"{stem}.md"
    markdown_path.write_text(
        render_markdown(
            clean_title,
            subject,
            created,
            entries,
            stats,
            channels=channels,
            wave_engines=wave_engines,
            life_rupture=life_rupture,
        ),
        encoding="utf-8",
    )
    _record("markdown", markdown_path)

    if "pdf" in wanted:
        ok, reason = caps["pdf"]
        if not ok:
            artifacts.append(ReportArtifact("pdf", False, reason))
        else:
            pdf_path = target_dir / f"{stem}.pdf"
            try:
                _write_pdf(pdf_path, clean_title, subject, created, entries)
                _record("pdf", pdf_path)
            except Exception as exc:
                artifacts.append(ReportArtifact("pdf", False, f"pdf_failed:{type(exc).__name__}"))

    if "diagram" in wanted:
        ok, reason = caps["diagram"]
        if not ok:
            artifacts.append(ReportArtifact("diagram", False, reason))
        else:
            png_path = target_dir / f"{stem}.png"
            try:
                _write_diagram(png_path, clean_title, entries)
                _record("diagram", png_path)
            except Exception as exc:
                artifacts.append(ReportArtifact("diagram", False, f"diagram_failed:{type(exc).__name__}"))

    if "video" in wanted:
        ok, reason = caps["video"]
        if not ok:
            artifacts.append(ReportArtifact("video", False, reason))
        else:
            mp4_path = target_dir / f"{stem}.mp4"
            tmp_dir = target_dir / f"{stem}-frames"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            try:
                written, video_reason = _write_video(mp4_path, clean_title, entries, tmp=tmp_dir)
                if written:
                    _record("video", mp4_path)
                else:
                    artifacts.append(ReportArtifact("video", False, video_reason))
            except Exception as exc:
                artifacts.append(ReportArtifact("video", False, f"video_failed:{type(exc).__name__}"))
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)

    canonical_chain_sha = hashlib.sha256(
        _canonical_json({
            "entries": [
                {
                    "evidence_id": e.evidence_id,
                    "epistemic_type": e.epistemic_type,
                    "source_engine": e.source_engine,
                    "content": e.content,
                    "provenance_refs": list(e.provenance_refs or []),
                }
                for e in entries
            ]
        }).encode("utf-8")
    ).hexdigest()
    content_manifest_sha = hashlib.sha256(
        _canonical_json({
            "evidence_ids": [e.evidence_id for e in entries],
            "artifacts": [
                {"name": a.name, "sha256": a.sha256, "bytes": a.bytes}
                for a in artifacts
                if a.available
            ],
        }).encode("utf-8")
    ).hexdigest()

    payload = _manifest_payload(
        title=clean_title,
        subject=subject,
        created_at=created,
        entries=entries,
        stats=stats,
        artifacts=artifacts,
        canonical_chain_sha256=canonical_chain_sha,
        content_manifest_sha256=content_manifest_sha,
    )
    attestation = {
        "algorithm": "HMAC-SHA256",
        "key_id": "pineal-audit-v1",
        "signature": _compute_hmac_signature(payload),
    }
    body_with_att = {**payload, "attestation": attestation}
    manifest_sha = hashlib.sha256(_canonical_json(body_with_att).encode("utf-8")).hexdigest()
    sealed = {**body_with_att, "manifest_sha256": manifest_sha}
    manifest_path = target_dir / f"{stem}.manifest.json"
    manifest_path.write_text(
        json.dumps(sealed, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8"
    )

    return ReportPackage(
        available=True,
        title=clean_title,
        subject=subject,
        created_at=created,
        evidence_ids=tuple(entry.evidence_id for entry in entries),
        artifacts=tuple(artifacts),
        manifest_path=str(manifest_path),
        manifest_sha256=manifest_sha,
        notes={
            "schema": MANIFEST_SCHEMA,
            "canonical_chain_sha256": canonical_chain_sha,
            "content_manifest_sha256": content_manifest_sha,
            "attestation": attestation,
            "rejected_item_count": timeline.rejected_item_count,
            "excluded_strategy_count": timeline.excluded_strategy_count,
            "epistemic_counts": stats["epistemic_counts"],
            "unavailable": {a.name: a.reason for a in artifacts if not a.available},
        },
    )


def verify_report_package(manifest_path: Path | str) -> dict[str, Any]:
    """Manifest SHA-256, HMAC-SHA256 imzası ve disk üzerindeki tüm eser özetlerini doğrular."""
    mpath = Path(manifest_path)
    errors: list[str] = []
    if not mpath.is_file():
        return {
            "valid": False,
            "manifest_sha256_ok": False,
            "hmac_ok": False,
            "artifacts_ok": False,
            "errors": ["manifest_not_found"],
        }
    try:
        data = json.loads(mpath.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("manifest_not_dict")
    except Exception as exc:
        return {
            "valid": False,
            "manifest_sha256_ok": False,
            "hmac_ok": False,
            "artifacts_ok": False,
            "errors": [f"manifest_invalid_json:{type(exc).__name__}"],
        }

    recorded_sha = str(data.get("manifest_sha256") or "")
    body_for_sha = {k: v for k, v in data.items() if k != "manifest_sha256"}
    expected_sha = hashlib.sha256(_canonical_json(body_for_sha).encode("utf-8")).hexdigest()
    manifest_sha_ok = bool(recorded_sha) and hmac.compare_digest(recorded_sha, expected_sha)
    if not manifest_sha_ok:
        errors.append("manifest_sha256_mismatch")

    att = data.get("attestation")
    if isinstance(att, dict) and att.get("algorithm") == "HMAC-SHA256":
        sig = str(att.get("signature") or "")
        body_for_hmac = {k: v for k, v in data.items() if k not in ("manifest_sha256", "attestation")}
        expected_sig = _compute_hmac_signature(body_for_hmac)
        hmac_ok = bool(sig) and hmac.compare_digest(sig, expected_sig)
        if not hmac_ok:
            errors.append("hmac_signature_mismatch")
    else:
        # v1 manifest geriye dönük uyumluluk
        hmac_ok = data.get("schema") == "pineal.report.v1"
        if not hmac_ok:
            errors.append("attestation_missing")

    artifacts_ok = True
    for art in data.get("artifacts") or []:
        if not isinstance(art, dict):
            continue
        fname = str(art.get("file") or "")
        expected_art_sha = str(art.get("sha256") or "")
        fpath = mpath.parent / fname
        if not fname or not fpath.is_file():
            artifacts_ok = False
            errors.append(f"artifact_missing:{fname}")
            continue
        actual_sha = _sha256_file(fpath)
        if not expected_art_sha or not hmac.compare_digest(actual_sha, expected_art_sha):
            artifacts_ok = False
            errors.append(f"artifact_sha256_mismatch:{fname}")

    return {
        "valid": manifest_sha_ok and hmac_ok and artifacts_ok and not errors,
        "schema": data.get("schema") or "",
        "manifest_sha256_ok": manifest_sha_ok,
        "hmac_ok": hmac_ok,
        "artifacts_ok": artifacts_ok,
        "errors": errors,
    }
