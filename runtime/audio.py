"""Policy-driven audio mixer simulation with a mock sink only.

No sound device, microphone, OS audio server, or external process is accessed.
"""
from __future__ import annotations

from dataclasses import dataclass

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
        self._voices: dict[str, AudioVoice] = {}
        self.played_count = 0
        self.stopped_count = 0

    @property
    def voices(self) -> tuple[AudioVoice, ...]:
        return tuple(self._voices.values())

    def start(self, voice: AudioVoice) -> None:
        if voice.voice_id in self._voices:
            raise AudioError("voice ID already active")
        if len(self._voices) >= self.max_voices:
            raise AudioError("mock sink voice capacity exceeded")
        self._voices[voice.voice_id] = voice
        self.played_count += 1

    def update(self, voice: AudioVoice) -> None:
        if voice.voice_id not in self._voices:
            raise AudioError("cannot update an inactive voice")
        self._voices[voice.voice_id] = voice

    def stop(self, voice_id: str) -> bool:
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
        voice = AudioVoice(voice_id, cue, gain)
        self.sink.start(voice)
        self._refresh_ducking()
        effective = next(item.effective_gain for item in self.sink.voices if item.voice_id == voice_id)
        return {"ok": True, "voice_id": voice_id, "effective_gain": effective}

    def stop(self, voice_id: str) -> bool:
        stopped = self.sink.stop(voice_id)
        if stopped:
            self._refresh_ducking()
        return stopped

    def stop_all(self) -> int:
        voice_ids = [voice.voice_id for voice in self.sink.voices]
        return sum(1 for voice_id in voice_ids if self.sink.stop(voice_id))

    def stats(self) -> dict[str, int | bool]:
        return {
            "active_voices": len(self.sink.voices),
            "max_voices": self.policy.max_voices,
            "played_count": self.sink.played_count,
            "stopped_count": self.sink.stopped_count,
            "muted": self.policy.muted,
        }


__all__ = ["AudioError", "AudioVoice", "MockAudioSink", "AudioMixer"]
