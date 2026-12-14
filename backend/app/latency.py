import time
from typing import Awaitable, Callable

from loguru import logger
from pipecat.frames.frames import (
    Frame,
    TTSAudioRawFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

from app.schemas import LatencyEvent


class LatencyTrackerProcessor(FrameProcessor):
    """Measures time from user speech end to first TTS audio frame."""

    def __init__(
        self,
        on_metric: Callable[[LatencyEvent], Awaitable[None]] | None = None,
    ):
        super().__init__()
        self._on_metric = on_metric
        self._user_stopped_at: float | None = None
        self._turn = 0
        self.history_ms: list[float] = []

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)

        if isinstance(frame, UserStartedSpeakingFrame):
            self._user_stopped_at = None
        elif isinstance(frame, UserStoppedSpeakingFrame):
            self._user_stopped_at = time.perf_counter()
        elif isinstance(frame, TTSAudioRawFrame) and self._user_stopped_at is not None:
            elapsed_ms = round((time.perf_counter() - self._user_stopped_at) * 1000, 1)
            self._user_stopped_at = None
            self._turn += 1
            self.history_ms.append(elapsed_ms)
            logger.info(f"Turn {self._turn} speech-to-first-audio latency: {elapsed_ms} ms")
            if self._on_metric is not None:
                await self._on_metric(LatencyEvent(turn=self._turn, response_ms=elapsed_ms))

        await self.push_frame(frame, direction)
