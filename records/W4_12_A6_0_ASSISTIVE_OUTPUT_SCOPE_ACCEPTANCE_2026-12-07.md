# W4.12-A6.0 — Assistive Output Intent Scope Acceptance

**Date:** 2026-12-07  
**Status:** ACCEPTED — static/API review only  
**Scope:** docs/ACCESSIBILITY_ASSISTIVE_OUTPUT_SCOPE.md  
**Next:** W4.12-A6.1 bounded AnnouncementIntent queue and publication adapter

## Reviewed

- runtime/accessibility_semantic_tree.py: SemanticLivePolicy and SemanticNodeSnapshot provenance/disclosure fields; no AnnouncementIntent runtime type.
- runtime/accessibility_tree_owner.py: STATIC_PUBLIC explicit source allowlist; REDACTED nodes cannot announce; PRIVACY_FILTERED is blocked pending canonical Privacy/Consent owner; OS_CRITICAL requires trusted OS source binding.
- docs/ACCESSIBILITY_SEMANTIC_TREE_CONTRACT.md §4.4 and §5: design-only AnnouncementIntent fields and 128 default / 256 hard pending-intent quota.
- runtime/theme.py and runtime/theme_adapters.py: state severity, label key, non-color cues and announce Boolean; presentation metadata only.
- runtime/presentation.py: asset-backed AudioCue, AudioPolicy and AccessibilityProfile; no text-to-speech operation.
- runtime/audio.py: AudioMixer with MockAudioSink only; no physical sink or announcement-intent consumer.
- Privacy/Consent runtime inventory: no canonical runtime authority for classification, consent, expiry, revocation or redaction-before-audio fan-out.

## Findings and decision

1. AnnouncementIntent exists only in the A1 design contract; there is no runtime intent type, queue, receipt ledger or consumer adapter.
2. A6.1 may implement a bounded in-process queue only. It must derive text from exact current STATIC_PUBLIC node.name, bind tree/node/source generations and locale, and never accept caller-supplied text.
3. REDACTED and PRIVACY_FILTERED nodes are not announcement sources. Dynamic/user-derived content remains blocked until a real Privacy/Consent owner exists.
4. SemanticLivePolicy determines fixed severity. OS_CRITICAL requires the exact trusted OS source binding; Theme's announce Boolean is not authorization.
5. PROGRESS/POLITE_STATUS may coalesce under exact node identity and newer revision. ACTION_REQUIRED/OS_CRITICAL cannot be silently replaced.
6. Pending intents default 128/hard 256; retained dedup receipts default 256/hard 512; no silent eviction.
7. AudioMixer/MockAudioSink and AudioCue are not TTS or physical output. Audio remains W4.14's sole synthesis/mixing/device authority.

## Acceptance

- Static/API review only; no runtime/tests changed and no tests were run.
- A6.1 exact allowlist and 12-item acceptance matrix frozen.
- No speech synthesis, Audio playback, screen-reader/platform API, Privacy/Consent bypass, IPC, process, filesystem, persistence or hardware access.
- No commit/push/reset/rebase/history rewrite.

## Next

**W4.12-A6.1 — Bounded AnnouncementIntent queue and publication adapter.** Implement only the frozen in-process intent contract, STATIC_PUBLIC provenance gate, deterministic dedup/coalescing and bounded read/ack queue. Do not call AudioMixer or claim audible delivery.
