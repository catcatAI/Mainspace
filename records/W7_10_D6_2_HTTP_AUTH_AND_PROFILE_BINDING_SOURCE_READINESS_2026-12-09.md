# W7.10-D6.2 HTTP Authentication and Profile Binding — Source Readiness

- Status: **SOURCE REVIEW ACCEPTED; D6.2 IMPLEMENTATION ACCEPTED**
- Parent: W7.10-D6
- Sole execution authority: plans/MAINSPACE_MASTER_EXECUTION_PLAN.md
- Scope: authenticate every private HTTP route and bind all Demo mutable/private owners to the authenticated installation profile.

## 1. Current source facts

1. ui/server.py constructs DemoHTTPServer with a mandatory already-started DemoHost and optional CheckpointManager. main() starts Runtime/Host and loads checkpoint before the HTTP listener becomes available. This prevents a true first-run registration path unless composition is changed.
2. GET /api/session currently returns the process-wide CSRF token; it is not an authenticated session. GET /api/checkpoint, /api/status, /api/apps, /api/workspace, /api/doctor, /api/metrics, /api/events and /api/why expose private state without a principal.
3. POST routes check Host/Origin/process CSRF, then parse the body and call private owners. They do not verify a user identity. The private POST set is checkpoint/save, checkpoint/configure, apps/start, apps/invoke, apps/stop, workspace/list/read/write/create-file/create-directory/rename/delete and shutdown.
4. ui/index.html bootstraps by calling /api/session and then immediately calls status/apps/workspace. It assumes the old public CSRF endpoint and has no login gate. D6.2 is API/security plumbing only; D6.4 owns the user-facing login/settings experience.
5. MainspaceDemoHost hardcodes workspace owner_id="mainspace-demo-host", namespace="user", generation supplied independently (default 1), workspace root at installation-root/workspace and GraphApplicationSupervisor owner_id="mainspace-demo-apps"/generation 1. It therefore does not yet bind app/workspace execution to a user profile.
6. DemoCheckpointManager already checks checkpoint owner_id/owner_generation against host.workspace_ref, so it can inherit profile binding if host.workspace_ref and checkpoint storage root become profile-scoped. Its integrity guarantees remain local-process publication only.
7. Application Registry/CAS contains trusted bundled executable artifacts and is installation-level; it should remain shared installation state, not copied into each profile. Workspace and checkpoints are profile-owned. Running Graph application instances are profile-scoped by their supervisor owner identity.
8. Existing tests instantiate DemoHTTPServer with a fake host and assume unauthenticated private routes succeed. Those expectations must be replaced with explicit authenticated fixtures and negative tests; no compatibility bypass may remain in production.
9. Existing anonymous data lives at the old installation-level workspace/checkpoints paths. It must not be silently attached to the first account. Preserve it untouched and expose only a non-sensitive migration-available flag; an explicit user-approved copy/import flow belongs to D6.4 or a separately frozen migration slice.

## 2. Required request boundary

Public allowlist only:
- GET / and /index.html (static reviewed shell only)
- GET /api/bootstrap (installation state, account-exists flag, one-time process bootstrap CSRF nonce, legacy-data-available boolean; no workspace/app/diagnostics/checkpoint details)
- POST /api/auth/register (only when no account exists)
- POST /api/auth/login

Authenticated routes:
- GET /api/session (safe profile/pair/session status and session-bound CSRF token; never raw token)
- GET /api/checkpoint, /api/status, /api/apps, /api/workspace, /api/doctor, /api/metrics, /api/events, /api/why
- POST /api/auth/logout, checkpoint/save, checkpoint/configure, apps/start/invoke/stop, workspace/list/read/write/create-file/create-directory/rename/delete, shutdown

Unknown routes/methods, missing cookie, expired/revoked token, stale profile generation, absent host, owner mismatch or missing session-bound CSRF fail closed before private owner access.

## 3. Browser/session transport

- Store the opaque session token only in a host-only HttpOnly cookie; never return it in JSON or put it in JavaScript/localStorage/URL.
- Cookie attributes: Path=/, HttpOnly, SameSite=Strict, bounded Max-Age; no Domain. The first Demo is HTTP loopback, so Secure cannot be asserted on the current transport. This is a documented local-loopback limitation, not a general remote-web cookie design.
- Bootstrap CSRF nonce gates register/login. Successful login rotates to a per-session CSRF token returned by authenticated GET /api/session. Mutating authenticated routes require exact Host, exact same-origin Origin, cookie session and matching session-bound CSRF.
- Logout revokes the session (initially lock/revoke all because there is one local profile and one local UI authority), clears cookie and tears down profile-owned in-memory app/runtime context before returning to the locked state.
- No CORS, no remote bind, no token in browser persistent storage. GET responses remain no-store.

## 4. Profile owner mapping

- Installation-level: account record, bundled application CAS and Registry.
- Profile-level: Workspace root, Checkpoint root, UserSettings (later), active PersonalPair, GraphApplicationSupervisor owner identity and all app instances.
- WorkspaceRef.owner_id = authenticated LocalAccount/Profile identity selected by the canonical owner contract; generation = exact UserProfileRef generation. The namespace label remains a bounded stable namespace, not the security principal.
- Profile storage root must be a validated opaque profile ID under the private installation root, opened without following symlinks. No browser/caller-supplied path or profile ID.
- Checkpoint path is profile-root/checkpoints and its owner tuple must equal WorkspaceRef owner/generation. A mismatch blocks reads/restores/writes; never auto-repair by overwriting owner metadata.
- App start/invoke/stop are accepted only through the active profile's host/supervisor. Profile switch is out of scope for one-account-per-installation; restart/login must resolve the same exact generation.

## 5. Composition and lifecycle

- HTTP listener must exist before registration, so the host is optional until a valid authenticated session is established. Registration/login authenticate first, resolve the exact profile, then create/start the profile-scoped DemoHost and CheckpointManager.
- On restart, the server starts locked with no profile host activated. Existing account identity can be checked to report bootstrap state, but private host/workspace/checkpoint data is not opened or exposed until login.
- On logout/lock, stop accepting private commands, save only if the owner reports a safe state, close app instances/host in the existing accepted order, revoke sessions and clear transient state. If teardown is unclean, remain locked and fail closed; do not create a second host over the old one.
- The static bundled app Registry/CAS may be opened during profile host activation; it is not user data.

## 6. D6.2 acceptance oracles

- Uninitialized install: only static shell/bootstrap/register available; every private GET/POST returns 401/403 without touching DemoHost.
- Registration is possible exactly once; a second registration is rejected; successful register/login creates host with profile-derived workspace/checkpoint owner.
- Restart returns locked; no cookie/session is restored; private routes remain blocked until successful login.
- Every private GET and POST rejects absent, malformed, expired, revoked or stale session before accessing host/manager.
- Cookie flags and absence of token from response body/HTML/localStorage; session-bound CSRF, wrong Origin/Host and replay tests.
- All route inventory covered, including doctor/metrics/events/why/checkpoint/shutdown and all workspace/app mutations.
- WorkspaceRef, Graph supervisor owner and Checkpoint envelope owner match exact profile ID/generation; caller-supplied owner/profile IDs are ignored/rejected.
- Two synthetic profiles cannot read/write each other's workspace/checkpoints even if they share installation-level CAS/Registry.
- Existing anonymous workspace/checkpoints remain byte-for-byte untouched and are not visible through the new profile. Bootstrap reveals only whether a migration source exists.
- Logout revokes sessions, clears cookie, closes profile host and rejects all private calls; failed teardown does not unlock/reopen.
- No network bind, CORS, OAuth/cloud, provider calls, SecretStore, UI login/settings or OS keychain mutation in this slice.

## 7. Explicit non-goals

D6.2 does not implement login/register UI (D6.4), provider credentials (D6.3), password/vault recovery (D6.5), legacy data copy/import UI (D6.4 or separately reviewed), multi-profile switching, multi-user OS isolation, external AI invocation, LAN/remote access, installer/package manager, or hardware/kernel/driver work.


## 8. Implementation result (2026-12-09)

The frozen D6.2 allowlist was implemented and accepted. See records/W7_10_D6_2_HTTP_AUTH_AND_PROFILE_BINDING_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md for exact files, test commands and limits. The server now starts locked; bootstrap exposes only account/legacy flags and a rotating bootstrap CSRF nonce; register/login require exact Host/Origin/bootstrap CSRF; login issues a bounded HttpOnly cookie; /api/session and every existing private GET/POST route require a server-side session; private mutations additionally require session-bound CSRF. Logout tears down the profile host and revokes all sessions.

Profile Workspace root and Checkpoint root are derived from owner-issued profile ID/generation. WorkspaceRef.owner_id and Graph supervisor owner/generation bind to the profile while the stable logical workspace namespace remains user to preserve bundled app descriptor contracts. CAS/Registry remains installation-level. Legacy anonymous workspace/checkpoints are only surfaced as a boolean migration-available signal and remain untouched.

Verification: selected suite 88 passed; exact py_compile and git diff --check passed; real MainspaceDemoHost loopback first-run/login/logout smoke passed; a new-server-instance restart test confirmed account persistence with locked startup and no restored process session. Login UI remains intentionally D6.4; SecretStore remains D6.3.
