# W4.15-A3.12.3 — Short-Gate compositor contract correction

- Status: ACCEPTED, documentation-only normative correction.
- Scope: Correct the A3.12.1 short-Gate transaction contract in response to A3.12.2 static readiness findings. No Runtime/test implementation is authorized.
- Required reference: R-GOV-001, docs/DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md, reviewed across import/module, call/control flow, data/identity/revision, lifecycle, resource/lease/retirement and security/authority/capability dimensions.
- Inherited constraints: R-UX-002, R-UX-005 and R-UX-006 remain applicable to later spatial/input/accessibility integration. R-APP-001 is not triggered.

## Corrections

1. **Lock-order contradiction removed.** Phase 1 acquires Gate, reserves an empty candidate placeholder and captures LKG identity under a brief compositor lock, releases that lock, captures each Owner snapshot while Gate remains held, then briefly reacquires compositor lock to attach the immutable revision vector. No compositor lock is held during Owner reads. Phase 3 revalidates Owners without compositor lock and uses compositor lock only for exact-token/LKG compare-and-publish.
2. **No duplicate Shell policy counter.** The Shell freshness token contains the exact complete immutable current policy value plus existing catalog, composition-policy and FocusScope owner-generation-revision tuples and accepted composition revision. Changed policy must advance the existing source revision corresponding to the changed fact. No additional policy_state_revision is introduced without evidence of a distinct unrepresented fact.
3. **Presentation generation normalized.** Both set_policy() and set_system_message() advance the existing PresentationSnapshot.generation exactly once when output-relevant policy/mode/SystemShellSurface values change. Semantic no-op does not advance it. No second counter.
4. **Output lifetime made explicit.** A raw SoftwareOutput/PixelSurface reference is not a retirement protocol. The migrated API requires explicit OutputLease handles, exact-once idempotent release, bounded outstanding lease count/bytes, retired-output charging until final release, stale/double-release protection and non-CLOSED shutdown while leases remain. Every output-returning API must be converted or prove a non-escaping borrowed lifetime.
5. **Critical Shell authority is a hard prerequisite.** A3.5 found no canonical visual catalog, critical-surface manifest or trusted failsafe. Generic Presentation metadata and app-keyed fallback cannot substitute. Until typed Shell-owned critical-surface authority and trusted failsafe are present in the freshness vector, publication is unavailable/fail-closed. No physical blanking claim.
6. **Measured aggregate profile is mandatory.** A versioned platform profile must provide measured/conservative allocator, lifetime, concurrency, peak-byte and lease-count bounds. It covers prior LKG, externally leased retired outputs, candidate output, simultaneously coexisting raster bytearray and immutable copy, scratch, captured metadata/commands and future prepared resources. Existing RasterLimits are only per-render ceilings. No numeric cap was guessed; absent/unknown profile blocks publication before allocation.

## Root cause and minimal cut

The original contract conflated owner snapshot freshness, candidate computation and externally retained output allocation. The corrected cut is:

- Gate + brief compositor bookkeeping: reserve placeholder and capture LKG identity.
- Gate + one Owner lock at a time: capture immutable owner vector.
- No Gate/Owner/compositor lock: compute candidate within a pre-admitted aggregate budget.
- Gate + one Owner lock at a time: recapture and compare freshness.
- Brief compositor lock: exact-token/LKG compare-and-publish.
- Explicit output leases own externally visible allocation lifetime; retired bytes remain charged until final exact release.

This does not move the cycle into a second Gate or owner callback. Owner state remains owner-owned; compositor owns only candidate/LKG/output-lease bookkeeping. No two Owner locks are held simultaneously, and no compositor lock is held while acquiring Gate or reading Owners.

## Readiness disposition

- A3.12.3 closes documentation contradictions only. It does **not** declare implementation ready.
- A3.12.2 NOT READY remains effective until a fresh static readiness review verifies source-level lock protocol, output-returning API conversion, exact-once lease accounting, critical Shell authority/failsafe availability, measured aggregate profile and falsifiable concurrency/exception/resource tests.
- A2.6 accepted single-window CPU reference remains unchanged. No Runtime/test allowlist is issued.
- No tests, py_compile, hardware/device/driver/kernel/VM operations, commit or push were performed.

## Validation

- git diff --check: PASS.
- Trailing-whitespace scan across the six changed documentation files: 0 findings.
- Local Markdown link scan across the six changed documentation files: 0 broken links.
- Master Plan authoritative NEXT candidate count: exactly 1 (A3.12.4).
- Runtime/test working-tree status: empty; no Runtime/test file was changed by this phase.
- No tests or py_compile were run (docs-only scope).
