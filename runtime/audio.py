"""Deterministic, bounded audio engine with an in-memory sink only.

No sound device, microphone, OS audio server, decoder, wall-clock timer,
thread, or external process is accessed.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from hashlib import sha256
from threading import RLock

from runtime.audio_contracts import (
    AudioBuffer, AudioClockSnapshot, AudioContractError,
    AudioDeviceLifecycleResult, AudioDeviceRef, AudioDeviceState,
    AudioFormat, AudioReceipt, AudioReceiptStatus, AudioStreamRef,
)
from runtime.presentation import AudioCue, AudioPolicy


class AudioError(ValueError):
    pass


@dataclass(frozen=True)
class AudioVoice:
    voice_id: str
    cue: AudioCue
    effective_gain: float


class MockAudioSink:
    """In-memory sink used for deterministic policy tests."""

    def __init__(self, max_voices: int = 32) -> None:
        if not 1 <= max_voices <= 256:
            raise AudioError("mock sink max_voices must be between 1 and 256")
        self.max_voices = max_voices
        self._lock = RLock()
        self._voices: dict[str, AudioVoice] = {}
        self.played_count = 0
        self.stopped_count = 0

    @property
    def voices(self) -> tuple[AudioVoice, ...]:
        with self._lock:
            return tuple(self._voices.values())

    def start(self, voice: AudioVoice) -> None:
        with self._lock:
            if voice.voice_id in self._voices:
                raise AudioError("voice ID already active")
            if len(self._voices) >= self.max_voices:
                raise AudioError("mock sink voice capacity exceeded")
            self._voices[voice.voice_id] = voice
            self.played_count += 1

    def update(self, voice: AudioVoice) -> None:
        with self._lock:
            if voice.voice_id not in self._voices:
                raise AudioError("cannot update an inactive voice")
            self._voices[voice.voice_id] = voice

    def stop(self, voice_id: str) -> bool:
        with self._lock:
            if self._voices.pop(voice_id, None) is None:
                return False
            self.stopped_count += 1
            return True


class AudioMixer:
    """Bounded priority/focus policy simulation; output is a MockAudioSink."""

    def __init__(self, policy: AudioPolicy | None = None,
                 sink: MockAudioSink | None = None) -> None:
        self.policy = policy or AudioPolicy()
        self.sink = sink or MockAudioSink(self.policy.max_voices)
        if self.sink.max_voices < self.policy.max_voices:
            raise AudioError("mock sink capacity is below the audio policy limit")
        self._next_voice = 0
        self._lock = RLock()

    def _refresh_ducking(self) -> None:
        speech_active = self.policy.ducking_enabled and any(
            voice.cue.category == "speech" for voice in self.sink.voices
        )
        for voice in tuple(self.sink.voices):
            duck = speech_active and voice.cue.category in {"music", "ambience"}
            factor = 0.25 if duck else 1.0
            self.sink.update(AudioVoice(
                voice.voice_id, voice.cue,
                voice.cue.gain * self.policy.master_gain * factor,
            ))

    def play(self, cue: AudioCue) -> dict[str, object]:
        with self._lock:
            return self._play_locked(cue)

    def _play_locked(self, cue: AudioCue) -> dict[str, object]:
        if not isinstance(cue, AudioCue):
            raise AudioError("play requires an AudioCue")
        if self.policy.muted:
            return {"ok": False, "reason": "muted"}
        active = list(self.sink.voices)
        if len(active) >= self.policy.max_voices:
            weakest = min(active, key=lambda voice: (voice.cue.priority, voice.voice_id))
            if cue.priority <= weakest.cue.priority:
                return {"ok": False, "reason": "voice budget exhausted"}
            self.sink.stop(weakest.voice_id)
        self._next_voice += 1
        voice_id = f"voice:{self._next_voice}"
        gain = cue.gain * self.policy.master_gain
        self.sink.start(AudioVoice(voice_id, cue, gain))
        self._refresh_ducking()
        effective = next(item.effective_gain for item in self.sink.voices if item.voice_id == voice_id)
        return {"ok": True, "voice_id": voice_id, "effective_gain": effective}

    def stop(self, voice_id: str) -> bool:
        with self._lock:
            return self._stop_locked(voice_id)

    def _stop_locked(self, voice_id: str) -> bool:
        stopped = self.sink.stop(voice_id)
        if stopped:
            self._refresh_ducking()
        return stopped

    def stop_all(self) -> int:
        with self._lock:
            voice_ids = [voice.voice_id for voice in self.sink.voices]
            return sum(1 for voice_id in voice_ids if self.sink.stop(voice_id))

    def stats(self) -> dict[str, int | bool]:
        with self._lock:
            return {
                "active_voices": len(self.sink.voices),
                "max_voices": self.policy.max_voices,
                "played_count": self.sink.played_count,
                "stopped_count": self.sink.stopped_count,
                "muted": self.policy.muted,
            }


@dataclass
class _StreamState:
    ref: AudioStreamRef
    audio_format: AudioFormat
    queue: deque[AudioBuffer] = field(default_factory=deque)
    queued_frames: int = 0
    next_sequence: int = 1
    next_frame: int = 0
    consumed_frames: int = 0
    underrun_frames: int = 0
    overrun_frames: int = 0
    paused: bool = False
    recent_buffers: dict[int, tuple[object, ...]] = field(default_factory=dict)
    closed: bool = False


@dataclass(frozen=True)
class AudioAdvanceResult:
    requested_frames: int
    consumed_frames: int
    underrun_frames: int
    clock: AudioClockSnapshot


class AudioEngine:
    """Single-owner, lock-serialized stream engine above AudioMixer/MockAudioSink."""

    MAX_QUEUE_FRAMES = 524288
    MAX_QUEUE_BUFFERS = 64
    MAX_STREAMS = 64
    MAX_STREAM_IDENTITIES = 256

    def __init__(self, policy: AudioPolicy | None = None,
                 sink: MockAudioSink | None = None, *, device_id: str = "mock-output",
                 queue_limit_frames: int = 262144, output_sample_rate: int = 48000) -> None:
        if isinstance(queue_limit_frames, bool) or not isinstance(queue_limit_frames, int) or not 1 <= queue_limit_frames <= self.MAX_QUEUE_FRAMES:
            raise AudioError("queue_limit_frames outside supported range")
        if isinstance(output_sample_rate, bool) or not isinstance(output_sample_rate, int) or output_sample_rate not in {8000, 16000, 22050, 24000, 32000, 44100, 48000, 96000}:
            raise AudioError("unsupported output sample rate")
        self._lock = RLock()
        self._output_sample_rate = output_sample_rate
        self.mixer = AudioMixer(policy, sink)
        self._device = AudioDeviceRef(device_id, 1)
        self._device_state = AudioDeviceState.AVAILABLE
        self._device_generation = 1
        self._stream_generation: dict[str, int] = {}
        self._streams: dict[str, _StreamState] = {}
        self._queue_limit_frames = queue_limit_frames
        self._clock_id = f"{device_id}:clock"
        self._clock_frames = 0
        self._clock_revision = 0

    @property
    def device(self) -> AudioDeviceRef:
        with self._lock:
            return self._device

    @property
    def device_state(self) -> AudioDeviceState:
        with self._lock:
            return self._device_state

    def clock_snapshot(self) -> AudioClockSnapshot:
        with self._lock:
            return AudioClockSnapshot(
                self._clock_id, self._clock_frames, self._output_sample_rate, self._clock_revision
            )

    def open_stream(self, stream_id: str, audio_format: AudioFormat,
                    *, device: AudioDeviceRef | None = None) -> AudioStreamRef:
        try:
            if not isinstance(audio_format, AudioFormat):
                raise AudioError("open_stream requires an AudioFormat")
            with self._lock:
                selected = device or self._device
                if self._device_state is not AudioDeviceState.AVAILABLE or selected != self._device:
                    raise AudioError("device is unavailable or stale")
                current = self._streams.get(stream_id)
                if current is not None and not current.closed:
                    raise AudioError("stream is already open")
                if sum(not item.closed for item in self._streams.values()) >= self.MAX_STREAMS:
                    raise AudioError("audio stream capacity exceeded")
                if current is None and len(self._stream_generation) >= self.MAX_STREAM_IDENTITIES:
                    raise AudioError("audio stream identity history capacity exceeded")
                if audio_format.sample_rate != self._output_sample_rate:
                    raise AudioError("stream sample rate must match the negotiated mock output clock")
                generation = self._stream_generation.get(stream_id, 0) + 1
                ref = AudioStreamRef(stream_id, generation, selected)
                self._stream_generation[stream_id] = generation
                self._streams[stream_id] = _StreamState(ref, audio_format)
                return ref
        except AudioContractError as exc:
            raise AudioError(str(exc)) from exc

    def close_stream(self, stream: AudioStreamRef) -> bool:
        with self._lock:
            state = self._streams.get(stream.stream_id)
            if state is None or state.ref != stream or state.closed:
                return False
            state.closed = True
            state.queue.clear()
            state.queued_frames = 0
            return True

    def enqueue(self, buffer: AudioBuffer) -> AudioReceipt:
        if not isinstance(buffer, AudioBuffer):
            raise AudioError("enqueue requires an AudioBuffer")
        with self._lock:
            state = self._streams.get(buffer.stream.stream_id)
            if self._device_state is not AudioDeviceState.AVAILABLE or buffer.device != self._device:
                return AudioReceipt(AudioReceiptStatus.STALE, buffer.stream, buffer.sequence,
                                    state.queued_frames if state else 0, "device generation is stale")
            if state is None or state.closed or state.ref != buffer.stream:
                return AudioReceipt(AudioReceiptStatus.STALE, buffer.stream, buffer.sequence, 0,
                                    "stream generation is stale")
            if buffer.audio_format != state.audio_format:
                return AudioReceipt(AudioReceiptStatus.REJECTED, buffer.stream, buffer.sequence,
                                    state.queued_frames, "format does not match negotiated stream format")
            if buffer.sequence < state.next_sequence:
                prior = state.recent_buffers.get(buffer.sequence)
                if prior is None:
                    return AudioReceipt(AudioReceiptStatus.STALE, buffer.stream, buffer.sequence,
                                        state.queued_frames, "replay is older than retained receipt history")
                fingerprint = self._buffer_fingerprint(buffer)
                status = AudioReceiptStatus.DUPLICATE if prior == fingerprint else AudioReceiptStatus.REJECTED
                reason = "exact buffer replay" if status is AudioReceiptStatus.DUPLICATE else "conflicting buffer replay"
                return AudioReceipt(status, buffer.stream, buffer.sequence, state.queued_frames, reason)
            if buffer.sequence != state.next_sequence or buffer.start_frame != state.next_frame:
                return AudioReceipt(AudioReceiptStatus.REJECTED, buffer.stream, buffer.sequence,
                                    state.queued_frames, "sequence or frame range is not contiguous")
            total_queued = sum(item.queued_frames for item in self._streams.values() if not item.closed)
            if len(state.queue) >= self.MAX_QUEUE_BUFFERS or total_queued + buffer.frame_count > self._queue_limit_frames:
                state.overrun_frames += buffer.frame_count
                return AudioReceipt(AudioReceiptStatus.BACKPRESSURE, buffer.stream, buffer.sequence,
                                    state.queued_frames, "bounded audio queue is full")
            state.queue.append(buffer)
            state.recent_buffers[buffer.sequence] = self._buffer_fingerprint(buffer)
            if len(state.recent_buffers) > 256:
                del state.recent_buffers[min(state.recent_buffers)]
            state.queued_frames += buffer.frame_count
            state.next_sequence += 1
            state.next_frame += buffer.frame_count
            return AudioReceipt(AudioReceiptStatus.ACCEPTED, buffer.stream, buffer.sequence,
                                state.queued_frames)

    @staticmethod
    def _buffer_fingerprint(buffer: AudioBuffer) -> tuple[object, ...]:
        return (
            buffer.device, buffer.stream, buffer.sequence, buffer.start_frame,
            buffer.frame_count, buffer.audio_format, sha256(buffer.samples).digest(),
        )

    def pause_stream(self, stream: AudioStreamRef) -> bool:
        with self._lock:
            state = self._streams.get(stream.stream_id)
            if state is None or state.ref != stream or state.closed:
                return False
            state.paused = True
            return True

    def resume_stream(self, stream: AudioStreamRef) -> bool:
        with self._lock:
            state = self._streams.get(stream.stream_id)
            if state is None or state.ref != stream or state.closed:
                return False
            state.paused = False
            return True

    def advance_frames(self, frames: int) -> AudioAdvanceResult:
        if isinstance(frames, bool) or not isinstance(frames, int) or not 1 <= frames <= self.MAX_QUEUE_FRAMES:
            raise AudioError("advance frame count outside supported range")
        with self._lock:
            if self._device_state is not AudioDeviceState.AVAILABLE:
                raise AudioError("cannot advance clock while device is lost")
            # Every active stream advances over the same output frame interval.
            # Result counters aggregate stream frames; the clock advances once.
            consumed_total = 0
            underrun_total = 0
            for state in self._streams.values():
                if state.closed or state.paused:
                    continue
                remaining = frames
                stream_consumed = 0
                while state.queue and remaining > 0:
                    head = state.queue[0]
                    take = min(head.frame_count, remaining)
                    state.consumed_frames += take
                    state.queued_frames -= take
                    stream_consumed += take
                    remaining -= take
                    if take == head.frame_count:
                        state.queue.popleft()
                    else:
                        suffix_frames = head.frame_count - take
                        suffix_bytes = head.audio_format.byte_length(suffix_frames)
                        frame_bytes = head.audio_format.bytes_per_frame
                        state.queue[0] = AudioBuffer(
                            head.device, head.stream, head.sequence, head.start_frame + take,
                            suffix_frames, head.audio_format,
                            head.samples[take * frame_bytes:take * frame_bytes + suffix_bytes],
                        )
                        break
                stream_underrun = frames - stream_consumed
                state.underrun_frames += stream_underrun
                consumed_total += stream_consumed
                underrun_total += stream_underrun
            self._clock_frames += frames
            self._clock_revision += 1
            result = AudioAdvanceResult(
                frames, consumed_total, underrun_total,
                AudioClockSnapshot(self._clock_id, self._clock_frames, self._output_sample_rate, self._clock_revision),
            )
            return result

    def stream_stats(self, stream: AudioStreamRef) -> dict[str, int | bool]:
        with self._lock:
            state = self._streams.get(stream.stream_id)
            if state is None or state.ref != stream:
                raise AudioError("stale or foreign stream reference")
            return {
                "queued_frames": state.queued_frames,
                "consumed_frames": state.consumed_frames,
                "underrun_frames": state.underrun_frames,
                "overrun_frames": state.overrun_frames,
                "paused": state.paused,
                "next_sequence": state.next_sequence,
                "next_frame": state.next_frame,
                "closed": state.closed,
            }

    def lose_device(self, *, device: AudioDeviceRef | None = None) -> AudioDeviceLifecycleResult:
        with self._lock:
            selected = device or self._device
            if selected != self._device or self._device_state is AudioDeviceState.LOST:
                return AudioDeviceLifecycleResult(AudioDeviceState.LOST, selected, "stale or already lost")
            old = self._device
            self._device_state = AudioDeviceState.LOST
            self._device_generation += 1
            for state in self._streams.values():
                state.closed = True
                state.queue.clear()
                state.queued_frames = 0
            self.mixer.stop_all()
            return AudioDeviceLifecycleResult(AudioDeviceState.LOST, old, "device generation revoked")

    def recover_device(self) -> AudioDeviceLifecycleResult:
        with self._lock:
            if self._device_state is not AudioDeviceState.LOST:
                return AudioDeviceLifecycleResult(self._device_state, self._device, "device is not lost")
            self._device = AudioDeviceRef(self._device.device_id, self._device_generation)
            self._device_state = AudioDeviceState.AVAILABLE
            return AudioDeviceLifecycleResult(AudioDeviceState.AVAILABLE, self._device, "fresh generation; streams must reopen")

    def latency_frames(self, stream: AudioStreamRef) -> int:
        return int(self.stream_stats(stream)["queued_frames"])

    def latency_ms(self, stream: AudioStreamRef) -> float:
        with self._lock:
            state = self._streams.get(stream.stream_id)
            if state is None or state.ref != stream:
                raise AudioError("stale or foreign stream reference")
            return state.queued_frames * 1000.0 / state.audio_format.sample_rate


__all__ = [
    "AudioError", "AudioVoice", "MockAudioSink", "AudioMixer",
    "AudioEngine", "AudioAdvanceResult",
]
