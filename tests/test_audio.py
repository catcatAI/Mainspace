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


def _buffer(device, stream, audio_format, sequence, start, frames):
    from runtime.audio_contracts import AudioBuffer
    return AudioBuffer(device, stream, sequence, start, frames, audio_format,
                       bytes(audio_format.byte_length(frames)))


def test_audio_engine_negotiates_exact_stream_and_bounds_queue():
    from runtime.audio import AudioEngine
    from runtime.audio_contracts import AudioFormat, AudioReceiptStatus
    engine = AudioEngine(queue_limit_frames=8)
    audio_format = AudioFormat(48000, "s16le", "stereo")
    stream = engine.open_stream("music", audio_format)
    accepted = engine.enqueue(_buffer(engine.device, stream, audio_format, 1, 0, 6))
    blocked = engine.enqueue(_buffer(engine.device, stream, audio_format, 2, 6, 4))
    assert accepted.status is AudioReceiptStatus.ACCEPTED
    assert blocked.status is AudioReceiptStatus.BACKPRESSURE
    assert engine.stream_stats(stream)["queued_frames"] == 6
    assert engine.enqueue(_buffer(engine.device, stream, audio_format, 1, 0, 6)).status is AudioReceiptStatus.DUPLICATE
    wrong = AudioFormat(44100, "s16le", "stereo")
    assert engine.enqueue(_buffer(engine.device, stream, wrong, 2, 6, 2)).status is AudioReceiptStatus.REJECTED


def test_audio_engine_frame_clock_consumption_underrun_and_latency():
    from runtime.audio import AudioEngine
    from runtime.audio_contracts import AudioFormat
    engine = AudioEngine(queue_limit_frames=32)
    audio_format = AudioFormat(48000, "s16le", "stereo")
    stream = engine.open_stream("effects", audio_format)
    engine.enqueue(_buffer(engine.device, stream, audio_format, 1, 0, 10))
    assert engine.latency_frames(stream) == 10
    assert engine.latency_ms(stream) == pytest.approx(10 * 1000 / 48000)
    advanced = engine.advance_frames(14)
    assert advanced.consumed_frames == 10
    assert advanced.underrun_frames == 4
    assert advanced.clock.frame_position == 14
    stats = engine.stream_stats(stream)
    assert stats["queued_frames"] == 0
    assert stats["consumed_frames"] == 10
    assert stats["underrun_frames"] == 4
    assert engine.clock_snapshot().revision == 1


def test_audio_engine_rejects_stale_stream_and_device_generations_after_recovery():
    from runtime.audio import AudioEngine, AudioError
    from runtime.audio_contracts import AudioDeviceState, AudioFormat, AudioReceiptStatus
    engine = AudioEngine()
    old_device = engine.device
    audio_format = AudioFormat(48000, "s16le", "mono")
    old_stream = engine.open_stream("voice", audio_format)
    engine.enqueue(_buffer(old_device, old_stream, audio_format, 1, 0, 4))
    lost = engine.lose_device()
    assert lost.state is AudioDeviceState.LOST
    assert engine.mixer.stats()["active_voices"] == 0
    assert engine.enqueue(_buffer(old_device, old_stream, audio_format, 2, 4, 4)).status is AudioReceiptStatus.STALE
    with pytest.raises(AudioError):
        engine.advance_frames(1)
    recovered = engine.recover_device()
    assert recovered.state is AudioDeviceState.AVAILABLE
    assert recovered.device.generation == old_device.generation + 1
    assert engine.enqueue(_buffer(old_device, old_stream, audio_format, 2, 4, 4)).status is AudioReceiptStatus.STALE
    new_stream = engine.open_stream("voice", audio_format)
    assert new_stream.generation == old_stream.generation + 1
    assert new_stream.device == recovered.device


def test_audio_engine_close_and_reopen_uses_fresh_stream_generation():
    from runtime.audio import AudioEngine
    from runtime.audio_contracts import AudioFormat, AudioReceiptStatus
    engine = AudioEngine(output_sample_rate=44100)
    audio_format = AudioFormat(44100, "f32le", "stereo")
    first = engine.open_stream("ui", audio_format)
    assert engine.close_stream(first)
    assert engine.enqueue(_buffer(engine.device, first, audio_format, 1, 0, 2)).status is AudioReceiptStatus.STALE
    second = engine.open_stream("ui", audio_format)
    assert second.generation == first.generation + 1


def test_audio_engine_serializes_concurrent_queue_admission():
    from concurrent.futures import ThreadPoolExecutor
    from runtime.audio import AudioEngine
    from runtime.audio_contracts import AudioFormat, AudioReceiptStatus
    engine = AudioEngine(queue_limit_frames=64)
    audio_format = AudioFormat(48000, "s16le", "mono")
    stream = engine.open_stream("concurrent", audio_format)
    same_buffer = _buffer(engine.device, stream, audio_format, 1, 0, 4)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(engine.enqueue, [same_buffer] * 8))
    assert sum(result.status is AudioReceiptStatus.ACCEPTED for result in results) == 1
    assert sum(result.status is AudioReceiptStatus.DUPLICATE for result in results) == 7
    assert engine.stream_stats(stream)["queued_frames"] == 4
    assert engine.stream_stats(stream)["next_sequence"] == 2


def test_device_loss_does_not_replay_old_mock_voices_or_buffers():
    from runtime.audio import AudioEngine
    from runtime.audio_contracts import AudioFormat
    engine = AudioEngine()
    result = engine.mixer.play(cue("before-loss"))
    assert result["ok"]
    audio_format = AudioFormat(48000, "s16le", "stereo")
    stream = engine.open_stream("music", audio_format)
    engine.enqueue(_buffer(engine.device, stream, audio_format, 1, 0, 3))
    engine.lose_device()
    engine.recover_device()
    assert engine.mixer.stats()["active_voices"] == 0
    fresh = engine.open_stream("music", audio_format)
    assert engine.stream_stats(fresh)["queued_frames"] == 0


def test_audio_engine_conflicting_replay_is_rejected_and_queue_overrun_is_counted():
    from runtime.audio import AudioEngine
    from runtime.audio_contracts import AudioFormat, AudioReceiptStatus
    engine = AudioEngine(queue_limit_frames=4)
    audio_format = AudioFormat(48000, "s16le", "mono")
    stream = engine.open_stream("replay", audio_format)
    original = _buffer(engine.device, stream, audio_format, 1, 0, 4)
    assert engine.enqueue(original).status is AudioReceiptStatus.ACCEPTED
    conflicting = _buffer(engine.device, stream, audio_format, 1, 0, 3)
    assert engine.enqueue(conflicting).status is AudioReceiptStatus.REJECTED
    blocked = _buffer(engine.device, stream, audio_format, 2, 4, 2)
    assert engine.enqueue(blocked).status is AudioReceiptStatus.BACKPRESSURE
    assert engine.stream_stats(stream)["overrun_frames"] == 2


def test_audio_engine_pause_resume_preserves_queue_without_consuming_paused_stream():
    from runtime.audio import AudioEngine
    from runtime.audio_contracts import AudioFormat
    engine = AudioEngine()
    audio_format = AudioFormat(48000, "s16le", "mono")
    stream = engine.open_stream("paused", audio_format)
    engine.enqueue(_buffer(engine.device, stream, audio_format, 1, 0, 5))
    assert engine.pause_stream(stream)
    result = engine.advance_frames(3)
    assert result.consumed_frames == 0
    assert engine.stream_stats(stream)["queued_frames"] == 5
    assert engine.resume_stream(stream)
    result = engine.advance_frames(3)
    assert result.consumed_frames == 3
    assert engine.stream_stats(stream)["queued_frames"] == 2


def test_audio_engine_advances_concurrent_streams_over_the_same_clock_interval():
    from runtime.audio import AudioEngine
    from runtime.audio_contracts import AudioFormat
    engine = AudioEngine()
    audio_format = AudioFormat(48000, "s16le", "mono")
    first = engine.open_stream("first", audio_format)
    second = engine.open_stream("second", audio_format)
    engine.enqueue(_buffer(engine.device, first, audio_format, 1, 0, 5))
    engine.enqueue(_buffer(engine.device, second, audio_format, 1, 0, 5))
    result = engine.advance_frames(5)
    assert result.clock.frame_position == 5
    assert result.consumed_frames == 10
    assert result.underrun_frames == 0
    assert engine.stream_stats(first)["consumed_frames"] == 5
    assert engine.stream_stats(second)["consumed_frames"] == 5


def test_audio_engine_enforces_global_queue_budget_across_streams():
    from runtime.audio import AudioEngine
    from runtime.audio_contracts import AudioFormat, AudioReceiptStatus
    engine = AudioEngine(queue_limit_frames=6)
    audio_format = AudioFormat(48000, "s16le", "mono")
    first = engine.open_stream("one", audio_format)
    second = engine.open_stream("two", audio_format)
    assert engine.enqueue(_buffer(engine.device, first, audio_format, 1, 0, 4)).status is AudioReceiptStatus.ACCEPTED
    blocked = engine.enqueue(_buffer(engine.device, second, audio_format, 1, 0, 3))
    assert blocked.status is AudioReceiptStatus.BACKPRESSURE
    assert engine.stream_stats(second)["queued_frames"] == 0
    assert engine.stream_stats(second)["overrun_frames"] == 3


def test_audio_engine_rejects_unnegotiated_sample_rate_without_creating_stream():
    from runtime.audio import AudioEngine, AudioError
    from runtime.audio_contracts import AudioFormat
    engine = AudioEngine(output_sample_rate=48000)
    with pytest.raises(AudioError):
        engine.open_stream("wrong-rate", AudioFormat(44100, "s16le", "stereo"))
    assert engine.device_state.value == "available"
