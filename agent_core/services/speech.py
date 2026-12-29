"""FAZ C · C2 — SES SERVİSİ: Aspasia konuşur (tek geçit = Capability Spine).

Bu katman TTS motorunu DOĞRUDAN çağırmaz: iş, `voice.tts.local` yeteneğinden
geçer (registry → politika kapıları → availability → run → kanıt). Böylece ses
de her yetenek gibi tek sözleşmeye, tek telemetriye ve tek güvenlik
çekirdeğine bağlıdır — paralel bir çağrı yolu yoktur.

Dışarı sızma kuralı: motor yereldir (piper CLI veya localhost ucu); yetenek
uzak uç görürse reddeder. Bu servis de o kararı AYNIEN aktarır.
"""

from __future__ import annotations

import os
import time
import uuid
from typing import Any, Callable, Dict, Optional

from pydantic import BaseModel, ConfigDict, Field

CAPABILITY_ID = "voice.tts.local"
GATE = "ENABLE_LOCAL_TTS"

STATE_IDLE = "idle"
STATE_SPEAKING = "speaking"
STATE_DENIED = "denied"
#: [FAZ C · C3] Göz DİNLER ve SUSAR: dinleme + araya girme halleri.
STATE_LISTENING = "listening"
STATE_INTERRUPTED = "interrupted"

STT_CAPABILITY_ID = "voice.stt.local"
STT_GATE = "ENABLE_LOCAL_STT"
#: [FAZ C · C4] Sesli rapor: görev sonucundan konuşma metni doğuran yetenek.
REPORT_CAPABILITY_ID = "voice.report.script"

#: Konuşma durumlarının tamamı (UI bu listeyi gösterir).
KNOWN_STATES = (
    STATE_IDLE,
    STATE_LISTENING,
    STATE_SPEAKING,
    STATE_INTERRUPTED,
    STATE_DENIED,
)


class ListenResult(BaseModel):
    """Dinlemenin dürüst sonucu: transkript ya da sebep (uydurma metin yok)."""

    available: bool = False
    reason: str = ""
    state: str = STATE_IDLE
    transcript: str = ""
    engine: str = ""
    chars: int = 0
    machine_note: str = ""

    model_config = ConfigDict(extra="forbid")


class SpeechResult(BaseModel):
    """Tek konuşma denemesinin dürüst sonucu."""

    available: bool = False
    reason: str = ""
    state: str = STATE_IDLE
    engine: str = ""
    voice: str = ""
    rate: float = 1.0
    playback_id: str = ""
    name: str = ""
    url: str = ""
    bytes: int = 0
    duration_ms: Optional[int] = None
    sha256: str = ""
    chars: int = 0
    machine_note: str = ""

    model_config = ConfigDict(extra="forbid")


class ReportSpeechResult(SpeechResult):
    """[FAZ C · C4] Sesli rapor: konuşma sonucu + SÖYLENEN METNİN KENDİSİ.

    `script` alanı bilinçli olarak açıktır: operatör neyin okunduğunu GÖRÜR;
    ses ile metin ayrı düşerse (kırpma, motor farkı) sessizce gizlenmez.
    """

    script: str = ""
    sections: list[str] = Field(default_factory=list)
    truncated: bool = False


#: Konuşma durumu (tek-operatör/root varsayılanı + çoklu-operatör ad alanı izolasyonu).
_STATE: Dict[str, Any] = {"state": STATE_IDLE, "last": None, "updated_at": 0.0}
_OPERATOR_STATES: Dict[str, Dict[str, Any]] = {}


def _current_state() -> Dict[str, Any]:
    from agent_core.utils.operator_scope import active_operator_namespace

    ns = active_operator_namespace()
    if not ns:
        return _STATE
    return _OPERATOR_STATES.setdefault(
        ns, {"state": STATE_IDLE, "last": None, "updated_at": 0.0}
    )


def _flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on", "açık"}


def set_state(state: str, **extra: Any) -> None:
    """Konuşma durumunu günceller (operatör-izole)."""
    st = _current_state()
    st["state"] = state
    st["updated_at"] = time.time()
    if "last" in extra:
        st["last"] = extra["last"]
    st.update({k: v for k, v in extra.items() if k != "last"})


def finish_playback(playback_id: str) -> bool:
    """Finish only the currently active playback; stale client events are no-ops."""
    st = _current_state()
    last = st.get("last") if isinstance(st.get("last"), dict) else {}
    if st.get("state") != STATE_SPEAKING or last.get("playback_id") != playback_id:
        return False
    set_state(STATE_IDLE)
    return True


async def read_report(
    report: Optional[Dict[str, Any]] = None,
    *,
    text: str = "",
    voice: Optional[str] = None,
    vault_locked: bool = True,
    emit: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> ReportSpeechResult:
    """[FAZ C · C4] Görev sonucunu SESLİ rapora çevirir ve okur.

    İki yetenek, tek geçit: önce `voice.report.script` (metin doğar — uydurma
    cümle yok), sonra `voice.tts.local` (ses doğar — motor yerel). Metin
    boşsa ses ÜRETİLMEZ; motor yoksa uydurma ses YOK.
    """
    from agent_core.capabilities.base import CapabilityContext
    from agent_core.capabilities.policy import PolicyState
    from agent_core.capabilities.registry import bootstrap
    from agent_core.capabilities.runner import CapabilityRunner

    registry = bootstrap()
    runner = CapabilityRunner(registry=registry, emit=emit)
    # Metin kurucunun kapısı yoktur (harici bağımlılık yok); kasa kuralı aynı.
    script_state = PolicyState(enabled_flags={}, vault_locked=bool(vault_locked), rate_ok=True)
    built = await runner.run(
        REPORT_CAPABILITY_ID,
        CapabilityContext(params={"report": report or {}, "text": text or ""}),
        state=script_state,
    )
    if not built.available or not (built.payload or {}).get("script"):
        reason = str(built.unavailable_reason or built.denied_by or built.error or "unavailable")
        set_state(STATE_DENIED, reason=reason, last_report=None)
        return ReportSpeechResult(
            available=False,
            reason=reason,
            state=STATE_DENIED,
            machine_note=f"SES: rapor okunamadı — {reason} (uydurma metin yok)",
        )

    payload = dict(built.payload or {})
    script = str(payload.get("script") or "").strip()
    sections = [str(item) for item in (payload.get("sections") or [])]
    truncated = bool(payload.get("truncated"))

    spoken = await speak(script, voice=voice, vault_locked=vault_locked, emit=emit)
    result = ReportSpeechResult(
        **spoken.model_dump(),
        script=script,
        sections=sections,
        truncated=truncated,
    )
    if result.available:
        note = f"SES: rapor okundu ({len(sections)} bölüm · {len(script)} karakter"
        result.machine_note = note + (" · kırpıldı)" if truncated else ")")
        set_state(STATE_SPEAKING, last_report={"chars": len(script), "sections": sections})
    else:
        # Motor yok: metin HAZIR ama ses yok — metin yine de dönülür (gizlenmez).
        result.machine_note = (
            f"SES: rapor metni hazır, ses ÜRETİLEMEDİ — {spoken.reason} "
            "(uydurma ses yok)"
        )
        set_state(STATE_DENIED, reason=spoken.reason)
    return result


#: Kapı kapalıyken ilk yapılacak iş: kapıyı aç (motor kurulumu ikinci adım).
_STT_GATE_HINT = (
    "Dinleme kapalı: ENABLE_LOCAL_STT=true yapın, sonra yerel motoru kurun "
    "(pip install -U openai-whisper veya PINEAL_STT_URL)."
)


def _multipart_available() -> bool:
    """Form/dosya yüklemesi gerçekten çözülebiliyor mu? (uydurma yok)

    `python-multipart` kurulu değilse Starlette her dosya yüklemesini 500 ile
    reddeder; bunu /api/speech/status içinde ÖNCEDEN söylemek gerekir.
    """
    try:
        import multipart  # noqa: F401
    except Exception:  # pragma: no cover - kurulu olmayan ortam
        return False
    return True


def engine_status() -> Dict[str, Any]:
    """Motorların BUGÜNKÜ dürüst durumu (yoksa neden yok): TTS + STT."""
    from agent_core.capabilities.adapters_voice import (
        LocalSTTCapability,
        LocalTTSCapability,
        STT_REMEDIATION_HINT,
    )

    tts = LocalTTSCapability()
    stt = LocalSTTCapability()
    tts_engine, tts_reason = tts.backend()
    stt_engine, stt_reason = stt.backend()
    return {
        "capability_id": CAPABILITY_ID,
        "gate": GATE,
        "gate_enabled": _flag(GATE),
        "engine": tts_engine or "",
        "available": bool(tts.availability().available),
        "reason": tts.availability().reason or tts_reason or "",
        "tts": {
            "capability_id": CAPABILITY_ID,
            "gate": GATE,
            "gate_enabled": _flag(GATE),
            "engine": tts_engine or "",
            "available": bool(tts.availability().available),
            "reason": tts.availability().reason or tts_reason or "",
        },
        "stt": {
            "capability_id": STT_CAPABILITY_ID,
            "gate": STT_GATE,
            "gate_enabled": _flag(STT_GATE),
            "engine": stt_engine or "",
            "available": bool(stt.availability().available),
            "reason": stt.availability().reason or stt_reason or "",
            # [2026-11-11] "yok" demek yetmez: operatöre NE yapacağını söyle.
            # Motor seçiliyse ipucu BOŞ (yanlış yönlendirme yok).
            "remediation": ""
            if stt_engine
            else (_STT_GATE_HINT if not _flag(STT_GATE) else STT_REMEDIATION_HINT),
            "multipart_available": _multipart_available(),
        },
        "report": {
            "capability_id": REPORT_CAPABILITY_ID,
            "available": True,  # metin kurucunun harici bağımlılığı yoktur
            "reason": "",
        },
        "machine_note": (
            f"SES: konuşma={tts_engine or 'yok'} · dinleme={stt_engine or 'yok'} · "
            f"kapılar {GATE}={'açık' if _flag(GATE) else 'kapalı'}, "
            f"{STT_GATE}={'açık' if _flag(STT_GATE) else 'kapalı'}"
        ),
    }


def status() -> Dict[str, Any]:
    """Ses durumunun tamamı: motor + konuşma durumu + son seslendirme."""
    st = _current_state()
    payload = engine_status()
    payload["state"] = st.get("state", STATE_IDLE)
    payload["last"] = st.get("last")
    payload["last_heard"] = st.get("last_heard")
    #: Araya girme izi: son konuşma KESİLDİ mi, hangi hâldeyken kesildi?
    payload["interrupted"] = bool(st.get("interrupted", False))
    payload["interrupted_from"] = st.get("interrupted_from")
    payload["known_states"] = list(KNOWN_STATES)
    payload["updated_at"] = st.get("updated_at", 0.0)
    return payload


async def speak(
    text: str,
    *,
    voice: Optional[str] = None,
    rate: float = 1.0,
    vault_locked: bool = True,
    emit: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> SpeechResult:
    """Metni seslendirir (tek geçit: yetenek omurgası). Uydurma ses yok.

    `vault_locked` BİLİNÇLİ olarak varsayılan ``True``: durum bilinmiyorsa
    kasa kilitli sayılır (Tüzük Md.4, fail-closed). Açık kasa bilgisi
    çağırandan gelir (oda interlock'u).
    """
    from agent_core.capabilities.base import CapabilityContext
    from agent_core.capabilities.policy import PolicyState
    from agent_core.capabilities.registry import bootstrap
    from agent_core.capabilities.runner import CapabilityRunner

    registry = bootstrap()
    runner = CapabilityRunner(registry=registry, emit=emit)
    state = PolicyState(
        enabled_flags={GATE: _flag(GATE)},
        vault_locked=bool(vault_locked),
        rate_ok=True,
    )
    result = await runner.run(
        CAPABILITY_ID,
        CapabilityContext(
            subject="",
            params={"text": text, "voice": voice or "", "rate": rate},
        ),
        state=state,
    )

    payload: Dict[str, Any] = dict(result.payload or {})
    if not result.available or not payload:
        reason = str(
            result.unavailable_reason
            or result.denied_by
            or result.error
            or "unavailable"
        )
        set_state(STATE_DENIED, reason=reason)
        return SpeechResult(
            available=False,
            reason=reason,
            state=STATE_DENIED,
            machine_note=f"SES: seslendirilemedi — {reason} (uydurma ses yok)",
        )

    name = str(payload.get("name") or "")
    playback_id = uuid.uuid4().hex
    spoken = SpeechResult(
        available=True,
        state=STATE_SPEAKING,
        engine=str(payload.get("engine") or ""),
        voice=str(payload.get("voice") or ""),
        rate=float(payload.get("rate") or 1.0),
        playback_id=playback_id,
        name=name,
        url=f"/api/speech/audio/{name}" if name else "",
        bytes=int(payload.get("bytes") or 0),
        duration_ms=payload.get("duration_ms"),
        sha256=str(payload.get("sha256") or ""),
        chars=int(payload.get("chars") or 0),
        machine_note=(
            f"SES: {payload.get('engine')} · {payload.get('bytes')} bayt · "
            f"{payload.get('duration_ms') or '?'} ms · {payload.get('chars')} karakter seslendirildi"
        ),
    )
    clear_interrupt()
    set_state(STATE_SPEAKING, last=spoken.model_dump())
    return spoken


def start_listening() -> None:
    """Dinleme başlar (göz büyür). Tek durum geçidi."""
    set_state(STATE_LISTENING)


def interrupt() -> None:
    """Araya girme: konuşma KESİLİR ve izi bırakılır (hangi hâlde kesildi)."""
    cut_from = str(_current_state().get("state") or STATE_IDLE)
    set_state(STATE_INTERRUPTED, interrupted=True, interrupted_from=cut_from)
    set_state(STATE_IDLE, interrupted=True, interrupted_from=cut_from)


def clear_interrupt() -> None:
    """Araya girme izini temizler (yeni bir konuşma başlarken)."""
    st = _current_state()
    st.pop("interrupted", None)
    st.pop("interrupted_from", None)


def stop() -> None:
    """Konuşmayı kes (C3'teki 'araya girme' için tek durum geçidi)."""
    set_state(STATE_IDLE)


async def listen(
    audio: bytes,
    *,
    suffix: str = ".wav",
    language: str = "",
    vault_locked: bool = True,
    emit: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> ListenResult:
    """Sesi METNE çevirir (tek geçit: `voice.stt.local` yeteneği).

    Kasa kuralı konuşmayla aynıdır: durum bilinmiyorsa kilitli sayılır.
    Motor yoksa uydurma transkript DÖNMEZ.
    """
    from agent_core.capabilities.base import CapabilityContext
    from agent_core.capabilities.policy import PolicyState
    from agent_core.capabilities.registry import bootstrap
    from agent_core.capabilities.runner import CapabilityRunner

    start_listening()
    registry = bootstrap()
    runner = CapabilityRunner(registry=registry, emit=emit)
    state = PolicyState(
        enabled_flags={STT_GATE: _flag(STT_GATE)},
        vault_locked=bool(vault_locked),
        rate_ok=True,
    )
    result = await runner.run(
        STT_CAPABILITY_ID,
        CapabilityContext(params={"audio": audio, "suffix": suffix, "language": language}),
        state=state,
    )

    payload: Dict[str, Any] = dict(result.payload or {})
    if not result.available or not payload:
        reason = str(result.unavailable_reason or result.denied_by or result.error or "unavailable")
        set_state(STATE_DENIED, reason=reason)
        return ListenResult(
            available=False,
            reason=reason,
            state=STATE_DENIED,
            machine_note=f"SES: duyulamadı — {reason} (uydurma transkript yok)",
        )

    transcript = str(payload.get("transcript") or "").strip()
    heard = ListenResult(
        available=True,
        state=STATE_IDLE,
        transcript=transcript,
        engine=str(payload.get("engine") or ""),
        chars=len(transcript),
        machine_note=f"SES: {payload.get('engine')} · {len(transcript)} karakter duyuldu",
    )
    set_state(STATE_IDLE, last_heard=heard.model_dump())
    return heard
