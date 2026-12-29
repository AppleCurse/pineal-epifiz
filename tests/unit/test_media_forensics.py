"""FAZ D · D3 — medya adli hattı servisi: ölçüm, yerellik, dürüst araç yokluğu.

Kilitlenen iddialar:
    * İndirme özel/yerel adreslere yapılmaz (SSRF kapısı).
    * Platform linki (youtube…) yt-dlp yoksa UYDURMA indirme yapmaz.
    * Kare analizi ÖLÇER (fps/kare/parlaklık/sahne kesmesi); yorum yapmaz.
    * Transkript YALNIZ yerel motorla üretilir; uzak uç reddedilir ve CLI'ye
      sessizce düşülmez; boş çıktı transkript sayılmaz.
    * pHash + Hamming benzerliği deterministiktir; indeks diske yazılır.
"""

from __future__ import annotations

import os
import stat
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pytest
from PIL import Image

from agent_core.services import media_forensics as mf

PNG_BYTES = b""


def _make_image(path, color=(200, 30, 30), size=(160, 120)):
    image = Image.new("RGB", size, color)
    image.save(path)
    return path


def _make_pattern(path, *, seed=1, shift=0, kind="stripes", size=(160, 120)):
    """Yapılı görsel: pHash için doku gerekir (düz renk DCT'de boş çıkar)."""
    import random

    rng = random.Random(seed)
    image = Image.new("RGB", size, (18, 22, 34))
    pixels = image.load()
    for y in range(size[1]):
        for x in range(size[0]):
            if kind == "stripes":
                value = 220 if (x // 8) % 2 == 0 else 40
            else:
                value = 220 if ((x - 80) ** 2 + (y - 60) ** 2) < 1600 else 40
            jitter = rng.randint(-12, 12) + shift
            pixels[x, y] = (
                max(0, min(255, value + jitter)),
                max(0, min(255, value // 2 + jitter)),
                max(0, min(255, 255 - value + jitter)),
            )
    image.save(path)
    return path


def _make_video(path, *, pixel_format="mp4v", fps=10.0, frames=30, switch_at=15):
    import cv2

    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*pixel_format), fps, (320, 240))
    assert writer.isOpened(), "VideoWriter açılamadı (codec yok)"
    for index in range(frames):
        value = 0 if index < switch_at else 220
        frame = np.full((240, 320, 3), value, dtype=np.uint8)
        writer.write(frame)
    writer.release()
    return path


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch, tmp_path):
    for name in (
        "PINEAL_MEDIA_DIR",
        "PINEAL_MEDIA_ALLOW_PRIVATE",
        "PINEAL_TRANSCRIBE_URL",
        "PINEAL_TRANSCRIBE_CMD",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PINEAL_MEDIA_DIR", str(tmp_path / "media"))
    yield


class _FileServer:
    """Küçük dosya sunucusu (indirme testleri için)."""

    def __init__(self, payload: bytes, *, content_type="image/png"):
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                if self.path.endswith(".png"):
                    self.send_response(200)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                return

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_port}/dosya.png"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class TestFetch:
    @pytest.mark.asyncio
    async def test_local_path_is_sealed(self, tmp_path):
        (tmp_path / "media").mkdir(parents=True, exist_ok=True)
        image = _make_image(tmp_path / "media" / "foto.png")
        fetched = await mf.fetch_media(str(image))
        assert fetched.available is True
        assert fetched.kind == "image"
        assert len(fetched.sha256) == 64 and fetched.bytes > 0

    @pytest.mark.asyncio
    async def test_missing_inputs_are_honest(self, tmp_path):
        assert (await mf.fetch_media("")).reason == "empty_source"
        assert (await mf.fetch_media(str(tmp_path / "media" / "yok.png"))).reason == "not_found"

    @pytest.mark.asyncio
    async def test_private_host_is_rejected(self):
        fetched = await mf.fetch_media("http://127.0.0.1:9/gizli.png")
        assert fetched.available is False
        assert fetched.reason == "private_address_rejected"

    @pytest.mark.asyncio
    async def test_platform_url_needs_ytdlp(self, monkeypatch):
        monkeypatch.setattr(mf.shutil, "which", lambda name: None)
        fetched = await mf.fetch_media("https://www.youtube.com/watch?v=abc")
        assert fetched.available is False
        assert fetched.reason == "dependency_missing:yt-dlp"

    @pytest.mark.asyncio
    async def test_direct_download(self, monkeypatch, tmp_path):
        monkeypatch.setenv("PINEAL_MEDIA_ALLOW_PRIVATE", "1")
        image = _make_image(tmp_path / "pineal-media-test.png", color=(10, 200, 10))
        payload = open(image, "rb").read()
        server = _FileServer(payload)
        try:
            fetched = await mf.fetch_media(server.url)
        finally:
            server.close()
        assert fetched.available is True
        assert fetched.bytes == len(payload)
        assert fetched.kind == "image"
        assert os.path.exists(fetched.path)

    @pytest.mark.asyncio
    async def test_unsupported_extension(self, monkeypatch):
        monkeypatch.setenv("PINEAL_MEDIA_ALLOW_PRIVATE", "1")
        fetched = await mf.fetch_media("http://127.0.0.1:9/arsiv.zip")
        assert fetched.available is False
        # Uzantı kapısı ağ denemesinden ÖNCE: istek atılmaz.

    @pytest.mark.asyncio
    async def test_too_large_is_refused(self, monkeypatch):
        monkeypatch.setenv("PINEAL_MEDIA_ALLOW_PRIVATE", "1")
        monkeypatch.setattr(mf, "MAX_DOWNLOAD_BYTES", 10)
        server = _FileServer(b"x" * 1024)
        try:
            fetched = await mf.fetch_media(server.url)
        finally:
            server.close()
        assert fetched.available is False
        assert fetched.reason == "too_large"


class TestFrames:
    def test_video_measurements_and_scene_cut(self, tmp_path):
        video = _make_video(tmp_path / "kayit.mp4")
        analysis = mf.analyze_frames(str(video), sample_every=3)
        assert analysis.available is True
        assert analysis.fps == pytest.approx(10.0, abs=0.5)
        assert analysis.frames >= 29
        assert analysis.width == 320 and analysis.height == 240
        assert analysis.brightness_mean == pytest.approx(110, abs=15)
        assert analysis.scenes, "siyah→beyaz geçişi sahne kesmesi olmalı"
        assert 1.0 <= analysis.scenes[0] <= 2.0

    def test_image_measurements(self, tmp_path):
        image = _make_image(tmp_path / "foto.png", color=(200, 30, 30))
        analysis = mf.analyze_frames(str(image))
        assert analysis.available is True
        assert analysis.kind == "image"
        assert analysis.dominant_color == pytest.approx((200, 30, 30), abs=6)

    def test_unsupported_kind_is_honest(self, tmp_path):
        audio = tmp_path / "ses.mp3"
        audio.write_bytes(b"\x00\x01")
        analysis = mf.analyze_frames(str(audio))
        assert analysis.available is False
        assert analysis.reason == "unsupported_kind:audio"

    def test_missing_file(self, tmp_path):
        assert mf.analyze_frames(str(tmp_path / "yok.mp4")).reason == "not_found"


class TestTranscript:
    def test_no_engine_is_honest(self, tmp_path, monkeypatch):
        monkeypatch.setattr(mf.shutil, "which", lambda name: None)
        media = tmp_path / "ses.wav"
        media.write_bytes(b"RIFF")
        import asyncio

        transcript = asyncio.run(mf.transcribe(str(media)))
        assert transcript.available is False
        assert transcript.reason == "no_engine"

    def test_remote_endpoint_is_rejected(self, tmp_path, monkeypatch):
        monkeypatch.setenv("PINEAL_TRANSCRIBE_URL", "https://api.example.com/transcribe")
        engine, reason = mf.resolve_engine()
        assert engine == "" and reason == "non_local_endpoint"

    @pytest.mark.skipif(os.name != "posix", reason="sahte CLI POSIX betiği (WinError 193)")
    def test_local_cli_transcript(self, tmp_path, monkeypatch):
        media = tmp_path / "ses.wav"
        media.write_bytes(b"RIFF")
        script = tmp_path / "whisper"
        script.write_text(
            "#!/bin/sh\n"
            'last=""; for arg in "$@"; do last="$arg"; done\n'
            'dir=$(dirname "$last"); stem=$(basename "$last"); stem="${stem%.*}"\n'
            "printf 'Merhaba dunya, bu bir transkript kaydidir.' > \"$dir/$stem.txt\"\n"
        )
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
        monkeypatch.setenv("PINEAL_TRANSCRIBE_CMD", str(script))
        import asyncio

        transcript = asyncio.run(mf.transcribe(str(media)))
        assert transcript.available is True
        assert "transkript" in transcript.text
        assert transcript.language in {"tr", "unknown"}
        assert len(transcript.media_sha256) == 64

    @pytest.mark.skipif(os.name != "posix", reason="sahte CLI POSIX betiği (WinError 193)")
    def test_empty_engine_output_is_not_a_transcript(self, tmp_path, monkeypatch):
        media = tmp_path / "ses.wav"
        media.write_bytes(b"RIFF")
        script = tmp_path / "whisper"
        script.write_text("#!/bin/sh\nexit 0\n")
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
        monkeypatch.setenv("PINEAL_TRANSCRIBE_CMD", str(script))
        import asyncio

        transcript = asyncio.run(mf.transcribe(str(media)))
        assert transcript.available is False
        assert transcript.reason == "empty_transcript"

    def test_video_without_ffmpeg_is_honest(self, tmp_path, monkeypatch):
        video = _make_video(tmp_path / "kayit.mp4", frames=4)
        script = tmp_path / "whisper"
        script.write_text("#!/bin/sh\nexit 0\n")
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
        monkeypatch.setattr(mf.shutil, "which", lambda name: None)
        monkeypatch.setenv("PINEAL_TRANSCRIBE_CMD", str(script))
        import asyncio

        transcript = asyncio.run(mf.transcribe(str(video)))
        # CLI bulunamaz (which None) → motor yok; ffmpeg ayrımı ayrı ölçülür.
        assert transcript.available is False
        assert transcript.reason in {"no_engine", "dependency_missing:ffmpeg"}


class TestTranscriptCapability:
    """``extractor.media.transcript`` yeteneği: yerel motor → TEK kanıt, doğrulanmamış diye etiketli."""

    CAP_ID = "extractor.media.transcript"

    @staticmethod
    def _fake_whisper(tmp_path, body: str):
        script = tmp_path / "whisper"
        script.write_text(body)
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
        return script

    def _cap(self):
        from agent_core.capabilities.adapters_media import MediaTranscriptCapability

        cap = MediaTranscriptCapability()
        assert cap.id == self.CAP_ID
        return cap

    @pytest.mark.skipif(os.name != "posix", reason="sahte CLI POSIX betiği (WinError 193)")
    @pytest.mark.asyncio
    async def test_run_seals_engine_output_as_unverified_evidence(self, tmp_path, monkeypatch):
        from agent_core.capabilities.base import CapabilityContext

        mdir = mf.media_dir()
        mdir.mkdir(parents=True, exist_ok=True)
        media = mdir / "ses.wav"
        media.write_bytes(b"RIFF")
        script = self._fake_whisper(
            tmp_path,
            "#!/bin/sh\n"
            'last=""; for arg in "$@"; do last="$arg"; done\n'
            'dir=$(dirname "$last"); stem=$(basename "$last"); stem="${stem%.*}"\n'
            "printf 'Merhaba dunya, bu bir transkript kaydidir.' > \"$dir/$stem.txt\"\n",
        )
        monkeypatch.setenv("PINEAL_TRANSCRIBE_CMD", str(script))

        result = await self._cap().run(CapabilityContext(params={"path": str(media)}))

        assert result.available is True and len(result.items) == 1
        item = result.items[0]
        assert "transkript" in item.content
        assert item.provenance_refs == [str(media.resolve())]
        # Motor çıktısı DOĞRULANMIŞ gerçek gibi sunulmaz.
        assert item.scope["claim"] == "engine_transcript_not_verified"
        assert len(result.notes["media_sha256"]) == 64
        assert result.notes["evidence_count"] == 1

    @pytest.mark.skipif(os.name != "posix", reason="sahte CLI POSIX betiği (WinError 193)")
    @pytest.mark.asyncio
    async def test_empty_engine_output_yields_no_evidence(self, tmp_path, monkeypatch):
        from agent_core.capabilities.base import CapabilityContext

        mdir = mf.media_dir()
        mdir.mkdir(parents=True, exist_ok=True)
        media = mdir / "ses.wav"
        media.write_bytes(b"RIFF")
        monkeypatch.setenv("PINEAL_TRANSCRIBE_CMD", str(self._fake_whisper(tmp_path, "#!/bin/sh\nexit 0\n")))

        result = await self._cap().run(CapabilityContext(params={"path": str(media)}))

        assert result.available is False
        assert result.unavailable_reason == "empty_transcript"
        assert result.items == ()

    @pytest.mark.asyncio
    async def test_outside_media_dir_is_forbidden(self, tmp_path):
        from agent_core.capabilities.base import CapabilityContext

        outside = tmp_path / "outside.wav"
        outside.write_bytes(b"RIFF")
        result = await self._cap().run(CapabilityContext(params={"path": str(outside)}))
        assert result.available is False
        assert result.unavailable_reason == "local_path_forbidden"
        etc_result = await mf.fetch_media("/etc/passwd")
        assert etc_result.available is False
        assert etc_result.reason == "local_path_forbidden"


class TestSimilarity:
    def test_phash_similarity_and_index(self):
        # İndeks MEDYA DİZİNİNİ tarar (yerel medya kütüphanesi); sorgu da oradan.
        library = mf.media_dir()
        library.mkdir(parents=True, exist_ok=True)
        base = _make_pattern(library / "a.png", seed=1, shift=0, kind="stripes")
        near = _make_pattern(library / "b.png", seed=1, shift=6, kind="stripes")
        far = _make_pattern(library / "c.png", seed=2, shift=0, kind="circle")
        query_hash = mf.phash(str(base))
        assert len(query_hash) == 16
        result = mf.visual_similarity(str(near), top_k=5)
        assert result.available is True
        assert result.index_size >= 3
        distances = {row["file"]: row["distance"] for row in result.matches}
        assert distances["a.png"] < distances.get("c.png", 64)
        assert mf.index_path().exists()

    def test_missing_file(self, tmp_path):
        result = mf.visual_similarity(str(tmp_path / "yok.png"))
        assert result.available is False
        assert result.reason == "not_found"


class TestSimilarityCapability:
    """``analyzer.media.similarity`` yeteneği uçtan uca: kapı → çözüm → kanıt mührü."""

    CAP_ID = "analyzer.media.similarity"

    def _cap(self):
        from agent_core.capabilities.adapters_media import MediaSimilarityCapability

        cap = MediaSimilarityCapability()
        assert cap.id == self.CAP_ID
        assert {"vault", mf.GATE} <= set(cap.gates)
        return cap

    def test_gate_closed_is_honest(self, monkeypatch):
        monkeypatch.delenv(mf.GATE, raising=False)
        avail = self._cap().availability()
        assert avail.available is False
        assert avail.reason == f"gate_disabled:{mf.GATE}"

    @pytest.mark.asyncio
    async def test_run_produces_sealed_evidence(self):
        from agent_core.capabilities.base import CapabilityContext

        library = mf.media_dir()
        library.mkdir(parents=True, exist_ok=True)
        _make_pattern(library / "a.png", seed=1, shift=0, kind="stripes")
        near = _make_pattern(library / "b.png", seed=1, shift=6, kind="stripes")
        _make_pattern(library / "c.png", seed=2, shift=0, kind="circle")

        result = await self._cap().run(CapabilityContext(params={"path": str(near), "top_k": 5}))

        assert result.available is True
        assert result.capability_id == self.CAP_ID
        assert result.notes["tool"] == "local_path"
        assert len(result.notes["query_hash"]) == 16
        # İlk kanıt sorgunun parmak izi; kalanlar eşleşmeler — her biri kaynaklı.
        assert result.items[0].scope["claim"] == "perceptual_hash"
        assert all(item.provenance_refs for item in result.items)
        assert result.notes["evidence_count"] == len(result.items) == 1 + len(result.notes["matches"])

    @pytest.mark.asyncio
    async def test_missing_source_produces_no_evidence(self):
        from agent_core.capabilities.base import CapabilityContext

        result = await self._cap().run(CapabilityContext())
        assert result.available is False
        assert result.unavailable_reason == "invalid_source"
        assert result.items == ()
