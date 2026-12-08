import pytest

from runtime.audio_contracts import (
    AudioBuffer, AudioClockSnapshot, AudioContractError, AudioDeviceRef,
    AudioFormat, AudioReceipt, AudioReceiptStatus, AudioStreamRef,
)


def fmt(**overrides):
    values = {"sample_rate": 48000, "sample_format": "s16le", "channel_layout": "stereo"}
    values.update(overrides)
    return AudioFormat(**values)


def test_audio_format_validation_and_frame_byte_arithmetic():
    audio_format = fmt()
    assert audio_format.bytes_per_frame == 4
    assert audio_format.byte_length(128) == 512
    for values in (
        {"sample_rate": 12345, "sample_format": "s16le", "channel_layout": "stereo"},
        {"sample_rate": 48000, "sample_format": "unknown", "channel_layout": "stereo"},
        {"sample_rate": 48000, "sample_format": "s16le", "channel_layout": "9.1"},
    ):
        with pytest.raises(AudioContractError):
            AudioFormat(**values)
    with pytest.raises(AudioContractError):
        audio_format.byte_length(0)
    with pytest.raises(AudioContractError):
        audio_format.byte_length(3_000_000)


def test_device_and_stream_identity_generations_are_exact():
    device = AudioDeviceRef("out", 1)
    stream = AudioStreamRef("music", 1, device)
    other_device = AudioDeviceRef("out", 2)
    with pytest.raises(AudioContractError):
        AudioStreamRef("music", 0, device)
    with pytest.raises(AudioContractError):
        AudioBuffer(other_device, stream, 1, 0, 1, fmt(), b"\0" * 4)


def test_audio_buffer_is_immutable_and_requires_exact_sample_extent():
    device = AudioDeviceRef("out", 1)
    stream = AudioStreamRef("voice", 1, device)
    block = AudioBuffer(device, stream, 1, 0, 2, fmt(), b"\0" * 8)
    assert block.frame_count == 2
    with pytest.raises((AttributeError, TypeError)):
        block.sequence = 2
    with pytest.raises(AudioContractError):
        AudioBuffer(device, stream, 1, 0, 2, fmt(), b"short")
    with pytest.raises(AudioContractError):
        AudioBuffer(device, stream, 0, 0, 2, fmt(), b"\0" * 8)


def test_clock_snapshot_and_receipt_validate_typed_ranges():
    device = AudioDeviceRef("out", 1)
    stream = AudioStreamRef("fx", 1, device)
    snap = AudioClockSnapshot("clock", 0, 48000, 0)
    assert snap.frame_position == 0
    receipt = AudioReceipt(AudioReceiptStatus.ACCEPTED, stream, 1, 12)
    assert receipt.queued_frames == 12
    with pytest.raises(AudioContractError):
        AudioClockSnapshot("clock", -1, 48000, 0)
    with pytest.raises(AudioContractError):
        AudioReceipt(AudioReceiptStatus.ACCEPTED, stream, 1, -1)
