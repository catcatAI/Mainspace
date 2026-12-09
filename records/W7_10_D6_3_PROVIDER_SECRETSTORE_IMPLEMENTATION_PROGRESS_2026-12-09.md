# W7.10-D6.3 ProviderConnectionOwner / SecretStore — Implementation Progress

- Status: **SUPERSEDED — live round-trip ACCEPTED 2026-12-09 (see final section); credential-save UI enablement remains a separate Demo B slice**
- Date: 2026-12-09
- Frozen allowlist: records/W7_10_D6_3_IMPLEMENTATION_ALLOWLIST_2026-12-09.md
- Source review: records/W7_10_D6_3_PROVIDER_SECRETSTORE_SOURCE_READINESS_2026-12-09.md

## 1. Implemented inside the frozen allowlist

1. pyproject.toml declares keyring>=25.7,<26 and Linux-only SecretStorage>=3.3,<4. After explicit user approval, keyring 25.7.0 and SecretStorage 3.5.0 plus dependencies were installed only into /tmp/mainspace-d6-3-vault-packages via pip --target; system Python was not modified.
2. runtime/secret_store.py provides an OS-vault-only SecretStore. It explicitly imports Linux Secret Service, macOS Keychain or Windows Credential Locker backends; it rejects KEYRING_PROPERTY_* and KEYCHAIN_PATH overrides, does not call keyring automatic selection, mutate the process-global backend or fall back to file/environment/YAML storage. Backend imports are lazy, so Mainspace can start even when the package is absent; provider writes fail closed.
3. SecretStore uses profile/generation/provider/opaque-SecretRef scoped account names. Its only public operations are put/delete; the future provider-resolution hook is private and not exposed by HTTP. Error responses do not include backend exception text or secret values.
4. runtime/provider_connections.py persists only metadata under profiles/<profile_id>/<generation>/providers/connections.json with private directory/file permissions and atomic replacement. Fixed provider IDs are google/openai/anthropic, each maps to a fixed endpoint ID. No arbitrary URL, model selection, SecretRef or secret value is returned by GET.
5. Credential replacement stages an opaque pending reference before vault write, publishes a new generation only after write succeeds, and queues the previous opaque reference for cleanup. Failed cleanup remains an orphan status; delete removes the active metadata reference before attempting vault deletion. Ambiguous write failures retain only an opaque pending reference.
6. ui/server.py exposes authenticated GET /api/providers, POST /api/providers/credential and POST /api/providers/credential/delete. Existing session, Origin and CSRF middleware applies. API key input is bounded/write-only; GET and mutation responses never echo key bytes. There is no external provider invocation or key validity network test.
7. Tests use injected in-memory fake backends only. They cover explicit platform backend class selection, ignoring global backend override, unavailable backend fail-closed, profile isolation, metadata permissions/schema, replace/delete/orphan behavior, no secret serialization and authenticated HTTP write-only routes.

## 2. Verification

- Exact py_compile set for D6.1/D6.2/D6.3 runtime and test modules — passed.
- Selected suite: tests/test_secret_store.py, tests/test_provider_connections.py, tests/test_demo_server.py, tests/test_demo_host.py, tests/test_demo_checkpoint.py, tests/test_local_identity.py, tests/test_session.py — **102 passed**.
- git diff --check — passed.
- Initial pip install --user was refused by PEP 668; creating a venv was unavailable because python3-venv/ensurepip is not installed. No --break-system-packages override and no apt/system package operation was attempted.
- With user approval, keyring 25.7.0, SecretStorage 3.5.0 and dependencies were installed into isolated target /tmp/mainspace-d6-3-vault-packages using pip --target; system Python was not modified.
- Under PYTHONPATH=/tmp/mainspace-d6-3-vault-packages, SecretStore() loads explicit freedesktop-secret-service backend and reports backend_available=true; SecretStorage D-Bus session connection succeeds. This proves backend import and bus connectivity, not a successful credential operation.
- The actual temporary vault write/read/delete command was blocked by the execution environment safety gate before it ran. No credential item was created, read or deleted. Do not attempt alternate command forms to bypass this gate. Live round-trip remains unverified.
- Without the temporary PYTHONPATH, the default system interpreter still lacks keyring and credential POST correctly fails closed with 503. A normal project install must install pyproject dependencies into the actual application environment before runtime can use the vault.

## 3. Not yet verified / blocked boundary

- No live OS keyring credential was written, read or deleted. The Secret Service D-Bus connection is available, but a real application write/read/delete round-trip has not been demonstrated.
- Packages are present only in the isolated /tmp target; the system Python/application environment was not changed. The normal app interpreter still reports backend unavailable until its supported install process installs the declared dependencies.
- The user explicitly authorized dependency installation and one temporary round-trip. Package installation into /tmp succeeded, but the execution safety gate blocked the credential-operation command before execution. D6.3 must not be called fully operational until a supported, non-bypass verification path is available and the exact write/read/delete round-trip passes.
- No external provider request, API-key validity check, provider model call, arbitrary endpoint, or data disclosure was attempted.

## 4. Next action

D6.3 is provisionally CODE IMPLEMENTED + MOCK/HTTP TESTED, with LIVE PLATFORM ACCEPTANCE DEFERRED as a Demo release blocker. The user approved moving to D6.4 without accepting D6.3. No credential write/read/delete operation has been completed; do not bypass the execution safety gate. Ordinary UI credential mutation remains disabled until supported live round-trip acceptance. No real provider API key or external provider request. D6.4 onboarding/Settings UI is now accepted as a bounded UI slice; its provider-key mutation remains disabled. D6.5 is the next work package.


## 5. Live OS Vault round-trip acceptance (2026-12-09)

- The user explicitly approved one temporary-secret live round-trip (and separately chose no external provider call for now). An operator script outside the repo exercised the shipped `SecretStore` public put/delete plus its internal provider-execution resolve hook against the explicit freedesktop Secret Service backend, with keyring/SecretStorage loaded only from the existing `/tmp/mainspace-d6-3-vault-packages` target (system Python unchanged).
- Result: backend `freedesktop-secret-service` available; unique random ref absent before write; put succeeded; read-back matched; delete succeeded; absence verified after delete. The secret value was never printed or logged. **D6.3 live round-trip gate ACCEPTED** for this Linux/Secret Service platform.
- This does not by itself enable the Settings credential UI (`liveVaultAccepted=false` remains until the Demo B credential-save/consent slice), does not call any provider, and does not verify other platforms. Resolved secret access remains internal-only and is not exposed over HTTP.
- Next Demo B slice: credential-save enablement decision + consent/provider-invocation interface (fake-first, no external call without a user-entered credential and explicit authorization), each with source review + frozen allowlist.
