# Hardware Access Inventory — First-Pass Code Review

- Review date: 2026-12-05
- Scope: `runtime/**/*.py`, related CLI entry points, and directly relevant tests
- Status: `PARTIAL_CODE_REVIEWED`
- Host policy: A-level protection. The daily-use host is not an experiment target.
- Method: source inspection only. No sensor smoke, KVM probe, namespace test, privileged test, or hardware command was executed.

## 1. Executive findings

| Priority | Entry | Observed behavior | Initial policy |
|---|---|---|---|
| Critical | `runtime/l4.py` KVM API | Opens `/dev/kvm` with `O_RDWR`, issues KVM ioctls, creates VM/vCPU, maps vCPU run state, and executes guest code | `VIRTUAL_ONLY`; do not run on the protected host |
| High | `tests/test_l4.py` | Calls `kvm_available()`, `kvm_api_version()`, `kvm_status()`, and `KVMRunner().run_guest()`; tests use the real host KVM interface | `HOST_TEST_BLOCKED`; replace with mocks or run only in a disposable isolated environment approved separately |
| Medium | `runtime/sensors.py` | Enumerates and reads hwmon, EDAC and NVMe sysfs files; no write/ioctl observed in this module | `UNKNOWN_REQUIRES_REVIEW` pending per-attribute semantic approval |
| Medium | `runtime/cli.py sensors`, `tests/test_sensors.py` | CLI smoke and several tests instantiate the default reader, therefore read the actual host sysfs paths | `FIXTURE_ONLY` for routine tests; do not run host smoke as part of development |
| Medium | `runtime/selfcheck.py` | Reads selected `/sys` and `/proc` files and enumerates `/dev/dri`; does not open a DRM node in the inspected code | `READ_ONLY_REVIEW_REQUIRED`; distinguish passive file reads from device-node access |
| Medium | `runtime/l5/namespace.py` | Writes `/proc/self/setgroups`, `uid_map`, `gid_map`; invokes mount operations through libc | `ISOLATED_KERNEL_TEST_ONLY`; do not exercise on the daily host |
| Medium | `runtime/l5/supervisor.py`, `translator.py`, `landlock.py` | Uses seccomp notification ioctls, proc-fd path inspection, path opens and Landlock syscalls | `ISOLATED_KERNEL_TEST_ONLY`; not a hardware-control path, but it is active kernel interaction |
| Medium | `runtime/wine.py`, `winedisplay.py`, `trial.py`, `examples.py` | Starts external processes; Wine can execute arbitrary supplied Windows programs, while trial/examples run subprocesses | `HOST_RESOURCE_BOUNDED` / `SANDBOX_REQUIRED`; inspect exact launch policy before execution |

## 2. Detailed evidence

### 2.1 KVM — physical host virtualization interface

File: `runtime/l4.py`

- `kvm_available()` checks for `/dev/kvm`, then opens it with `os.O_RDWR` and calls `KVM_GET_API_VERSION`.
- `kvm_api_version()` does the same.
- `KVMRunner.setup()` opens `/dev/kvm` with `O_RDWR`, creates a VM, allocates guest memory, registers a userspace memory region, creates a vCPU and mmaps the vCPU run area.
- `KVMRunner.run_guest()` sets guest registers and invokes `KVM_RUN`.

This is not a passive capability check. Even the functions named “available” and “api_version” acquire a read/write device handle and issue an ioctl. The implementation is not PCI/VFIO passthrough, but it does actively use the host KVM kernel interface and is outside the preferred QEMU TCG-only development profile.

### 2.2 KVM tests — real host dependency

File: `tests/test_l4.py`

- `test_kvm_available` and `test_kvm_api_version` require the real host device.
- `test_kvm_status` calls both probes.
- `test_kvm_run_guest` creates and runs a real KVM guest.

Do not run this test module on the protected daily-use host. Refactor tests around an injected KVM device/ioctl adapter and test the orchestration with mocks. A separate VM-based verification profile would need its own explicit resource limits and approval; this inventory does not authorize it.

### 2.3 Sensor reader — sysfs read paths

File: `runtime/sensors.py`

Default roots:
- `/sys/class/hwmon`
- `/sys/devices/system/edac/mc`
- `/sys/class/nvme`

Observed operations:
- directory enumeration and globbing;
- reads of hwmon `name`, `temp*_input`, `fan*_input`, `in*_input`;
- reads of EDAC `ce_count` and `ue_count`;
- reads of NVMe controller `state`.

No write, ioctl, reset, SMART command, or device-node open was found in this module. However, “read-only” is not sufficient approval: each sysfs attribute must be checked for passive semantics and bounded access. Missing or malformed values currently disappear from the readings rather than becoming a structured unknown record; this should be considered in the future source contract.

Callers:
- `runtime/cli.py:323-326` — `cmd_sensors` invokes `smoke_sensors()`.
- `runtime/sensors.py:180` — `smoke_sensors()` creates a default `SensorReader`.
- `tests/test_sensors.py` — multiple tests create a default reader; `test_smoke_sensors` reads the host paths.

Routine tests should inject temporary fixture roots. The default-host smoke test should be separated from the unit-test suite and remain disabled under the A-level policy.

### 2.4 Self-check — passive host inspection

File: `runtime/selfcheck.py`

Observed paths:
- `/sys/fs/cgroup/cgroup.controllers`
- `/proc/pressure/memory`
- `/proc/config.gz` and `/boot/config-*`
- `/proc/self/status`
- `/dev/dri` (existence and directory listing only)
- `/sys/block/zram0` (existence only)
- `/sys/class/hwmon` (directory listing)
- `/proc/pressure/cpu` (existence only)

These are not device-control operations in the inspected implementation. They are still host observations and must be explicitly separated from fixture-only tests. In particular, presence of `/dev/dri` is not permission to open or use a DRM device.

### 2.5 Namespace and L5 kernel interfaces

Files:
- `runtime/l5/namespace.py`
- `runtime/l5/supervisor.py`
- `runtime/l5/translator.py`
- `runtime/l5/landlock.py`

Observed active kernel operations include:
- writes to the current process's namespace mapping files under `/proc/self`;
- mount namespace operations through libc;
- seccomp user-notification ioctls;
- Landlock syscalls;
- opens of paths resolved by the translator and inspection of `/proc/<pid>/fd`.

These are sandbox/kernel-boundary operations, not evidence of physical hardware control. They can nevertheless alter process isolation and mount state, so tests must remain in disposable, non-privileged or otherwise explicitly isolated test environments. The previous Landlock fail-closed repair does not by itself establish that every namespace or seccomp path is safe for host execution.

### 2.6 External process launchers

Files:
- `runtime/wine.py`
- `runtime/winedisplay.py`
- `runtime/trial.py`
- `runtime/examples.py`

These modules launch subprocesses. The exact risk depends on executable, arguments, environment, timeout, filesystem visibility and inherited device access. Do not classify subprocess execution as safe merely because the caller is a Python runtime. Review each launcher's sandbox and resource limits before enabling it in an agent/guest workflow.

## 3. Not found in this scoped scan

The first-pass search did not identify direct runtime Python implementations of:
- VFIO binding or PCI device reset;
- DMA mapping against physical devices;
- firmware/BIOS/UEFI update;
- direct NVMe admin or SMART self-test commands;
- GPU device-node opening or DRM ioctl.

This is a scoped search result, not proof that these capabilities are absent from the entire repository, dependencies, shell scripts, generated code, or future plugin paths. Treat each as `UNKNOWN_REQUIRES_REVIEW` until a repository-wide entry-point audit is complete.

## 4. Required next actions

1. Split `tests/test_l4.py` into mock-based unit tests and a separately gated integration profile. Default test discovery must not execute real KVM operations on the protected host.
2. Change sensor tests to use temporary sysfs fixtures; keep host-reading smoke out of routine tests.
3. Make self-check data sources injectable so unit tests do not inspect host paths.
4. Inventory every subprocess caller, including command construction, executable allowlist, environment, timeout, resource caps and sandbox boundary.
5. Continue repository-wide searches for device nodes, sysfs/procfs writes, ioctl/mmap, mount, raw block access, driver/firmware tools and indirect shell execution.
6. Only after the inventory is reviewed, define HAG policy IDs and the default-deny backend contract.

## 5. Verification status

- `CODE_REVIEWED`: partial, limited to the files and call sites listed above.
- `UNIT_TESTED`: not performed in this inventory task.
- `VM_VERIFIED`: not performed.
- `READ_ONLY_REVIEWED`: candidate paths identified; no paths are approved yet.
- `PHYSICAL_CONTROL_NOT_TESTED`: intentionally not tested.
- Host hardware probes, KVM tests, sensor smoke and privileged namespace tests: not run.

## 6. Follow-up: test isolation completed for two entry groups (2026-12-05)

### Sensors

- `runtime.sensors.smoke_sensors()` now accepts an optional injected `SensorReader`; the default remains the live host reader for an explicitly requested CLI smoke.
- `tests/test_sensors.py` now builds hwmon, EDAC and NVMe fixture trees under pytest's temporary directory.
- The routine sensor unit tests no longer depend on the host's real `/sys` contents.

### KVM wrapper

- `tests/test_l4.py` now mocks the `os.open` / `fcntl.ioctl` / `os.close` device boundary.
- The former real KVM guest test was removed from default unit-test discovery. The new tests verify mocked success paths and safe failure when the device is absent.
- No real `/dev/kvm` open, KVM ioctl, VM creation or guest execution was performed.

### Verification and remaining boundary

- `python3 -m pytest -q tests/test_sensors.py tests/test_l4.py`: 13 passed.
- `git diff --check`: passed at the time of the follow-up review.
- `runtime.cli sensors` still calls `smoke_sensors()` without an injected reader and therefore reads live host sysfs. It was not run and remains an explicit host-observation operation, not a routine test.
- The KVM wrapper's real integration path remains unverified. The new mock tests validate wrapper call behavior, not host KVM correctness.
- The full suite remains intentionally unrun because other tests exercise namespaces, Landlock, process execution and other host-kernel interfaces.


## 7. Security blocker found in the L5 hardware boundary review (2026-12-05)

A deeper source trace found a potentially critical policy conflict that was not visible in the initial inventory table:

1. `runtime/l5/policy.py` lists `/dev` and `/sys` as `PASSTHROUGH_PREFIXES`. The translator therefore lets the kernel resolve these paths directly rather than remapping them into the guest sandbox.
2. `runtime/l5/supervisor.py::_landlock_policy()` default policy includes `/dev` in `allowed_write`, in addition to `/dev` in `allowed_read`.
3. `runtime/l5/whitelist.py` classifies syscall `ioctl` (16) as `DIRECT`, so it is not intercepted by the seccomp notification path.
4. `runtime/l5/landlock.py` defines `LANDLOCK_ACCESS_FS_IOCTL_DEV`, but the default `READ_WRITE` handled-access mask does not include that right. Device ioctl access is therefore not restricted by this Landlock ruleset.

**Implication:** if the host user's credentials can open a device node, the current default L5 path policy may permit a guest to reach that host device through `/dev` and issue direct ioctls. In particular, `/dev/kvm` is within the passthrough prefix. This is a code-path risk, not a demonstrated exploit: no KVM device was opened and no guest was run. Actual reachability depends on host device permissions and the effective namespace credentials.

This conflicts with the A-level hardware boundary. It is a **release blocker for running untrusted guests on the protected daily-use host** until the policy is redesigned and negatively tested.

Required design direction (not yet implemented):
- Default-deny `/dev` passthrough; allow only explicitly named, reviewed pseudo-devices where necessary.
- Do not grant blanket writable access to `/dev`.
- Intercept or deny guest `ioctl` by default; allow only narrowly scoped operations on explicitly approved virtual devices.
- Include `LANDLOCK_ACCESS_FS_IOCTL_DEV` in the handled rights where supported, and treat unsupported kernels as a fail-closed condition for the hardware-safe profile.
- Review `/proc` and `/sys` passthrough separately; read-only access still exposes host state and must be explicitly justified.
- Add negative tests proving that `/dev/kvm`, `/dev/dri`, raw block devices, and unknown device nodes cannot be opened or ioctl'd by a guest under the default profile.

Do not attempt to validate this by launching a guest on the protected host. Use pure policy tests and mocked syscall-boundary tests first; any later kernel integration work requires a separate disposable environment.


Additional namespace observation: `runtime/l5/namespace.py` creates a user and mount namespace and makes the root mount propagation private, but it does not construct a private `/dev` or replace the inherited device-node tree. Therefore namespace activation alone does not remove the `/dev` passthrough concern above. This was confirmed by source inspection only; no namespace was created during this review.

## 4. L5 hardware-safe Landlock profile（第一階段實作）

本輪將 `L5Supervisor(landlock=True)` 的預設 Landlock policy 收斂為硬體安全基線：

- `/dev` 不再取得整棵目錄的 `READ_FILE` / `WRITE_FILE` 權限；只授予目錄列舉權限。
- 唯一明確允許的 device node 是 `/dev/null`，只給 `READ_FILE | WRITE_FILE`。
- `/dev/kvm`、`/dev/dri`、block device 等沒有任何允許規則。
- Ruleset 的 handled rights 加入 `LANDLOCK_ACCESS_FS_IOCTL_DEV`，但沒有任何 device path 獲得該權限，因此裝置 ioctl 預設拒絕。
- 要求 Landlock ABI >= 5；核心版本不足、無法查詢 ABI 或 ruleset setup 失敗時，既有 supervisor fail-closed 路徑以 exit 125 終止 guest。
- 移除 `/tmp`、`/home`、`/root`、`/var`、`/run`、`/sys` 的廣泛讀寫授權；若有 `sandbox_root`，只將該工作區加入讀寫白名單。
- `/proc` 仍保留唯讀，供程序執行環境及 `/proc/self/fd` 路徑使用；這是 host-state exposure，不代表完全隔離，後續仍需縮限審核。

本輪新增 `tests/l5/test_hardware_safe_profile.py`，只驗證純 policy 與 mock Landlock 呼叫；沒有執行 guest、KVM、裝置節點 open/ioctl 或核心 sandbox integration。

## 8. Guest inherited-FD boundary review and mitigation (2026-12-05)

Source review found that the supervisor child inherited the parent's open file descriptors across `fork()`. Landlock constrains future pathname-based access; it does not revoke capabilities already represented by inherited descriptors. A pre-opened device, file, or directory FD could therefore bypass the intended path boundary.

Mitigation implemented in `runtime/l5/supervisor.py`:
- After the child has sent the seccomp listener FD to the parent, it closes the listener copy and control socket.
- Immediately before `exec`, `_close_inherited_fds()` closes all descriptors >= 3 using Linux `close_range(2)`.
- On kernels returning `ENOSYS` or `EINVAL`, a bounded `resource.RLIMIT_NOFILE`-based `os.closerange()` fallback is used.
- Unexpected close errors raise and the child exits without executing the guest (fail closed).
- Standard descriptors 0, 1, and 2 remain intentionally inherited; their provenance and redirection policy remain a separate review item.

New tests: `tests/l5/test_supervisor_fd_hygiene.py` covers the close_range path, compatibility fallback, and unexpected-error fail-closed behavior. Combined with `tests/l5/test_hardware_safe_profile.py`: 6 passed. `py_compile` and `git diff --check` passed.

Scope limitation: this is unit-tested control-flow and syscall-argument behavior, not a kernel integration test. No guest was launched; no device node, KVM, namespace, Landlock kernel enforcement, or hardware interface was exercised. The overall L5 hardware release blocker remains active.

## 9. Namespace startup and sandbox-root hardening (2026-12-05)

### Namespace fail-closed

`L5Supervisor.run()` previously swallowed exceptions and ignored the result of `apply_minimal_namespace()`. When `namespace=True`, it now requires an explicit dictionary result with `ok is True`; exceptions, unavailable namespace support, or any `ok=False` result terminate the child with exit code 125 before guest exec.

`apply_minimal_namespace()` now treats uid/gid map setup, private mount propagation, and requested `/proc` mounting as mandatory. Any failure returns `ok=False`; it no longer reports success after partial setup. It no longer creates `/proc` implicitly.

### Sandbox-root handling

Before forking, `run()` now performs read-only validation of `sandbox_root`: it must be an absolute path resolving to an existing directory with read/write/search access. The canonical real path is stored back into the translator. The child no longer calls `os.makedirs()` on the host path; failure to `chdir` terminates startup with exit 125.

This removes implicit host directory creation and makes symlink resolution explicit. It does not prove the workspace is disposable or prevent a privileged external actor from replacing path components between validation and use; race-resistant directory-FD-based setup remains future work.

### Verification

New pure/mock tests:
- `tests/l5/test_supervisor_startup_policy.py`
- `tests/l5/test_namespace_fail_closed_unit.py`

Combined with FD hygiene and hardware-safe profile tests: 13 passed. `py_compile` and `git diff --check` passed. No forked guest, real namespace, mount, Landlock kernel enforcement, device node, KVM or hardware operation was performed. Existing namespace/Landlock integration tests were intentionally not run on the protected host.

## 10. Explicit Hardware-Safe L5 profile (2026-12-05)

Added an explicit `profile="hardware_safe"` mode to `L5Supervisor` and CLI `run --profile hardware_safe`. The existing default remains `legacy` to avoid silently changing existing callers.

Hardware-safe mode contract:
- Requires a Translator with an explicit sandbox root.
- Forces Landlock and user/mount namespace setup; callers cannot pass `landlock=False`, a custom Landlock dict, or `namespace=False`.
- Requires an existing sandbox directory; CLI does not create it in this mode.
- Rejects unsafe inherited standard descriptors: regular files, pipes and sockets are accepted; character devices are accepted only when `/proc/self/fd/N` resolves to `/dev/null`; other character/block devices are rejected. Closed standard descriptors are permitted.
- Uses a hardware-safe seccomp filter that returns EPERM for `ioctl`, ptrace, mount/umount, module loading, perf, bpf, userfaultfd, mknod/mknodat and io_uring_setup. The legacy filter behavior is retained.
- Landlock ABI >= 5 is mandatory. The ruleset handles every known ABI-v5 filesystem right, including device ioctl and device-node creation. `/dev` receives directory enumeration only; `/dev/null` receives read/write; the workspace receives ordinary file/directory creation and modification rights but not device-node creation or device ioctl.
- `/proc` is available only after mandatory private namespace setup and proc mounting succeeds.

The CLI parser/help was checked. Pure/mock tests cover profile contract, policy rights, seccomp action targets, stdio policy, and previous startup/namespace/FD controls: 21 passed. `py_compile` and `git diff --check` passed.

Important limits:
- This is not yet kernel-enforced integration validation. No guest, namespace, mount, Landlock enforcement, device node, KVM or hardware interface was exercised.
- Existing `legacy` mode remains intentionally permissive and is not covered by this guarantee.
- Translator still classifies `/dev` and `/sys` as passthrough paths; hardware-safe mode relies on mandatory Landlock + namespace + seccomp denial to constrain actual access.
- Path validation is not yet race-resistant directory-FD pinning.
- The seccomp syscall-number table is x86_64-specific; platform gating and architecture validation must be completed before release.
- A dedicated disposable workspace and resource-limited VM are still preferable for future kernel integration work. The protected daily host remains out of scope for guest execution.

### 10.1 Hardware-safe profile follow-up corrections

The standard-FD policy is stricter than the initial profile note: only FIFOs/pipes, PTYs under `/dev/pts/`, and `/dev/null` are accepted. Regular files and sockets are rejected because an inherited regular-file or socket descriptor is itself a host capability, even when no pathname is reopened.

The hardware-safe seccomp filter now checks `seccomp_data.arch` for `AUDIT_ARCH_X86_64` and rejects the x32 syscall bit before evaluating the x86_64 syscall table. Runtime platform gating also requires Linux x86_64/amd64.

The old-kernel FD cleanup fallback now enumerates `/proc/self/fd` and closes every descriptor >= 3 individually. Failure to enumerate or close any non-EBADF descriptor aborts guest startup. This replaces `os.closerange`, which does not expose per-descriptor close failures.

The targeted pure/mock suite now reports 24 passed. No guest or kernel security integration test was run.

### 10.2 Translator-level Hardware-Safe path policy

The previous profile boundary existed mainly in Landlock. This follow-up makes the Translator itself profile-aware:
- Hardware-safe path classification allows only read-only `/usr`, `/lib`, `/lib64`, `/bin`, `/sbin`, `/etc`, `/proc` prefixes and the exact `/dev/null` pseudo-device.
- `/dev/kvm`, `/dev/dri`, other `/dev` nodes, `/sys`, `/tmp`, `/home`, `/var`, `/run`, `/opt`, and other non-allowlisted absolute paths are remapped beneath the workspace instead of passed through to the host.
- Relative paths are also classified and remapped beneath the workspace; legacy behavior remains unchanged.
- Paths are normalized before system-prefix matching, preventing a path such as `/tmp/../dev/kvm` from inheriting `/tmp` passthrough.
- Hardware-safe seccomp additionally denies `chdir`, `fchdir`, `pivot_root`, `chroot`, `unshare`, `setns`, `name_to_handle_at`, and `open_by_handle_at`, keeping cwd fixed and blocking alternate namespace/root or handle-based access paths.
- The supervisor selects the hardware-safe Translator policy when constructing a hardware-safe profile.

Pure policy and regression tests: 63 passed across the selected set; `py_compile` and `git diff --check` passed. No kernel enforcement, guest, namespace or device tests were run.

Remaining critical issue: sandbox path operations still use string paths in the supervising process. A validated pathname can be replaced between validation and use; a pinned directory FD plus beneath-only descriptor-relative operations is the next required hardening step. Do not treat the profile as release-ready until that is addressed and kernel integration is validated in an isolated disposable environment.

### 10.3 Pinned workspace capability and descriptor-relative operations

Hardware-safe startup now pins the workspace before fork:
- `_open_pinned_sandbox()` uses x86_64 `openat2` with `O_PATH|O_DIRECTORY|O_CLOEXEC` and `RESOLVE_NO_MAGICLINKS|RESOLVE_NO_SYMLINKS|RESOLVE_BENEATH`.
- The opened object is checked through `fstat` and FD-relative `access`; it must be a directory owned by the current user and not group/world writable. Filesystem root and shared/system roots (`/tmp`, `/home`, `/root`, `/dev`, `/proc`, `/sys`, `/etc`, `/usr`, etc.) are rejected as workspace roots.
- The same pinned FD is inherited by the pre-exec child, used with `fchdir`, and passed directly to Landlock as the workspace path-beneath anchor. The guest FD cleanup closes it before exec; the supervising parent retains it for Translator operations and closes it after guest termination.
- Translator workspace opens use `openat2` relative to the pinned FD with `RESOLVE_BENEATH|RESOLVE_NO_MAGICLINKS`. Workspace `unlink`, `rmdir`, `rename`, and `mkdir` use parent directory FDs plus `dir_fd` operations. Path-based chmod/chown and FD-based metadata mutation are denied in hardware-safe mode. Non-AT_FDCWD relative dirfd paths are conservatively denied by the Translator until separately audited.
- The root pathname is no longer re-resolved per syscall; classification uses the frozen canonical string only to derive a relative name, while the pinned FD selects the actual directory object.

Additional host-surface reduction:
- Landlock no longer grants listing of `/dev`; only the exact `/dev/null` node receives read/write rights.
- `/proc` is not granted wholesale. After the private proc mount succeeds, only `/proc/self` receives read rights, preventing ordinary enumeration/read access to other host processes.
- Hardware-safe guest environment is cleared and rebuilt from a minimal `PATH`, workspace `HOME`, and C.UTF-8 locale, rather than inheriting the invoking shell's credentials/tokens.
- Seccomp also denies host-process signalling and pidfd/process_vm/kcmp access, filesystem timestamp/xattr mutation, raw I/O port controls, reboot/kexec/swap/quota controls, and the new mount API family.

Pure/mock validation for this phase: 74 passed; `py_compile`, CLI help and `git diff --check` passed. No `openat2` policy was exercised against a live guest; the openat2 calls themselves are mocked in tests, and the only actual filesystem descriptor test uses pytest temporary directories.

Release blockers remain:
- No real Landlock/Namespace/Seccomp integration test has been run in a disposable isolated VM.
- No cgroup/resource-limit enforcement is integrated; CPU/memory/disk exhaustion by a guest remains possible. A VM with hard resource limits remains mandatory for future guest testing.
- The guest still shares the host PID namespace. Seccomp blocks the known signal/pidfd/process_vm paths and Landlock exposes only `/proc/self`, but PID namespace isolation is not implemented.
- Some dirfd-relative open/stat/mutation forms are intentionally rejected rather than supported; functionality is reduced by design until those paths receive separate verification.
- The pinned directory object is fixed after `openat2`; the canonical path may be replaced before the pin operation completes, in which case the object actually opened is the one used. No path-based operation after pinning can retarget the workspace.

### 10.4 openat2 root-anchor correction

A final review caught and corrected an important openat2 detail: `RESOLVE_BENEATH` cannot use `AT_FDCWD` with a stripped absolute pathname, because that would resolve relative to the supervisor's current working directory. `_open_pinned_sandbox()` now opens `/` as a temporary `O_PATH|O_DIRECTORY|O_CLOEXEC` anchor, resolves the canonical workspace path beneath that FD with `RESOLVE_BENEATH|RESOLVE_NO_SYMLINKS|RESOLVE_NO_MAGICLINKS`, then closes the temporary root FD. The returned workspace FD remains pinned. The mock test asserts the syscall receives an FD that resolves to `/`.

### 10.5 Workspace mount-crossing guard

Workspace-relative Translator `openat2` now also sets `RESOLVE_NO_XDEV`, preventing traversal into nested bind mounts or other mount points below the pinned workspace. The guest's raw `openat2` syscall (x86_64 437) is denied by Hardware-Safe seccomp so it cannot bypass the supervised open/openat path-resolution policy. The supervisor's own parent-side `openat2` calls are unaffected because the seccomp filter is installed only in the child.

### 10.6 Network surface reduction

Hardware-safe seccomp denies socket creation and network operations (`socket`, `socketpair`, `connect`, `bind`, `listen`, `accept*`, `sendto`, `recvfrom`, `recvmsg`, and socket options). `sendmsg` is deliberately not denied because the child must use its already-created private control socket once to transfer the seccomp listener FD to the parent after installing the filter. This does not expose a guest network channel: socket creation is denied, inherited socket stdio is rejected, and the control socket is closed before exec.
