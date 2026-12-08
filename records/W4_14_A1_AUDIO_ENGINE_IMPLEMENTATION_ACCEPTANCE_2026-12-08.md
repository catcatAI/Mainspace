# W4.14-A1 — bounded fake Audio engine implementation acceptance

**Date:** 2026-12-08  
**Status:** ACCEPTED — bounded in-process deterministic mock/software reference only  
**Authorization:** User authorized the exact W4.14-A1 allowlist after W4.14-A0 static scope review.  
**Scope authority:** `records/W4_14_A0_AUDIO_ENGINE_STATIC_SCOPE_REVIEW_2026-12-08.md`

## 1. Exact implementation allowlist

Runtime:
- `runtime/audio_contracts.py` (new)
- `runtime/audio.py`

Tests:
- `tests/test_audio_contracts.py` (new)
- `tests/test_audio.py`

No changes to `runtime/presentation.py`, `tests/test_presentation.py`, Accessibility, Input, Scene, device/driver code, or other shared contracts. `tests/test_presentation.py` was regression-only.

## 2. Implemented contracts

### 2.1 Typed immutable contracts

Added:
- `AudioDeviceRef`: exact device identity/generation and owner identity/generation.
- `AudioStreamRef`: exact stream identity/generation bound to an exact device ref.
- `AudioFormat`: finite sample-rate, sample-format and channel-layout allowlists; overflow-safe frame/byte extent with per-buffer frame/byte limits.
- `AudioClockSnapshot`: deterministic frame position, negotiated sample rate and monotonic revision.
- `AudioBuffer`: immutable exact device/stream binding, positive sequence, contiguous frame start/count, format and bounded immutable sample bytes.
- Typed `AudioReceiptStatus`, `AudioReceipt`, `AudioDeviceState` and `AudioDeviceLifecycleResult`.

No decoder or AssetRef/CAS loader was added. Tests supply synthetic byte blocks.

### 2.2 Bounded engine and deterministic clock

Added `AudioEngine` above existing `AudioMixer` and `MockAudioSink`:
- One engine owner lock serializes stream/device/queue/clock transitions; Mixer and MockAudioSink also serialize their own mutable voice operations.
- Explicit output sample rate; stream sample rate must match. No implicit resampling.
- Bounded active stream count, historical stream identity count, per-stream queue buffer count, and a global queued-frame budget.
- Sequence and frame ranges must be contiguous. Exact replay within the bounded 256-entry receipt history is DUPLICATE; conflicting replay is REJECTED; replay older than retained receipt history is STALE.
- Queue exhaustion returns BACKPRESSURE without evicting previously queued buffers or advancing sequence/frame high-water. Rejected overrun frame attempts are counted separately.
- Explicit pause/resume and explicit frame advancement only; no wall-clock timer/thread.
- Partial buffer consumption retains an immutable suffix. Queue frames can be inspected as frame and millisecond latency estimates.
- Clock frame position advances exactly by caller-supplied frames. Per-stream consumed/underrun accounting is deterministic; aggregate advance result counters sum across active streams while the output clock advances once.
- Device loss revokes the current device generation, closes streams, clears queued buffers, stops mock voices, and rejects further enqueue/clock advancement.
- Recovery creates a fresh device generation. Streams must be explicitly reopened; old stream refs, buffers and voices are not replayed.

### 2.3 Existing mixer compatibility

Existing AudioMixer behavior remains:
- mute prevents voice creation;
- master gain applies;
- bounded voice count and priority preemption remain;
- speech ducking applies to music/ambience and is not compounded;
- stop/stop_all remain in-memory operations.

No audible delivery is claimed.

## 3. Verification

Commands:

```bash
python3 -m py_compile \
  runtime/audio_contracts.py runtime/audio.py \
  tests/test_audio_contracts.py tests/test_audio.py

pytest -q \
  tests/test_audio_contracts.py \
  tests/test_audio.py \
  tests/test_presentation.py --tb=short

git diff --check
```

Result:
- **29 selected tests passed** (Audio contract, Audio engine/mixer, Presentation regression).
- Four allowlisted Python files passed `py_compile`.
- `git diff --check` passed.
- No repository-wide pytest; no `tests/l5`; no kernel/namespace/device/VM/hardware operations.

## 4. Explicit limitations

- Mock/in-memory only; no physical audio device, OS audio server, ALSA, PipeWire, PulseAudio, HDA, USB Audio, Bluetooth Audio, DSP or codec firmware.
- No driver build/install/load, firmware fetch/flash, device-node/ioctl/sysfs/procfs.
- No microphone, TTS, speech recognition, caption renderer, screen reader or Accessibility AnnouncementIntent fan-out.
- No actual asset decoding, file/CAS loading, resampling, channel remixing, spatial DSP, HRTF or acoustic fidelity.
- No real-time scheduling, audio callback, wall-clock clock, hardware latency guarantee or audible-delivery guarantee.
- No durable queue, persistence, process crash recovery or cross-process coordination.
- AudioPolicy captions/spatial flags and AudioCue group/spatial position remain outside this slice; no claim that they are implemented.
- W6.1-R3 Audio upstream hardware/driver research remains PLANNED and separate. W4.16/W8 real backend gates are unchanged.

## 5. Acceptance decision

W4.14-A1 is **ACCEPTED within the bounded in-process deterministic mock/software reference scope above**. This acceptance does not establish production audio support, hardware readiness, accessibility audio delivery, or real-time behavior.

No commit/push was performed.
