"""Typed, bounded contracts for the deterministic in-memory audio engine.

This module deliberately has no operating-system audio, device, decoder, or
wall-clock dependencies. Frame time advances only through explicit calls.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class AudioContractError(ValueError):
    pass


class AudioReceiptStatus(str, Enum):
    ACCEPTED = "accepted"
    DUPLICATE = "duplicate"
    BACKPRESSURE = "backpressure"
    STALE = "stale"
    REJECTED = "rejected"


class AudioDeviceState(str, Enum):
    AVAILABLE = "available"
    LOST = "lost"


_SAMPLE_BYTES = {"s16le": 2, "s24le": 3, "s32le": 4, "f32le": 4}
_CHANNEL_LAYOUTS = {
    "mono": 1,
    "stereo": 2,
    "2.1": 3,
    "quad": 4,
    "5.1": 6,
    "7.1": 8,
}
_SAMPLE_RATES = {8000, 16000, 22050, 24000, 32000, 44100, 48000, 96000}
_MAX_BUFFER_FRAMES = 262144
_MAX_BUFFER_BYTES = 8 * 1024 * 1024
_MAX_COUNTER = (1 << 63) - 1


def _identity(value: str, field: str) -> None:
    if not isinstance(value, str) or not value.strip() or len(value) > 128:
        raise AudioContractError(f"{field} must be a non-empty string of at most 128 characters")


def _generation(value: int, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= _MAX_COUNTER:
        raise AudioContractError(f"{field} must be a positive integer")


@dataclass(frozen=True)
class AudioDeviceRef:
    device_id: str
    generation: int
    owner_id: str = "mock-audio-engine"
    owner_generation: int = 1

    def __post_init__(self) -> None:
        _identity(self.device_id, "device_id")
        _identity(self.owner_id, "owner_id")
        _generation(self.generation, "device generation")
        _generation(self.owner_generation, "owner_generation")


@dataclass(frozen=True)
class AudioStreamRef:
    stream_id: str
    generation: int
    device: AudioDeviceRef

    def __post_init__(self) -> None:
        _identity(self.stream_id, "stream_id")
        _generation(self.generation, "stream generation")
        if not isinstance(self.device, AudioDeviceRef):
            raise AudioContractError("stream requires an AudioDeviceRef")


@dataclass(frozen=True)
class AudioFormat:
    sample_rate: int
    sample_format: str
    channel_layout: str

    def __post_init__(self) -> None:
        if isinstance(self.sample_rate, bool) or not isinstance(self.sample_rate, int) or self.sample_rate not in _SAMPLE_RATES:
            raise AudioContractError("unsupported sample rate")
        if not isinstance(self.sample_format, str) or self.sample_format not in _SAMPLE_BYTES:
            raise AudioContractError("unsupported sample format")
        if not isinstance(self.channel_layout, str) or self.channel_layout not in _CHANNEL_LAYOUTS:
            raise AudioContractError("unsupported channel layout")

    @property
    def bytes_per_frame(self) -> int:
        return _SAMPLE_BYTES[self.sample_format] * _CHANNEL_LAYOUTS[self.channel_layout]

    def byte_length(self, frames: int) -> int:
        if isinstance(frames, bool) or not isinstance(frames, int) or not 1 <= frames <= _MAX_BUFFER_FRAMES:
            raise AudioContractError("frame count is outside the supported buffer range")
        result = frames * self.bytes_per_frame
        if result > _MAX_BUFFER_BYTES:
            raise AudioContractError("audio buffer exceeds byte limit")
        return result


@dataclass(frozen=True)
class AudioClockSnapshot:
    clock_id: str
    frame_position: int
    sample_rate: int
    revision: int

    def __post_init__(self) -> None:
        _identity(self.clock_id, "clock_id")
        for value, field in ((self.frame_position, "frame_position"), (self.revision, "revision")):
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= _MAX_COUNTER:
                raise AudioContractError(f"{field} must be a non-negative integer")
        if isinstance(self.sample_rate, bool) or not isinstance(self.sample_rate, int) or self.sample_rate not in _SAMPLE_RATES:
            raise AudioContractError("unsupported clock sample rate")


@dataclass(frozen=True)
class AudioBuffer:
    device: AudioDeviceRef
    stream: AudioStreamRef
    sequence: int
    start_frame: int
    frame_count: int
    audio_format: AudioFormat
    samples: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.device, AudioDeviceRef) or not isinstance(self.stream, AudioStreamRef):
            raise AudioContractError("buffer requires exact device and stream references")
        if self.stream.device != self.device:
            raise AudioContractError("buffer device does not match stream device")
        for value, field in ((self.sequence, "sequence"), (self.start_frame, "start_frame")):
            if isinstance(value, bool) or not isinstance(value, int) or not (1 if field == "sequence" else 0) <= value <= _MAX_COUNTER:
                raise AudioContractError(f"{field} is outside the valid range")
        if not isinstance(self.audio_format, AudioFormat):
            raise AudioContractError("buffer requires an AudioFormat")
        expected = self.audio_format.byte_length(self.frame_count)
        if self.start_frame + self.frame_count > _MAX_COUNTER:
            raise AudioContractError("buffer frame range exceeds the counter limit")
        if not isinstance(self.samples, bytes) or len(self.samples) != expected:
            raise AudioContractError("sample block length does not match format and frame count")


@dataclass(frozen=True)
class AudioReceipt:
    status: AudioReceiptStatus
    stream: AudioStreamRef
    sequence: int
    queued_frames: int
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.status, AudioReceiptStatus) or not isinstance(self.stream, AudioStreamRef):
            raise AudioContractError("invalid audio receipt status or stream")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or not 1 <= self.sequence <= _MAX_COUNTER:
            raise AudioContractError("receipt sequence must be positive")
        if isinstance(self.queued_frames, bool) or not isinstance(self.queued_frames, int) or not 0 <= self.queued_frames <= _MAX_COUNTER:
            raise AudioContractError("queued_frames must be non-negative")


@dataclass(frozen=True)
class AudioDeviceLifecycleResult:
    state: AudioDeviceState
    device: AudioDeviceRef
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.state, AudioDeviceState) or not isinstance(self.device, AudioDeviceRef):
            raise AudioContractError("invalid device lifecycle result")


__all__ = [
    "AudioContractError", "AudioReceiptStatus", "AudioDeviceState",
    "AudioDeviceRef", "AudioStreamRef", "AudioFormat", "AudioClockSnapshot",
    "AudioBuffer", "AudioReceipt", "AudioDeviceLifecycleResult",
]
