# W1.13-B3.6-A5.2 — Quarantine capacity and retention contract

**Date:** 2026-12-06  
**Status:** ACCEPTED — design only; implementation deferred to A5.3  
**Previous:** B3.6-A5.1 Quarantine compatibility baseline  
**Next:** B3.6-A5.3 bounded Quarantine admission, metadata retention and acknowledgement implementation

## Decisions

- Default limits: 4,096 active items; 65,536 retained item records; 65,536 child transfer journal records; identity/owner fields capped at 256 characters; reason at 1,024; TTL positive integer capped at 36,500 days.
- Active count includes expired-but-referenced and unresolved items. Retained count includes restored and GC-candidate/deleted history until explicit acknowledgement.
- Existing byte capacity remains independent. New item admission must satisfy byte, active-count, retained-count and metadata validation before any state publication or GC root registration.
- Exact idempotent replay consumes no new slot; conflicting item ID remains rejected. No silent eviction.
- Acknowledgement is allowed only for restored items with GC ownership transferred back, or deleted items whose actual GC candidate is `candidate_ready`; coordinator verifies the GC proof. No durable archive is implied.
- Quarantine transfer journal cap is checked before transfer effects; exact event replay remains idempotent.
- `expire_quarantine(now)` retains its signature/result shape but processes at most 64 eligible items per call in stable order. Remaining items stay eligible for later calls.
- ResMgr remains sole lock owner; child manager has no lock. Direct low-level Quarantine APIs remain compatibility surfaces but must obey local metadata limits.

## Rationale

The current ResMgr operation lifecycle cap indirectly limits normal transfer history, but it does not protect direct standalone `QuarantineZone` use. Since zero-byte items consume no R byte capacity, byte-only limits cannot prevent unbounded metadata growth. Restored/deleted records are intentionally retained for query/evidence compatibility, so explicit acknowledgement—not automatic pruning—is the only permitted history release.

## Verification and scope

- Design derived from A5.0 source audit and A5.1 compatibility baseline (68 selected pure/in-memory tests).
- No runtime code or tests changed/executed in A5.2.
- No filesystem, L5/kernel/namespace/mount/Landlock/seccomp, VM/Guest, device or hardware tests.
- No commit or push.
