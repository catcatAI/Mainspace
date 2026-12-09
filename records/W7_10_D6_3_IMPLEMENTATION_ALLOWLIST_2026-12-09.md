# W7.10-D6.3 ProviderConnectionOwner / SecretStore — Implementation Allowlist

- Status: **FROZEN BEFORE IMPLEMENTATION**
- Date: 2026-12-09
- Source review: records/W7_10_D6_3_PROVIDER_SECRETSTORE_SOURCE_READINESS_2026-12-09.md
- Parent plan: plans/MAINSPACE_MASTER_EXECUTION_PLAN.md

## 1. Allowed files

1. pyproject.toml — add only keyring>=25.7,<26 and Linux SecretStorage>=3.3,<4; no install or environment mutation.
2. runtime/secret_store.py — new SecretStore protocol/owner, explicit platform backend selection, reject KEYRING_PROPERTY_* and KEYCHAIN_PATH overrides, fail-closed availability, opaque SecretRef, put/delete and internal-only resolution boundary. Do not use automatic backend selection or global backend mutation.
3. runtime/provider_connections.py — new profile-generation-scoped ProviderConnectionOwner, fixed provider catalog (google/openai/anthropic), metadata-only persistence, credential generation/rotation/delete and orphan cleanup state.
4. ui/server.py — authenticated GET /api/providers, POST /api/providers/credential and POST /api/providers/credential/delete routes; strict field allowlists, bounded input, existing session/CSRF/Origin middleware, metadata-only responses. Do not add provider invocation or a secret GET route.
5. tests/test_secret_store.py — fake backend contract, explicit backend selection, missing/locked/unavailable backend fail-closed, no fallback, no secret logging/serialization.
6. tests/test_provider_connections.py — profile isolation, metadata schema, opaque refs, replace/delete/orphan behavior and generation mismatch denial.
7. tests/test_demo_server.py — provider route auth/CSRF, write-only response, size/provider validation, no secret reflection and profile binding.
8. docs/LOCAL_ACCOUNT_AUTHENTICATION_AND_PROVIDER_CREDENTIAL_ARCHITECTURE.md — D6.3 implementation details and limits only.
9. records/W7_10_D6_3_PROVIDER_SECRETSTORE_IMPLEMENTATION_ACCEPTANCE_2026-12-09.md — exact evidence/acceptance record.
10. plans/MAINSPACE_MASTER_EXECUTION_PLAN.md, PROJECT_STATUS.md, docs/README.md, records/README.md — phase status and index only.

## 2. Excluded files and operations

- ui/index.html and all visual login/provider settings UI (D6.4).
- runtime/local_identity.py, runtime/session.py, runtime/demo_host.py, checkpoint schema, app descriptors and unrelated runtime modules.
- Provider network adapters, external AI calls, model routing, health-check requests, provider API key validity tests or consent bypass.
- Arbitrary endpoint/base_url, custom providers, OAuth, cloud sync, environment/.env/YAML import, plaintext JSON, local encrypted-vault fallback.
- OS keyring write/delete/rotation round-trip, package installation, apt/pip changes, keyring collection creation/unlock, secret-tool/gdbus mutation, external API requests.
- Hardware, kernel, drivers, VM, LAN bind, CORS, cloud resources, commit/push/history rewrite.

## 3. Acceptance oracles

- Only explicitly selected OS backend classes are eligible; keyring auto-selection, Null backend, keyrings.alt, file/environment fallback and process-global backend mutation are rejected.
- If backend module/service/collection is missing, locked, denied or fails, credential operations fail closed and provider status reports unavailable; no alternate persistence is attempted.
- Secret values are never present in GET output, metadata JSON, logs, exception strings, checkpoints, Workspace/CAS, or test failure diagnostics.
- Provider metadata and SecretRef are bound to exact authenticated profile ID/generation; a second profile cannot list, replace, resolve or delete another profile's credential.
- Provider IDs and endpoints are fixed/allowlisted; no arbitrary URL/SSRF path.
- Key write is bounded and write-only. Replace publishes new metadata only after vault write; old secret cleanup failure is represented without restoring the old credential reference. Delete removes the resolvable owner reference first.
- No provider invocation or implicit data disclosure occurs. A stored key is not consent.
- Live OS vault write/delete acceptance remains BLOCKED until the user separately authorizes a temporary test credential write and deletion. D6.3 may not be declared fully operational while that integration test remains unperformed.

## 4. Test policy

Run only named D6.3 tests plus the exact D6.2 identity/server regression files. Use fake keyring backend in tests. Never use a real API key. Do not mutate the user's live keyring in an automated test. No broad pytest.
