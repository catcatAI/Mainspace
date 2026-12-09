# W7.10-D6.3 ProviderConnectionOwner / SecretStore — Source Readiness

- Status: **SOURCE REVIEW ACCEPTED; implementation allowlist frozen separately**
- Date: 2026-12-09
- Parent: W7.10-D6
- Prior accepted slices: D6.1 local identity/session owners; D6.2 authenticated HTTP/profile owner binding.

## 1. Mainspace source facts

1. Mainspace currently has runtime/aiadvisor.py for optional local ONNX and llama-cpp inference. It does not contain a cloud provider registry, ProviderConnectionOwner, SecretStore, provider credential route or external provider invocation path.
2. pyproject.toml currently declares Python >=3.11 and no runtime dependencies. No keyring/SecretStorage/dbus-next Python module is installed in the current interpreter.
3. Existing account/profile/session owners are in runtime/local_identity.py. D6.2 now supplies authenticated HTTP middleware, lazy profile Host activation, profile identity/generation and private routes. D6.3 must use those owners; it must not create a second login/session system.
4. Profile metadata belongs under the authenticated profile generation. Provider metadata may be persisted there, but API key bytes must never be stored in that metadata, UserSettings, Workspace, CAS, checkpoint, diagnostics or browser storage.

## 2. Unified-AI-Project reference findings

Reference root: /home/cxuo/文件/GitHub/Unified-AI-Project. Read-only inspection covered provider base/Google/OpenAI/Anthropic/Ollama adapters, provider registry, router backend initialization, first-run detection, KeyValidator and UnifiedKeyManager.

- Provider adapters accept api_key in constructors and retain it on long-lived backend objects. GoogleAPIBackend places the key in the URL query parameter. This is not an acceptable Mainspace credential boundary; URL/query values are easily copied into proxy/access/error logs. Mainspace must not reproduce this pattern.
- UnifiedKeyManager writes internal A/B/C keys to data/secure_keys.json as JSON with chmod 0600. Provider API keys may be resolved from environment variables or legacy YAML configuration. File mode 0600 is not an OS credential vault, and environment/YAML fallback violates the D6 no-plaintext-fallback rule.
- The reference project remains useful for provider IDs, request/response adapter shapes and model-routing concepts only. Its key persistence/resolution path is explicitly not adopted.
- Provider API key presence must not automatically enable cloud routing or imply consent to disclose conversation, workspace or personal data. External invocation and per-purpose data disclosure remain separate policy gates.

## 3. Current Linux credential-vault observation (read-only)

Observed on the current Linux Mint 22.3 / Ubuntu 24.04-based development host:

- gnome-keyring-daemon is running; DBUS_SESSION_BUS_ADDRESS and XDG_RUNTIME_DIR are present.
- org.freedesktop.secrets responds to D-Bus introspection. The default alias resolves to /org/freedesktop/secrets/collection/Default_5fKeyring.
- Secret Service collection Locked properties observed false for login, Default_5fKeyring and session collections.
- libsecret GI typelib and Python gi are available. Python keyring, SecretStorage, jeepney and secret-tool are not installed/present in the active interpreter/path.
- Ubuntu apt metadata offers python3-keyring 24.3.1 and python3-secretstorage 3.3.3, but neither is installed. No apt/pip install was performed.
- No credential value was searched, read, written, deleted or changed. No keyring collection was created or unlocked by this work.

This proves the current user session has a responsive, apparently unlocked Secret Service endpoint; it does not prove application write permission or a successful credential round-trip. Live vault write/delete verification is deliberately excluded pending explicit approval for OS credential-store mutation.

## 4. Backend choice and fail-closed rule

Use the maintained Python keyring package as a cross-platform API, but do not use its automatic backend selection or a process/global default. Instantiate only the explicit platform backend class:

- Linux: keyring.backends.SecretService.Keyring (Freedesktop Secret Service; requires SecretStorage and D-Bus).
- macOS: keyring.backends.macOS.Keyring (Apple Keychain).
- Windows: keyring.backends.Windows.WinVaultKeyring (Windows Credential Locker).

The upstream keyring package declares Linux SecretStorage/jeepney dependencies and Windows pywin32-ctypes. Its docs describe automatic backend selection, a configurable Null backend and third-party alternate backends; Mainspace must bypass automatic selection, reject missing/zero-priority/unavailable backends and never fall back to keyrings.alt, plaintext files, environment variables or application config. Use the backend instance directly; do not change the process-global keyring backend. Reject any KEYRING_PROPERTY_* or KEYCHAIN_PATH environment override because built-in backend constructors may apply those properties; PYTHON_KEYRING_BACKEND and keyringrc.cfg are bypassed by direct class construction. Declare keyring>=25.7,<26 and SecretStorage>=3.3,<4 on Linux in pyproject.toml; SecretStorage brings its D-Bus transport dependency.

OS vault availability is not process isolation. In particular, the upstream keyring security notes state that macOS Keychain access may be granted to the same Python executable without prompting. D6.3 protects against accidental application/UI/config/log leakage and uses the OS vault as the persistence boundary; it does not claim to isolate malicious code running as the same OS user. That requires a separate process/OS security phase.

## 5. D6.3 owner and data boundary

- ProviderConnectionOwner is profile-generation scoped and owns provider ID, opaque connection ID, fixed endpoint ID/provider policy, credential generation, opaque SecretRef and non-secret status/timestamps. Model selection is deliberately deferred; D6.3 does not route or invoke a model.
- SecretStore owns credential bytes in the explicit OS vault. SecretRef is a random opaque handle; no secret value is persisted in profile metadata.
- First slice supports fixed provider IDs google, openai and anthropic. Do not accept arbitrary base_url or arbitrary provider IDs in this slice (avoid SSRF and credential forwarding to caller-controlled hosts). No provider network health test is included.
- GET /api/providers returns provider metadata and credential-present/status only. It never returns SecretRef or secret bytes.
- POST /api/providers/credential accepts a bounded write-only credential payload; success returns metadata only. DELETE /api/providers/credential removes the owner reference and OS-vault item. No read endpoint exists.
- Credential replace uses a new SecretRef/generation, publishes new metadata only after vault write succeeds, then attempts removal of the old item. Failed cleanup is recorded as an orphan for bounded retry; it must not roll back to exposing the old key. Delete removes the owner reference before vault deletion so the credential is no longer resolvable even if physical deletion reports an error.
- Secret resolution is an internal provider-execution capability only. It is not exposed to HTTP/UI/apps. External provider invocation is not implemented in D6.3; no API call is sent merely because a key is stored. A future execution path must separately validate explicit user consent, data class, recipient and purpose.
- Do not import or auto-migrate existing environment/.env/YAML keys. A future explicit import flow must be separately designed and must not print or log imported values.

## 6. Explicitly out of scope

No live OS keychain write/delete, package installation, external provider API request, API-key validity test, custom provider endpoint, OAuth, cloud sync, browser UI, environment injection, plaintext fallback, encrypted local vault, multi-user OS isolation, process sandbox, kernel/driver/hardware/VM work.

## 7. Reference sources

- keyring documentation: https://keyring.readthedocs.io/en/latest/ (supported OS backends, automatic selection, Null backend, API and backend security notes).
- keyring project dependency metadata: https://github.com/jaraco/keyring/blob/main/pyproject.toml (Linux SecretStorage/jeepney and Windows pywin32-ctypes platform dependencies).
- SecretStorage documentation: https://secretstorage.readthedocs.io/en/latest/ (Freedesktop Secret Service API and collection behavior).
- Mainspace reference repository provider/key-manager source files are listed in the project reference catalog; the specific paths inspected are described in section 2.

## 8. Phase decision

Source review is accepted. The implementation allowlist is frozen in records/W7_10_D6_3_IMPLEMENTATION_ALLOWLIST_2026-12-09.md. D6.3 implementation may use fake backend tests and code-level fail-closed tests. Live OS vault round-trip remains unverified and requires separate explicit authorization; no secret-store mutation has been performed.
