# W4.12-A6.1 — Bounded AnnouncementIntent Queue Acceptance

**Date:** 2026-12-07  
**Status:** ACCEPTED — bounded in-process intent publication only  
**Implementation:** runtime/accessibility_announcements.py  
**Tests:** tests/test_accessibility_announcements.py  
**Architecture:** docs/ACCESSIBILITY_ANNOUNCEMENT_ARCHITECTURE.md  
**Scope:** docs/ACCESSIBILITY_ASSISTIVE_OUTPUT_SCOPE.md

## Delivered

Added immutable announcement-intent/1 records, severity/status/result/snapshot types and AccessibilityAnnouncementQueue.

The queue:
- reads exact current SemanticTreeOwner snapshots and rechecks tree identity/revision/node before admission;
- accepts only STATIC_PUBLIC nodes with non-NONE SemanticLivePolicy;
- uses only node.name (256-character limit), never description/value/caller text;
- binds source owner/generation/revision and STATIC_PUBLIC disclosure provenance;
- requires trusted_os_source for OS_CRITICAL;
- derives fixed severity from live policy;
- computes deterministic event and dedup identities;
- suppresses exact/content replay, coalesces only exact-node PROGRESS/POLITE_STATUS at newer revisions, and never coalesces ACTION_REQUIRED/OS_CRITICAL;
- bounds pending (128 default/256 hard), receipts (256/512) and tracked high-water keys (4096/8192);
- provides bounded immutable read batches and exact explicit acknowledgement;
- returns BACKPRESSURE rather than silently evicting pending intents or receipts.

## Verification

- Focused tests: **20 passed**.
- The test suite exercises STATIC_PUBLIC name-only publication, redacted and privacy-filtered upstream rejection, NONE policy, trusted/untrusted OS-critical source, exact replay after acknowledgement, PROGRESS/POLITE_STATUS coalescing, ACTION_REQUIRED retention, exact-node isolation, pending/receipt backpressure, bounded reads and exact acknowledgement, read-time stale status suppression, retained ACTION_REQUIRED/OS_CRITICAL history while source remains public, and final provenance recheck.
- Selected cross-owner/accessibility regression suite: **316 passed**. py_compile and git diff --check passed after final implementation/documentation update.

## Boundaries and non-claims

This is an in-process intent queue only. No AudioMixer/AudioCue, TTS, screen reader, captions UI, device or physical output call is made. Audio/W4.14 remains the only synthesis/mixing/device authority. Privacy/Consent runtime does not exist; only explicit STATIC_PUBLIC node names are eligible. REDACTED/PRIVACY_FILTERED and dynamic/user-derived text are not published. No durable queue, cross-process delivery, OS-level authorization, platform conformance or hardware behavior is claimed.

No existing semantic tree, tree owner, navigation, Audio, Presentation, Theme or Privacy source/contract was modified.

## Next

**W4.12-A7.0 — Bounded accessibility integration acceptance scope review (static/API review first).** Inventory the exact integration-ready software owners, frozen test allowlist, privacy blockers and non-platform acceptance boundary for A0–A6.1. Do not bypass A3.2's Privacy/Consent gate or claim platform assistive-technology conformance.
