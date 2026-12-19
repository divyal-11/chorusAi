import math
import struct
import io

import numpy as np
import soundfile as sf

from app.config import Settings
from app.personas import get_persona
from app.schemas import PersonaId
from app.tts import (
    EdgeTTSService,
    _decode_mp3_to_pcm16,
    build_tts_service,
    build_tts_update_frame,
    resolve_tts_provider,
)


def test_resolve_tts_provider_falls_back_to_edge():
    assert resolve_tts_provider(Settings(tts_provider="edge")) == "edge"
    assert resolve_tts_provider(Settings(tts_provider="SARVAM")) == "sarvam"
    assert resolve_tts_provider(Settings(tts_provider="deepgram")) == "deepgram"
    assert resolve_tts_provider(Settings(tts_provider="cartesia")) == "cartesia"
    assert resolve_tts_provider(Settings(tts_provider="unknown")) == "edge"


def test_build_edge_tts_service_and_update_frame():
    settings = Settings(tts_provider="edge")
    kabir = get_persona(PersonaId.KABIR)
    aria = get_persona(PersonaId.ARIA)

    svc = build_tts_service(settings, kabir)
    assert isinstance(svc, EdgeTTSService)
    assert svc._settings.voice == "en-IN-PrabhatNeural"

    update = build_tts_update_frame(settings, aria)
    assert update.delta is not None
    assert update.delta.voice == "en-GB-SoniaNeural"


def test_decode_audio_to_pcm16_resamples_to_16k():
    sr = 24000
    t = np.linspace(0, 0.1, int(sr * 0.1), endpoint=False, dtype=np.float32)
    wave = 0.25 * np.sin(2 * math.pi * 440.0 * t)
    buf = io.BytesIO()
    sf.write(buf, wave, sr, format="WAV", subtype="PCM_16")
    pcm = _decode_mp3_to_pcm16(buf.getvalue(), 16000)
    # 0.1s at 16kHz mono s16le = 1600 samples = 3200 bytes
    assert len(pcm) == 3200
    samples = struct.unpack("<1600h", pcm)
    assert max(abs(s) for s in samples) > 1000
