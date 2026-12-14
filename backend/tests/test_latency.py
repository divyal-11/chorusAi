import asyncio

from pipecat.frames.frames import (
    TTSAudioRawFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.processors.frame_processor import FrameDirection

from app.latency import LatencyTrackerProcessor
from app.schemas import LatencyEvent


async def test_latency_tracker_measures_turn_and_resets():
    recorded: list[LatencyEvent] = []
    pushed: list[object] = []

    async def on_metric(event: LatencyEvent) -> None:
        recorded.append(event)

    tracker = LatencyTrackerProcessor(on_metric=on_metric)

    async def capture_push(frame, direction=FrameDirection.DOWNSTREAM):
        pushed.append(frame)

    tracker.push_frame = capture_push  # type: ignore[method-assign]

    await tracker.process_frame(UserStartedSpeakingFrame(), FrameDirection.DOWNSTREAM)
    await tracker.process_frame(UserStoppedSpeakingFrame(), FrameDirection.DOWNSTREAM)
    await asyncio.sleep(0.02)

    audio = TTSAudioRawFrame(audio=b"\x00\x00", sample_rate=16000, num_channels=1)
    await tracker.process_frame(audio, FrameDirection.DOWNSTREAM)
    # Second chunk in same turn must not emit a duplicate latency metric
    await tracker.process_frame(audio, FrameDirection.DOWNSTREAM)

    assert len(recorded) == 1
    assert recorded[0].turn == 1
    assert recorded[0].response_ms >= 10.0
    assert len(tracker.history_ms) == 1
    assert len(pushed) == 4


async def test_latency_tracker_ignores_audio_without_user_stop():
    recorded: list[LatencyEvent] = []

    async def on_metric(event: LatencyEvent) -> None:
        recorded.append(event)

    tracker = LatencyTrackerProcessor(on_metric=on_metric)

    async def noop_push(frame, direction=FrameDirection.DOWNSTREAM):
        pass

    tracker.push_frame = noop_push  # type: ignore[method-assign]

    await tracker.process_frame(UserStartedSpeakingFrame(), FrameDirection.DOWNSTREAM)
    audio = TTSAudioRawFrame(audio=b"\x00\x00", sample_rate=16000, num_channels=1)
    await tracker.process_frame(audio, FrameDirection.DOWNSTREAM)

    assert recorded == []
