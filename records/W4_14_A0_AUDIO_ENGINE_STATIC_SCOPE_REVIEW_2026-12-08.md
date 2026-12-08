# W4.14-A0 — Audio Engine / Stream / Clock / Buffer / Device-Loss Static Scope Review

Date: 2026-12-08  
Status: **STATIC REVIEW COMPLETE; implementation NOT AUTHORIZED**  
No Runtime/test changes in this review.

## 1. Existing implementation evidence

### Runtime and contract surface

- `runtime/presentation.py` defines immutable `AudioCue` and `AudioPolicy`.
  - `AudioCue`: cue_id, audio AssetRef, category, priority, gain, group and optional spatial_position.
  - `AudioPolicy`: muted, master_gain, max_voices, ducking_enabled, captions_enabled and spatial_audio_enabled.
  - `AssetRef` may carry duration_ms, but not sample rate, sample format, channel layout or decoded PCM identity.
- `runtime/audio.py` defines only `AudioVoice`, `MockAudioSink` and `AudioMixer`.
  - MockAudioSink is an in-memory voice dictionary with a max_voices limit and played/stopped counters.
  - AudioMixer applies mute/master gain, voice-count priority preemption and speech ducking.
  - No stream, sample format, audio clock, frame position, buffer queue, latency budget, underrun/overrun, output device identity/generation, device-loss or recovery state exists.
  - Mixer and sink are mutable and have no synchronization boundary.
- `tests/test_audio.py` currently has six tests for mock-only playback, mute, voice budget/preemption, master gain, speech ducking and stop behavior.
- `tests/test_presentation.py` covers AudioCue/AudioPolicy basic validation. It does not test stream or device lifecycle.

### Contract/document boundary

- `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md` places AudioScene/AudioMixer/AudioPolicy at the Presentation layer; specifies focus, priority, ducking, mix groups, spatial position, volume limits, mute, hotplug, output routing, latency/synchronization, sample-rate/channel negotiation, captions and visual fallback.
- The same architecture explicitly requires a replaceable backend, MockAudioSink first and no real audio device on the daily-use host.
- `docs/SPATIAL_RESOURCE_AND_CONTINUITY_CONTRACT.md` says provider/sink loss must preserve visual status and critical visual alert, drop optional sound/ambience, never claim audible delivery, and reopen only through fresh AudioPolicy/provider lifecycle generation.
- Accessibility announcement architecture explicitly states AnnouncementIntent is not AudioCue/TTS and A6.1 must not call AudioMixer. A future audio consumer must independently recheck provenance and privacy before fan-out.
- `plans/MAINSPACE_HARDWARE_DRIVER_RESEARCH_PLAN.md` assigns upstream hardware/driver evidence for HDA, USB Audio, Bluetooth Audio, ALSA, PipeWire and codec/DSP firmware to W6.1-R3 Audio. R3 is PLANNED, not accepted. W4.14 mock software work must not imply R3 research or W8 hardware support.

## 2. Confirmed gaps and risks

1. **No stream identity/lifecycle:** a voice_id is only a mixer-local string; it does not identify an independently versioned stream or device generation.
2. **No format contract:** there is no sample rate, sample format, channel count/layout, frame size or format-negotiation result.
3. **No deterministic clock:** no clock domain, frame cursor, monotonic timestamp, drift observation or clock discontinuity behavior.
4. **No bounded audio buffer model:** there is no frame-addressed buffer, queue capacity, sequence, backpressure, stale-buffer rejection, underrun or overrun result.
5. **No latency model:** no target latency, queued-frame accounting, presentation cursor or bounded latency/queue budget.
6. **No device lifecycle:** MockAudioSink has no AVAILABLE/LOST/RECOVERING generation, reset, hotplug or recovery operation; stale stream/buffer state cannot be distinguished from a new device instance.
7. **No engine coordinator:** mixer policy and mock sink are directly coupled; there is no owner that orders stream open → format validation → buffer queue → deterministic clock consumption → device loss/recovery.
8. **Mutable concurrency boundary:** concurrent play/stop/update can race over voice dictionary, counters and ducking refresh; no lock or serialized command owner exists.
9. **Existing fields are only partially consumed:** AudioCue.group, AudioCue.spatial_position, AudioPolicy.captions_enabled and spatial_audio_enabled are not implemented by AudioMixer. They must not be presented as functional merely because the fields exist.
10. **Asset is metadata, not decoded samples:** AssetRef and AudioCue do not provide decoded PCM or an asset decoder. This slice must accept explicitly supplied bounded fake audio blocks; it must not silently load/decode files or invoke CAS/device I/O.
11. **No audible/TTS/caption claim:** MockAudioSink is not audible output. AnnouncementIntent remains separate; captions/TTS/privacy routing is not part of this slice.
12. **No real hardware evidence:** R3 Audio driver research is still planned; no ALSA/PipeWire/PulseAudio/HDA/USB/Bluetooth audio access is permitted here.

## 3. Proposed W4.14-A1 implementation boundary

Use two Runtime files and two test files; avoid changing the already-used generic `AudioCue`/`AudioPolicy` shared presentation contract.

### Runtime (2)

1. **New `runtime/audio_contracts.py`**
   - Immutable typed AudioDeviceRef, AudioStreamRef, AudioFormat, AudioClockSnapshot, AudioBuffer and typed receipt/status records.
   - Exact owner/device/stream generations; positive monotonic buffer sequence and frame ranges.
   - Supported sample formats and channel layouts are explicit finite allowlists.
   - Bounded buffer byte/frame limits; format arithmetic must be overflow-safe and exact.
   - Deterministic clock is frame-based and manually advanced; no wall-clock timer/thread.
   - Typed device lifecycle state/result and exact generation transition semantics.

2. **`runtime/audio.py`**
   - Add a bounded AudioEngine/AudioStream owner above AudioMixer and MockAudioSink.
   - Serialize state transitions with one owner lock; no callbacks while holding cross-owner locks.
   - Open/close/pause/resume streams against an exact mock device generation and negotiated AudioFormat.
   - Enqueue immutable frame-addressed AudioBuffer objects with bounded capacity, duplicate/stale sequence handling and BACKPRESSURE without silent eviction.
   - Advance deterministic AudioClock by explicit frame counts; account queued/consumed frames and target latency without real-time claims.
   - Simulate device loss: reject new buffers, stop claiming playback, invalidate exact old device generation, retain typed loss state and allow only explicit recovery with a fresh AudioDeviceRef generation.
   - Reconcile active mixer voices deterministically on loss/recovery; no automatic replay of stale buffers/voices unless exact contract authorizes it.

### Tests (2)

1. **New `tests/test_audio_contracts.py`**
   - Format/rate/channel validation, exact identities/generations, frame/byte arithmetic, immutable buffers, sequence and timestamp validation, bounds and typed receipt validation.
2. **`tests/test_audio.py`**
   - Stream lifecycle, format negotiation, bounded queue/backpressure, duplicate/stale buffer behavior, deterministic frame clock, latency accounting, underrun/overrun, device loss, old-generation rejection, explicit recovery, mixer policy compatibility and concurrent calls.

`tests/test_presentation.py` remains a regression-only file and is not in the modification allowlist. No `runtime/presentation.py` change is proposed unless implementation discovers a concrete shared-contract blocker; stop and report exact dependency rather than expanding scope.

## 4. Proposed acceptance matrix

- AudioDeviceRef and AudioStreamRef exact generation binding; stale/foreign generations fail closed.
- Only explicitly supported sample format/rate/channel combinations are accepted; unsupported format returns typed rejection.
- Buffer frame count, byte length, channel/sample arithmetic and total queue budget are bounded and validated before mutation.
- Buffer sequence is monotonic per exact stream; exact replay returns DUPLICATE, conflicting replay rejects, older generation returns STALE.
- Queue capacity exhaustion returns BACKPRESSURE without dropping an accepted buffer or silently evicting an earlier buffer.
- Deterministic clock advances only by explicit frames; frame cursor and derived monotonic time are stable/reproducible without timers.
- Queued/consumed frame counts and latency estimate are exact and bounded; underrun/overrun outcomes are explicit and do not fabricate played frames.
- Device loss increments/revokes exact device lifecycle state; no subsequent buffer is accepted for old generation and no audible delivery is claimed.
- Recovery requires a fresh device generation and explicit stream reopen/rebind; old buffers/voice IDs cannot be replayed across generations.
- Mute/master gain/priority preemption/ducking behavior remains compatible with existing six AudioMixer tests.
- Concurrent play/stop/stream/buffer/device-loss calls serialize deterministically; no partial mutation on BACKPRESSURE or stale generation.
- MockAudioSink remains pure in-memory; no OS audio server, device node, microphone, TTS, decoder, file/CAS access or external process.

## 5. Exclusions and separate dependencies

- No physical audio device, ALSA, PipeWire, PulseAudio, HDA, USB Audio, Bluetooth Audio or DSP/codec firmware operation.
- No driver build/install/load, firmware fetch/flash, device-node/ioctl/sysfs/procfs operation.
- No TTS, microphone capture, speech recognition, captions renderer, screen reader or Accessibility AnnouncementIntent fan-out.
- No spatial audio DSP, resampling, channel remixing, HRTF, acoustic fidelity or hardware latency guarantee.
- No actual asset decoding or file/CAS loader; tests supply bounded fake sample blocks.
- No real-time scheduling, wall-clock thread, audio callback, kernel/VM/hardware integration or cross-process persistence.
- W6.1-R3 Audio upstream source/dependency research remains a separate planned evidence task before W6.11 Audio adapter or W8.4 real backend work.
- W4.16 real Audio/Input backend remains independently gated; W4.14 fake engine acceptance cannot release it.

## 6. Authorization gate

Static review is COMPLETE. Proposed W4.14-A1 implementation allowlist is exactly **2 Runtime files + 2 test files** listed in section 3. Implementation has not started and is not authorized. The next user decision is whether to approve that exact allowlist.
