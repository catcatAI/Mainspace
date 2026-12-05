import pytest

from runtime.audio import AudioError, AudioMixer, MockAudioSink
from runtime.presentation import AssetRef, AudioCue, AudioPolicy

HASH = "c" * 64


def cue(name, category="ui", priority=0, gain=1.0):
    asset = AssetRef(name, HASH, "audio/wav", 128, duration_ms=100)
    return AudioCue(name, asset, category, priority=priority, gain=gain)


def test_mock_audio_sink_never_needs_a_device():
    sink = MockAudioSink(max_voices=2)
    mixer = AudioMixer(AudioPolicy(max_voices=2), sink)
    result = mixer.play(cue("click"))
    assert result["ok"] is True
    assert len(sink.voices) == 1
    assert mixer.stop(result["voice_id"]) is True
    assert sink.played_count == 1 and sink.stopped_count == 1


def test_muted_policy_prevents_voice_creation():
    mixer = AudioMixer(AudioPolicy(muted=True))
    assert mixer.play(cue("muted")) == {"ok": False, "reason": "muted"}
    assert mixer.stats()["active_voices"] == 0


def test_voice_budget_rejects_lower_priority_and_preempts_for_higher_priority():
    mixer = AudioMixer(AudioPolicy(max_voices=1), MockAudioSink(max_voices=1))
    first = mixer.play(cue("ambient", "ambience", priority=1))
    rejected = mixer.play(cue("click", priority=0))
    assert rejected["reason"] == "voice budget exhausted"
    replacement = mixer.play(cue("warning", priority=10))
    assert replacement["ok"] is True
    assert mixer.stats()["active_voices"] == 1
    assert mixer.stats()["stopped_count"] == 1


def test_speech_ducks_music_and_master_gain_is_applied():
    mixer = AudioMixer(AudioPolicy(master_gain=0.5, ducking_enabled=True))
    music = mixer.play(cue("music", "music", gain=0.8))
    speech = mixer.play(cue("speech", "speech", gain=1.0))
    voices = {voice.cue.category: voice for voice in mixer.sink.voices}
    assert voices["music"].effective_gain == pytest.approx(0.1)
    assert voices["speech"].effective_gain == pytest.approx(0.5)


def test_stop_all_releases_every_mock_voice():
    mixer = AudioMixer(AudioPolicy(max_voices=4))
    mixer.play(cue("one"))
    mixer.play(cue("two"))
    assert mixer.stop_all() == 2
    assert mixer.stats()["active_voices"] == 0


def test_ducking_is_not_compounded_and_releases_when_speech_stops():
    mixer = AudioMixer(AudioPolicy(ducking_enabled=True))
    music = mixer.play(cue("music", "music", gain=0.8))
    speech = mixer.play(cue("speech", "speech"))
    speech2 = mixer.play(cue("speech2", "speech"))
    voices = {voice.voice_id: voice for voice in mixer.sink.voices}
    assert voices[music["voice_id"]].effective_gain == pytest.approx(0.2)
    mixer.stop(speech["voice_id"])
    assert next(v for v in mixer.sink.voices if v.voice_id == music["voice_id"]).effective_gain == pytest.approx(0.2)
    mixer.stop(speech2["voice_id"])
    voices = {voice.voice_id: voice for voice in mixer.sink.voices}
    assert voices[music["voice_id"]].effective_gain == pytest.approx(0.8)
