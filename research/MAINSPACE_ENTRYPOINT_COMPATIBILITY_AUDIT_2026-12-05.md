# Mainspace Entrypoint / CLI / UI Compatibility Audit — 2026-12-05

**Work package:** W1.13-B0 preflight  
**Status:** STATIC AUDIT COMPLETE; B0 extraction gate remains OPEN  
**Scope:** Source/AST inspection and import-only tests. No runtime boot, Unix
socket listener, filesystem mutation test, Guest, VM, L5 or hardware action.

## 1. Public entrypoints

| Entry | Source | Stable target / owner | Observed behavior |
|---|---|---|---|
| Installed command | pyproject.toml | ms-runtime = runtime.cli:main | Console script delegates to legacy CLI |
| Python module | runtime/__main__.py | runtime.cli.main | python -m runtime delegates to CLI |
| CLI implementation | runtime/cli.py | runtime.supervisor.Supervisor | Command adapter; subsystem imports are partly lazy |
| Web UI | ui/server.py | runtime.supervisor.Supervisor | ThreadingHTTPServer; one Supervisor is constructed per request |
| OS lifecycle API | runtime/supervisor.py | Supervisor | Owns runtime boot/shutdown, state, sessions, Mainspace, ResMgr and WireHost |
| Graph app lifecycle | runtime/graph_supervisor.py | GraphApplicationSupervisor | Separate in-process app lifecycle; not an OS process manager |
| IPC host | runtime/wire/host.py | WireHost | Owns Unix listener and connection threads; Supervisor starts/stops it |

The legacy and Graph Supervisor modules must remain separate. A prior filename
collision displaced the legacy runtime.supervisor.Supervisor and broke CLI
imports; the current import tests protect the restored split.

## 2. Static import graph

A fresh AST scan over runtime/, applications/ and ui/ found:

- 100 Python modules
- 160 local direct-import edges
- 0 strongly connected components
- 0 AST parse errors

Selected edges:

- runtime.__main__ -> runtime.cli
- runtime.cli -> runtime.supervisor plus lazy command-specific modules
- runtime.supervisor -> State/Storage/Journal/Diag/SelfCheck/Session/Policy/
  ResMgr/Power/Mainspace/WireHost/Object/FS/Mem services
- ui.server -> runtime.cli, runtime.supervisor, Gate and FS service contracts
- runtime.wire.host -> Gate contract plus wire framing
- runtime.graph_supervisor has no direct local imports in this scan; its
  collaborators are injected.

This graph excludes dynamic imports hidden in strings/configuration, callback
edges, factories, plugin discovery, subprocesses, IPC, filesystem/CAS data
references and lifecycle/resource/security edges. Zero static SCCs is not a
proof of runtime acyclicity.

## 3. CLI command inventory

All 32 registered commands were matched to their handler by source inspection:

| Command | Handler | Boundary classification |
|---|---|---|
| start / stop / restart | cmd_start / cmd_stop / cmd_restart | Runtime lifecycle, state files and possible WireHost lifecycle |
| status / doctor / metrics / events / why | matching cmd_* | Query-oriented; constructs Supervisor and restores state |
| demo | cmd_demo | May boot runtime and write demo.txt through FS Gate |
| run | cmd_run | Starts a real program through L5; prohibited on daily host |
| serve | cmd_serve | Runtime boot plus Unix socket and foreground daemon loop |
| bench / soak | matching cmd_* | Gate/handle workload and sandbox activity; not a pure import test |
| bindings / contract-tests | matching cmd_* | May generate or update files |
| examples | cmd_examples | May generate files; optional --run executes generated examples |
| catalog | cmd_catalog | Reads/prints generated contract catalog |
| identify | cmd_identify | Reads a caller-supplied application path |
| display | cmd_display | In-memory DisplayBroker smoke |
| winedisplay | cmd_winedisplay | External X11 tools via subprocess |
| cas | cmd_cas | Creates temporary storage and writes CAS data |
| dmcache | cmd_dmcache | In-memory tier model plus temporary manifest write/read |
| inputrouting / memory / health / scheduling / session | matching cmd_* | Software-level subsystem smokes; still not executed in this audit |
| sensors | cmd_sensors | Hardware sensor observation; not executed |
| zram | cmd_zram | Current smoke uses the in-process ZramPool model, not host /dev/zram |
| suspend | cmd_suspend | Current smoke exercises the in-memory SuspendManager model, not machine suspend |
| advisor | cmd_advisor | Software advisor; optional caller-supplied sample file read |
| trial | cmd_trial | Reads and executes caller-supplied Python source; arbitrary-code boundary |

The 32 command names are: start, stop, status, doctor, metrics, events, why,
restart, demo, run, bench, soak, bindings, contract-tests, examples, catalog,
identify, display, winedisplay, cas, dmcache, inputrouting, memory, health,
sensors, zram, suspend, scheduling, session, advisor, trial, serve.

No command handler was executed. The classifications above are source-derived
boundary observations, not runtime validation.

## 4. Web UI route inventory and side effects

Handler.do_GET routes:

- / and /index.html: reads static ui/index.html.
- /api/status, /api/doctor, /api/metrics, /api/events, /api/why:
  each constructs a new Supervisor, calls _restore_state, then queries state.

Handler.do_POST routes:

- /api/start: boots the runtime.
- /api/stop: requests runtime shutdown.
- /api/restart: requests restart.
- /api/demo: may start the runtime and writes demo data through Gate FS.

Important observed side effects / security boundaries:

1. Supervisor.__init__ calls runtime.storage.paths(), whose root_dir()
   executes mkdir(parents=True, exist_ok=True). Therefore even query-oriented
   API requests can create the runtime root.
2. _restore_state() re-registers in-memory services for READY/DEGRADED states;
   constructing FsService creates <runtime-root>/fs-sandbox/.
3. ResMgr performs optional read-only host disk/memory capacity observation
   during construction. This is not a write, but it is a host-observation edge.
4. /api/metrics observes a newly constructed Supervisor's collector, not a
   shared long-lived runtime collector. Per-request construction means runtime
   in-memory metrics are not inherently the same object as the active daemon's.
5. No authentication/authorization middleware was found in Handler; the
   default bind is loopback (127.0.0.1) but --host is configurable. Do not
   expose the UI on a non-loopback interface until an explicit auth and CSRF/
   origin policy exists.
6. _restore_state() is best-effort and suppresses all exceptions. It rebuilds
   some in-memory services from status, not a complete recovery of live handles,
   sessions, WireHost or process state.
7. WireHost socket pathname handling was hardened in this pass: start now fails
   closed if any path already exists (it no longer unlinks a possibly competing
   endpoint); after bind it records the socket path device/inode, and stop only
   unlinks a socket whose current lstat identity still matches. This is a
   cooperative ownership guard, not atomic storage-side fencing: lstat and
   unlink are separate operations and retain a narrow TOCTOU race. Real socket
   lifecycle validation remains open.

These are code-inspection findings only; no HTTP server was started and no route
was called.

## 5. Compatibility evidence

- tests/test_supervisor_compat.py import-only cases: 2 passed; its tmp-path
  lock mutation cases were deliberately not run.
- Added tests/test_entrypoint_import_contract.py to protect the installed
  console-script target, python -m runtime, and the distinct OS/Graph
  Supervisor import paths (2 passed).
- Added tests/wire/test_frame_contract.py (6 passed),
  tests/wire/test_host_memory.py (2 passed), and
  tests/wire/test_host_path_ownership.py (4 passed). The latter uses mocked
  socket/path metadata only; no real socket or filesystem mutation occurs.
  Unframing rejects trailing bytes, inconsistent total length and payload
  length mismatch. Valid frame encoding remains unchanged.
- Combined selected pure-memory ABI/Mainspace/Policy/Handle/Mem/MockFsBackend/
  framing/entrypoint/socket-path ownership regression: **90 passed in 0.18s**.
- tests/contract/test_abi_golden.py protects Gate ABI and legacy Mainspace
  call forms (W1.12).
- Existing tests/wire/test_reconnect.py uses real Supervisor boot, filesystem
  roots, Unix sockets and connection threads. It was not run under the current
  A-level daily-host boundary.

## 6. B0 exit-gate status

B0 is not accepted yet. Static import/entrypoint/CLI/UI mapping, pure-memory
framing/dispatch tests and mocked socket-path identity guard are complete, but
real WireHost reconnect and filesystem lock ownership behavior tests are not
run because they create host filesystem state and exercise real Unix
socket/process lifecycle. They require a separately approved disposable test
target. No package extraction is authorized by this audit. W1.11-G2 durable authority
remains separately deferred to W2.16.
