# W7.10-D6.2 HTTP Authentication and Profile Binding — Implementation Acceptance

- Status: **ACCEPTED — HTTP/API and owner-binding slice**
- Date: 2026-12-09
- Parent: W7.10-D6
- Allowlist: records/W7_10_D6_2_IMPLEMENTATION_ALLOWLIST_2026-12-09.md
- Source review: records/W7_10_D6_2_HTTP_AUTH_AND_PROFILE_BINDING_SOURCE_READINESS_2026-12-09.md

## 1. Implemented

1. ui/server.py now starts locked. main() opens the loopback HTTP listener without constructing or starting MainspaceDemoHost; profile Host and checkpoint manager are activated only after successful authentication.
2. Public GET allowlist: /, /index.html, /api/bootstrap. Bootstrap returns only account-initialized state, a boolean legacy-data availability signal, and a process bootstrap CSRF nonce. It does not open/read legacy workspace/checkpoint contents.
3. Public POST allowlist: /api/auth/register and /api/auth/login. Both require exact loopback Host, exact same-origin Origin, bounded JSON, and bootstrap CSRF. Successful registration/login rotates the bootstrap nonce.
4. Login issues an opaque in-memory session through AuthSessionOwner; the token is sent only in a host-only HttpOnly; SameSite=Strict; Path=/; Max-Age=28800 cookie. No Domain, JavaScript/localStorage token, URL token or JSON token. The current HTTP loopback transport does not set Secure; this is a documented local-only transport limitation.
5. GET /api/session is private and returns safe profile/PersonalPair identity plus session-bound CSRF, never the raw session token. All private GET/POST routes are explicitly allowlisted and authenticated before any Host/checkpoint owner access. Private POST additionally requires exact Origin and session-bound CSRF.
6. Logout first saves/tears down the active profile Host; if cleanup fails it returns 503 and does not claim logout. On success it revokes all active in-memory sessions, clears CSRF state and expires the cookie. Expired active sessions trigger cleanup; an unrelated missing/invalid cookie cannot tear down another live session Host.
7. runtime/demo_host.py accepts validated owner-issued profile_id/profile_generation. Workspace storage is root/profiles/<profile_id>/<generation>/workspace; WorkspaceRef.owner_id and generation bind to the profile. Its stable logical namespace remains user so existing bundled app descriptors remain valid. GraphApplicationSupervisor owner ID/generation bind to the same profile. Installation-level CAS/Registry remains shared.
8. Profile checkpoint storage is root/profiles/<profile_id>/<generation>/checkpoints; the existing checkpoint envelope owner/generation check remains active. Legacy anonymous root/workspace and root/checkpoints are not adopted, overwritten or exposed.
9. Profile generation parent directories are created/verified with the existing no-follow private-root helper before opening Workspace. No caller-supplied profile/path can select the owner.
10. Server restart creates a fresh in-memory session owner and starts locked. Existing account/profile identity remains on disk; login is required again.

## 2. Exact verification

- python3 -m py_compile runtime/demo_host.py runtime/local_identity.py ui/server.py tests/test_demo_host.py tests/test_demo_server.py tests/test_demo_checkpoint.py tests/test_local_identity.py — passed.
- python3 -m pytest -q tests/test_demo_server.py tests/test_demo_host.py tests/test_demo_checkpoint.py tests/test_local_identity.py tests/test_session.py — 88 passed.
- git diff --check — passed.
- Real MainspaceDemoHost loopback smoke — passed: locked bootstrap, unauthenticated private denial, bootstrap-CSRF registration, login, HttpOnly/Max-Age cookie, private status, logout and revoked-cookie denial.
- New server-instance restart test — passed: account remains initialized, private route returns 401, and no Host is activated before a new login.
- Route denial matrix covers every existing private GET/POST route. Additional tests cover missing-cookie non-interference, multi-session revocation on logout, bootstrap CSRF rejection, profile-specific checkpoint root and legacy anonymous-data preservation.

## 3. Deliberately not implemented here

- Visual login/register UI and OS-owned Settings UI remain D6.4. Existing ui/index.html is not yet a finished authenticated onboarding surface; do not claim end-user Demo readiness from this backend acceptance alone.
- ProviderConnectionOwner, SecretStore/keyring and API-key CRUD remain D6.3. No API key is accepted or stored in this slice.
- Password recovery/reset, account deletion/export and explicit legacy import UI remain D6.5 or separately reviewed.
- No LAN/remote bind, CORS, OAuth/cloud, external AI invocation, new dependency, hardware/kernel/driver/VM work.

## 4. Known limitations and follow-up

- Cookie transport is HTTP loopback and therefore omits Secure; this must be revisited before any remote/HTTPS deployment. No remote deployment is authorized by this acceptance.
- Session TTL is eight hours; sessions are process-memory only and are intentionally not restored after restart.
- Account storage is one local account per installation; multi-user OS isolation and profile switching are out of scope.
- Scrypt tuning was benchmarked only on the development host; minimum-supported-hardware calibration remains open.
- Existing anonymous workspace/checkpoint data remains preserved but inaccessible to the new profile until an explicit, reviewed import flow.

## 5. Phase decision

D6.2 is ACCEPTED for authenticated HTTP route enforcement and profile-owned Workspace/Graph/checkpoint binding. D0–D5 remains a local runtime pilot; the complete end-user Demo still requires D6.3 SecretStore/provider connections, D6.4 login/register/Settings UI and D6.5 recovery/security/browser acceptance. No commit or push was performed.
