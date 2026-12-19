import asyncio
import io
from dataclasses import dataclass
from typing import AsyncGenerator

import numpy as np
import soundfile as sf
from loguru import logger
from pipecat.frames.frames import (
    ErrorFrame,
    Frame,
    TTSAudioRawFrame,
    TTSStartedFrame,
    TTSStoppedFrame,
    TTSUpdateSettingsFrame,
)
from pipecat.services.cartesia.tts import CartesiaTTSSettings, CartesiaTTSService
from pipecat.services.deepgram.tts import DeepgramTTSSettings, DeepgramTTSService
from pipecat.services.sarvam.tts import SarvamTTSSettings, SarvamTTSService
from pipecat.services.settings import TTSSettings
from pipecat.services.tts_service import TTSService
from pipecat.transcriptions.language import Language

from app.config import Settings
from app.schemas import PersonaConfig, PersonaId

SUPPORTED_TTS_PROVIDERS = ("edge", "sarvam", "deepgram", "cartesia")

_EDGE_VOICES: dict[PersonaId, tuple[str, str]] = {
    PersonaId.KABIR: ("en-IN-PrabhatNeural", "en"),
    PersonaId.ARIA: ("en-GB-SoniaNeural", "en"),
    PersonaId.JOE: ("en-US-AndrewNeural", "en"),
    PersonaId.SAM: ("en-US-GuyNeural", "en"),
}

_SARVAM_VOICES: dict[PersonaId, tuple[str, str]] = {
    PersonaId.KABIR: ("kabir", "hi-IN"),
    PersonaId.ARIA: ("sophia", "en-IN"),
    PersonaId.JOE: ("aditya", "en-IN"),
    PersonaId.SAM: ("rohan", "en-IN"),
}

_DEEPGRAM_VOICES: dict[PersonaId, tuple[str, str]] = {
    PersonaId.KABIR: ("aura-2-apollo-en", "en"),
    PersonaId.ARIA: ("aura-2-thalia-en", "en"),
    PersonaId.JOE: ("aura-2-orion-en", "en"),
    PersonaId.SAM: ("aura-2-zeus-en", "en"),
}


@dataclass
class EdgeTTSSettings(TTSSettings):
    """Runtime-updatable settings for EdgeTTSService."""


def _decode_mp3_to_pcm16(mp3_bytes: bytes, target_sr: int) -> bytes:
    """Decode MP3 bytes to mono 16-bit little-endian PCM at target_sr."""
    data, src_sr = sf.read(io.BytesIO(mp3_bytes), dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)
    if len(data) == 0:
        return b""
    if src_sr != target_sr:
        out_len = max(1, int(round(len(data) * target_sr / src_sr)))
        x_old = np.arange(len(data), dtype=np.float32)
        x_new = np.linspace(0, len(data) - 1, out_len, dtype=np.float32)
        data = np.interp(x_new, x_old, data)
    return (np.clip(data, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()


class EdgeTTSService(TTSService):
    """Free, zero-API-key TTS service backed by edge-tts neural voices."""

    Settings = EdgeTTSSettings

    def __init__(
        self,
        *,
        voice: str = "hi-IN-MadhurNeural",
        sample_rate: int = 16000,
        settings: EdgeTTSSettings | None = None,
        **kwargs,
    ):
        default_settings = EdgeTTSSettings(model="edge-tts", voice=voice, language="en")
        if settings is not None:
            default_settings.apply_update(settings)
        super().__init__(sample_rate=sample_rate, settings=default_settings, **kwargs)
        self._chunk_bytes = max(640, (sample_rate * 2 * 40) // 1000)

    def can_generate_metrics(self) -> bool:
        return True

    async def run_tts(self, text: str, context_id: str) -> AsyncGenerator[Frame | None, None]:
        cleaned = text.strip()
        if not cleaned:
            return

        import edge_tts

        voice = self._settings.voice or "hi-IN-MadhurNeural"
        logger.debug(f"EdgeTTS synthesizing [{voice}]: {cleaned[:80]}")

        await self.start_ttfb_metrics()
        yield TTSStartedFrame(context_id=context_id)

        try:
            mp3_chunks: list[bytes] = []
            comm = edge_tts.Communicate(cleaned, voice)
            async for chunk in comm.stream():
                if chunk.get("type") == "audio" and chunk.get("data"):
                    mp3_chunks.append(chunk["data"])
            mp3_bytes = b"".join(mp3_chunks)
            if not mp3_bytes:
                return

            pcm = await asyncio.to_thread(_decode_mp3_to_pcm16, mp3_bytes, self.sample_rate)
            if not pcm:
                return

            await self.stop_ttfb_metrics()
            for offset in range(0, len(pcm), self._chunk_bytes):
                yield TTSAudioRawFrame(
                    audio=pcm[offset : offset + self._chunk_bytes],
                    sample_rate=self.sample_rate,
                    num_channels=1,
                    context_id=context_id,
                )
        except Exception as exc:
            logger.error(f"EdgeTTS error: {exc}")
            yield ErrorFrame(error=f"EdgeTTS synthesis failed: {exc}")
        finally:
            await self.stop_processing_metrics()
            yield TTSStoppedFrame(context_id=context_id)


def _sarvam_lang_enum(code: str) -> Language:
    return Language.HI_IN if code.startswith("hi") else Language.EN_IN


def resolve_tts_provider(settings: Settings) -> str:
    provider = (settings.tts_provider or "edge").strip().lower()
    if provider not in SUPPORTED_TTS_PROVIDERS:
        logger.warning(f"Unknown TTS_PROVIDER '{provider}'; falling back to 'edge'")
        return "edge"
    return provider


def build_tts_service(settings: Settings, persona: PersonaConfig) -> TTSService:
    """Instantiate the configured TTS service for the initial persona."""
    provider = resolve_tts_provider(settings)
    logger.info(f"Initializing TTS provider: {provider} (persona={persona.id.value})")

    if provider == "cartesia":
        return CartesiaTTSService(
            api_key=settings.cartesia_api_key,
            sample_rate=16000,
            settings=CartesiaTTSService.Settings(
                voice=persona.voice_id,
                language=persona.language,
            ),
        )

    if provider == "sarvam":
        voice, lang_code = _SARVAM_VOICES.get(persona.id, ("kabir", "hi-IN"))
        return SarvamTTSService(
            api_key=settings.sarvam_api_key,
            sample_rate=16000,
            settings=SarvamTTSSettings(
                model="bulbul:v3",
                voice=voice,
                language=_sarvam_lang_enum(lang_code),
            ),
        )

    if provider == "deepgram":
        voice, _ = _DEEPGRAM_VOICES.get(persona.id, ("aura-2-thalia-en", "en"))
        return DeepgramTTSService(
            api_key=settings.deepgram_api_key,
            sample_rate=16000,
            settings=DeepgramTTSSettings(voice=voice),
        )

    voice, lang_code = _EDGE_VOICES.get(persona.id, ("hi-IN-MadhurNeural", "hi"))
    return EdgeTTSService(
        sample_rate=16000,
        settings=EdgeTTSSettings(voice=voice, language=lang_code),
    )


def build_tts_update_frame(settings: Settings, persona: PersonaConfig) -> TTSUpdateSettingsFrame:
    """Build the provider-matched settings frame to switch voice mid-call."""
    provider = resolve_tts_provider(settings)

    if provider == "cartesia":
        return TTSUpdateSettingsFrame(
            delta=CartesiaTTSSettings(voice=persona.voice_id, language=persona.language)
        )

    if provider == "sarvam":
        voice, lang_code = _SARVAM_VOICES.get(persona.id, ("kabir", "hi-IN"))
        return TTSUpdateSettingsFrame(
            delta=SarvamTTSSettings(voice=voice, language=_sarvam_lang_enum(lang_code))
        )

    if provider == "deepgram":
        voice, _ = _DEEPGRAM_VOICES.get(persona.id, ("aura-2-thalia-en", "en"))
        return TTSUpdateSettingsFrame(delta=DeepgramTTSSettings(voice=voice))

    voice, lang_code = _EDGE_VOICES.get(persona.id, ("hi-IN-MadhurNeural", "hi"))
    return TTSUpdateSettingsFrame(
        delta=EdgeTTSSettings(voice=voice, language=lang_code)
    )
