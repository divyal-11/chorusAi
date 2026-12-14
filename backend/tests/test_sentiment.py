import asyncio
import struct

from pipecat.frames.frames import (
    InputAudioRawFrame,
    TranscriptionFrame,
    UserStartedSpeakingFrame,
)
from pipecat.processors.frame_processor import FrameDirection

from app.schemas import SentimentLabel, SentimentUpdatedEvent
from app.sentiment import SentimentProcessor, analyze_sentiment, compute_pcm_rms


def test_compute_pcm_rms_silence_and_loud():
    silence = struct.pack("<4h", 0, 0, 0, 0)
    loud = struct.pack("<4h", 16384, -16384, 16384, -16384)
    assert compute_pcm_rms(silence) == 0.0
    assert 0.45 <= compute_pcm_rms(loud) <= 0.55


def test_analyze_sentiment_detects_frustrated_and_curious():
    frustrated = analyze_sentiment("This bug keeps failing and is broken!", audio_rms=0.22)
    assert frustrated.label == SentimentLabel.FRUSTRATED
    assert frustrated.source == "audio_text_hybrid"
    assert frustrated.confidence >= 0.6

    curious = analyze_sentiment("How does ChromaDB work?")
    assert curious.label == SentimentLabel.CURIOUS
    assert curious.source == "text_only"


def test_analyze_sentiment_neutral_fallback():
    neutral = analyze_sentiment("Okay, go ahead.")
    assert neutral.label == SentimentLabel.NEUTRAL


async def test_sentiment_processor_runs_non_blocking():
    events: list[SentimentUpdatedEvent] = []

    async def on_sentiment(event: SentimentUpdatedEvent) -> None:
        events.append(event)

    processor = SentimentProcessor(on_sentiment=on_sentiment)

    async def noop_push(frame, direction=FrameDirection.DOWNSTREAM):
        pass

    processor.push_frame = noop_push  # type: ignore[method-assign]

    loud_pcm = struct.pack("<8h", *([12000] * 8))
    await processor.process_frame(UserStartedSpeakingFrame(), FrameDirection.DOWNSTREAM)
    await processor.process_frame(
        InputAudioRawFrame(audio=loud_pcm, sample_rate=16000, num_channels=1),
        FrameDirection.DOWNSTREAM,
    )
    await processor.process_frame(
        TranscriptionFrame(text="Thanks, that worked great!", user_id="u1", timestamp="0"),
        FrameDirection.DOWNSTREAM,
    )
    # Give background asyncio task a tick to finish
    await asyncio.sleep(0.02)

    assert len(events) == 1
    assert events[0].sentiment.label == SentimentLabel.HAPPY
    assert events[0].sentiment.source == "audio_text_hybrid"
