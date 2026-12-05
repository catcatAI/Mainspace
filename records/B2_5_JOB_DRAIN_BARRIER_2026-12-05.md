# B2.5 — Bounded Job Drain and Revocation Barrier

**Status:** First implementation complete in working tree; not committed.

## Changes

- Added explicit job_states: ACTIVE, DRAINING, DESTROYED.
- destroy_job(job_id, timeout_s=0.0) atomically in the current process flow marks DRAINING before revoking handles.
- New Gate calls return MS_E_BUSY while the job is DRAINING.
- New handle grants are rejected while DRAINING.
- Each job has a drain Event; Gate lease release triggers reap and signals completion.
- destroy_job with timeout 0 is non-blocking and returns false while leases remain.
- destroy_job with a positive timeout waits for completion, capped at 30 seconds; invalid, negative or non-finite timeout values fail closed.
- Timeout leaves the job in DRAINING with its object/handle references intact.
- Repeated destroy after DESTROYED is idempotent and returns true.
- Revocation invalidates sticky entries for each handle generation.

## Tests

- Timed-out drain leaves a DRAINING tombstone and does not finalize the active object.
- New Gate calls are rejected during DRAINING.
- Active lease release automatically completes drain.
- Bounded wait returns true when the operation finishes before deadline.
- Repeated destroy returns true after completion.
- Mainspace / Handle focused suite: **44 passed**.

## Remaining limitations

- Event signaling and metadata transitions are not protected by a shared lock; this is lifecycle behavior, not proof of thread safety. B2.8.
- Per-job cookie/generation-0 sticky entries are not tracked for bulk invalidation.
- Cancellation of already-admitted operations is not implemented; drain waits for completion.
- A process crash does not persist or recover DRAINING state; this is an in-memory lifecycle.
