import asyncio
import struct
from typing import Awaitable, Callable

from loguru import logger
from pipecat.frames.frames import (
    Frame,
    InputAudioRawFrame,
    TranscriptionFrame,
    UserStartedSpeakingFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

from app.schemas import SentimentLabel, SentimentResult, SentimentUpdatedEvent

_FRUSTRATED_WORDS = {
    "broken", "bug", "error", "fail", "failed", "failing", "stuck",
    "frustrated", "annoying", "wrong", "issue", "crash", "slow", "not working",
}
_HAPPY_WORDS = {
    "awesome", "great", "thanks", "thank you", "nice", "love", "cool",
    "perfect", "good", "amazing", "works", "worked", "helpful",
}
_CURIOUS_WORDS = {
    "why", "how", "what", "explain", "difference", "compare", "teach",
    "understand", "learn", "example",
}
_URGENT_WORDS = {
    "urgent", "asap", "quickly", "fast", "immediately", "today", "deadline",
    "now", "hurry",
}

_TONE_GUIDANCE: dict[SentimentLabel, str] = {
    SentimentLabel.NEUTRAL: "Keep a natural, friendly, conversational tone.",
    SentimentLabel.HAPPY: "Match the user's positive energy warmly while staying concise.",
    SentimentLabel.CURIOUS: "Be clear and encouraging, and give one concrete everyday analogy.",
    SentimentLabel.FRUSTRATED: "Be calm, reassuring, and extra direct—focus on the quickest fix first.",
    SentimentLabel.URGENT: "Be crisp and action-oriented; lead immediately with the direct answer.",
}


def compute_pcm_rms(pcm_bytes: bytes) -> float:
    """Compute normalized RMS energy (0.0 to 1.0) from 16-bit signed mono PCM bytes."""
    sample_count = len(pcm_bytes) // 2
    if sample_count == 0:
        return 0.0
    samples = struct.unpack(f"<{sample_count}h", pcm_bytes[: sample_count * 2])
    mean_sq = sum(s * s for s in samples) / sample_count
    rms = (mean_sq ** 0.5) / 32768.0
    return min(1.0, round(rms, 4))


def analyze_sentiment(transcript: str, audio_rms: float | None = None) -> SentimentResult:
    """Fuse lightweight text cues with optional audio RMS energy."""
    text = transcript.lower().strip()
    source = "audio_text_hybrid" if audio_rms is not None else "text_only"

    scores: dict[SentimentLabel, float] = {
        SentimentLabel.FRUSTRATED: 0.0,
        SentimentLabel.URGENT: 0.0,
        SentimentLabel.HAPPY: 0.0,
        SentimentLabel.CURIOUS: 0.0,
    }

    for phrase in _FRUSTRATED_WORDS:
        if phrase in text:
            scores[SentimentLabel.FRUSTRATED] += 0.35
    for phrase in _URGENT_WORDS:
        if phrase in text:
            scores[SentimentLabel.URGENT] += 0.35
    for phrase in _HAPPY_WORDS:
        if phrase in text:
            scores[SentimentLabel.HAPPY] += 0.35
    for phrase in _CURIOUS_WORDS:
        if phrase in text:
            scores[SentimentLabel.CURIOUS] += 0.25

    if "?" in text:
        scores[SentimentLabel.CURIOUS] += 0.2

    # High vocal intensity reinforces urgent or frustrated cues; gentle voice supports calm/happy
    if audio_rms is not None:
        if audio_rms >= 0.18:
            scores[SentimentLabel.URGENT] += 0.15
            scores[SentimentLabel.FRUSTRATED] += 0.1
        elif audio_rms <= 0.04 and scores[SentimentLabel.FRUSTRATED] == 0:
            scores[SentimentLabel.CURIOUS] += 0.05

    best_label = max(scores, key=lambda k: scores[k])
    best_score = scores[best_label]

    if best_score < 0.25:
        label = SentimentLabel.NEUTRAL
        confidence = 0.7
    else:
        label = best_label
        confidence = min(0.95, round(0.5 + best_score * 0.5, 2))

    return SentimentResult(
        label=label,
        confidence=confidence,
        tone_guidance=_TONE_GUIDANCE[label],
        source=source,
    )


class SentimentProcessor(FrameProcessor):
    """Runs non-blocking hybrid sentiment detection without delaying audio frames."""

    def __init__(
        self,
        on_sentiment: Callable[[SentimentUpdatedEvent], Awaitable[None]] | None = None,
    ):
        super().__init__()
        self._on_sentiment = on_sentiment
        self._rms_samples: list[float] = []
        self._bg_tasks: set[asyncio.Task[None]] = set()
        self.latest_sentiment: SentimentResult | None = None

    def _schedule_analysis(self, text: str, avg_rms: float | None) -> None:
        async def _run() -> None:
            result = analyze_sentiment(text, audio_rms=avg_rms)
            self.latest_sentiment = result
            logger.debug(
                f"Background sentiment: {result.label.value} "
                f"({result.confidence}, source={result.source})"
            )
            if self._on_sentiment is not None:
                await self._on_sentiment(SentimentUpdatedEvent(sentiment=result))

        task = asyncio.create_task(_run())
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)

        if isinstance(frame, UserStartedSpeakingFrame):
            self._rms_samples.clear()
        elif isinstance(frame, InputAudioRawFrame) and frame.audio:
            # Cap sample buffer so long pauses never grow unbounded
            if len(self._rms_samples) < 150:
                self._rms_samples.append(compute_pcm_rms(frame.audio))
        elif isinstance(frame, TranscriptionFrame) and frame.text.strip():
            avg_rms = (
                round(sum(self._rms_samples) / len(self._rms_samples), 4)
                if self._rms_samples
                else None
            )
            self._schedule_analysis(frame.text, avg_rms)

        await self.push_frame(frame, direction)
