# Disposable E0 Measurement Target Availability and Control-Plane Readiness Review

**Work package:** W4.15-A3.12.43  
**Date:** 2026-12-09  
**Disposition:** ACCEPTED — documentation-only/static discovery; target availability NOT READY  
**Authority:** A3.12.38 target admission checklist; A3.12.42 Gate/Graph integration boundary review

## 1. Decision

No currently evidenced environment is admitted as the disposable E0 measurement target.

The connected development host is an interactive GNOME/Linux development machine, not a disposable isolated runner. Its observed user cgroup hierarchy does not enforce finite CPU or memory quotas at the inspected user/application scopes. The project worktree contains no CI workflow, container build/compose definition, E0 manifest or runner harness. Docker/Podman/nerdctl/ctr are absent and their common local sockets are absent. Although systemd user manager, systemd-run, bubblewrap and unshare executables exist, their presence does not prove a safe isolation boundary, enforced quotas, independent teardown or artifact custody.

The private GitHub repository metadata is accessible. For the current local HEAD SHA, GitHub Actions returned no workflow runs for push or pull_request events and the combined commit status returned no status entries. This is only a point-in-time observation for that exact SHA; it does not prove Actions are disabled or that no external CI service exists.

Therefore:
- E0 target: **NOT READY**.
- No-op target lifecycle/teardown proof: **NOT PERFORMED**; there is no admitted disposable target on which to perform it.
- Graph resource/callback workload: **NOT AUTHORIZED**.
- No Runtime/tests/build changes, package installation, target provisioning, container/VM creation, stress/hung-callback experiment, quota selection or development-host mutation occurred.

## 2. Evidence collected

### 2.1 Repository-local discovery

Repository: private GitHub repository catcatAI/Mainspace  
Local branch: master  
Local HEAD observed: fb03eff92ea26ef9e9c89a9fc9dfa46a01c01009

Read-only worktree search (excluding .git, .venv and venv) found no:
- .github/workflows files;
- Dockerfile or Compose definition;
- tox.ini, noxfile.py or Makefile runner;
- E0 target manifest or dedicated runner configuration.

The tracked-file inventory also returned no matching workflow/container/runner/E0 manifest paths. Root pyproject.toml declares the Python package and pytest configuration only; it does not define a build-system backend, CI runner, target image, resource quota or isolation lifecycle.

The current worktree contains many uncommitted project changes. No operation in this review altered or cleaned them.

### 2.2 GitHub repository/CI observation

The GitHub connector confirmed:
- repository catcatAI/Mainspace exists and is private;
- default branch is master;
- current local HEAD SHA used for the query was fb03eff92ea26ef9e9c89a9fc9dfa46a01c01009;
- workflow runs for that SHA with event=push: empty;
- workflow runs for that SHA with event=pull_request: empty;
- combined commit status entries for that SHA: empty.

No workflow run or status evidence exists for this exact commit. The repository metadata endpoint does not expose Actions enablement or every external CI integration. Thus the correct conclusion is “no CI evidence found for this commit,” not “GitHub Actions or all CI is disabled.”

### 2.3 Connected host and cgroup observations

Observed development host:
- Linux x86_64, kernel 7.0.0-44-generic;
- CPython 3.12.3, GCC 13.3.0;
- glibc 2.39;
- 12 logical CPUs reported to the process;
- current process cgroup is under the interactive user GNOME Terminal scope;
- systemd user manager is running (systemd 255.4);
- cgroup v2 is mounted.

Read-only inspection of the accessible user hierarchy found:
- user.slice: memory.max=max, cpu.max=max 100000, pids.max=max;
- user-1000.slice: memory.max=max, cpu.max=max 100000, pids.max=36647;
- user@1000.service: memory.max=max, cpu.max=max 100000, pids.max=max;
- app.slice: memory.max=max, cpu.max=max 100000, pids.max=max;
- current application/terminal child cgroup path was not independently inspectable at the exact path after the short-lived inspection process exited.

The observed ancestors therefore provide no finite CPU or memory quota for a test workload. A process-count ceiling at a broad user slice is not a per-target PID quota and is not a complete isolation boundary. The host must not be used for stress, memory pressure, callback hang or benchmark workloads.

### 2.4 Available executables are not target proof

Read-only command discovery found:
- systemd-run: present;
- bubblewrap (bwrap): present;
- unshare and nsenter: present;
- docker, podman, nerdctl, ctr: not found;
- common Docker/Podman sockets: absent.

No tool was invoked to create a namespace, scope, unit, container or process sandbox. No control-plane dry run was performed.

A systemd user manager could be a future orchestration component, but the current user/application hierarchy has no evidenced finite CPU/memory quotas or independent disposable-runner boundary. bubblewrap/unshare alone do not provide an enforceable aggregate resource budget, immutable runner image, trusted teardown controller or proof that descendants and external resources are reclaimed. Tool availability is not sufficient for admission.

## 3. Target admission matrix

| Requirement | Evidence now | Disposition |
|---|---|---|
| Frozen target image/digest | None | NOT READY |
| Unique target/run identity and owner | None | NOT READY |
| Exact OS/kernel/Python/allocator/build manifest | Host facts only; no target manifest | NOT READY |
| Enforced finite CPU quota | No finite quota in inspected user ancestors | NOT READY |
| Enforced finite memory quota | memory.max=max in inspected user ancestors | NOT READY |
| Enforced target PID/thread quota | Only broad user-slice pids.max=36647 observed | NOT READY |
| Bounded scratch/artifact storage | None | NOT READY |
| No shared writable home/project/credentials | Interactive development host shares user context | NOT READY |
| Network disabled by default | No target policy | NOT READY |
| Independent process-tree containment | None evidenced | NOT READY |
| Independent target teardown authority | None evidenced | NOT READY |
| Post-teardown process/resource verification | Not performed | NOT READY |
| Raw evidence/artifact hashes | No target artifacts | NOT READY |
| Independent review | Not applicable until target candidate exists | NOT READY |

All requirements are conjunctive. No partial host capability can be treated as satisfying the target gate.

## 4. No-op control-plane check: required procedure, not executed

A later target owner must first supply a disposable target candidate and prove, without running Graph workloads:

1. The target has a unique run ID, immutable image identity and explicit owner.
2. CPU, memory, PID/thread, file descriptor, scratch storage and wall-clock limits are enforced by the target controller and are observable from inside and outside the target.
3. Source inputs are read-only; outputs are written only to a dedicated bounded artifact area.
4. No writable mount exposes the daily project tree, home directory, credentials, SSH agent, desktop session or unrelated user data.
5. Network is disabled by default.
6. A minimal no-op process can be launched inside the target and is visibly owned by the target controller.
7. The controller can stop and dispose of the entire target independently of the workload process.
8. After disposal, the controller verifies that the process tree, target cgroup/VM/container, scratch resources and temporary artifacts are gone; an accepted termination request alone is not proof.
9. The development host and unrelated user processes remain unaffected.
10. Raw control-plane evidence, target manifest, source/image hashes and teardown verification are retained for independent review.

The no-op check must not deliberately hang a Graph callback, allocate stress memory, saturate CPU/PIDs, build the native probe or run the Graph measurement matrix. Those are later workload gates.

Because no target is admitted, none of these steps was executed in A3.12.43.

## 5. Candidate direction for the next proposal

The next work item should prepare a provisioning proposal and explicit authorization package, not provision anything.

Candidate A — externally hosted ephemeral CI runner:
- Prefer a fresh per-job disposable runner/VM with documented image identity and enforced resource limits.
- Require evidence that the runner is isolated from the daily workstation and is destroyed after each job.
- Verify whether the provider exposes sufficient CPU/memory/PID/storage limits and raw telemetry for the planned resource profile.
- Confirm private repository access, credential scope, artifact export and network policy.
- A successful GitHub Actions run must not be assumed: this repository is private and no run/status exists for the inspected HEAD.

Candidate B — separately managed disposable VM/runner:
- A dedicated hypervisor or remote runner controller owns creation, quotas, snapshot identity, process containment and destruction.
- The target receives only read-only source inputs and a bounded artifact output channel.
- The development host is not the controller or workload target.
- Provisioning, quota configuration, network policy and teardown need an explicit separate approval.

Rejected for current admission:
- the daily GNOME development host;
- an ad hoc shell scope or user systemd unit without a separately evidenced resource boundary;
- bubblewrap/unshare alone;
- a persistent self-hosted runner sharing the developer home/project tree;
- any target whose teardown depends on the callback under test.

No candidate is selected in this review. A3.12.44 must compare concrete available provider/host options and present exact resources, trust boundaries, cost/ownership, quotas, image, artifact handling, no-op test and teardown procedure for approval.

## 6. Phase-closure issue classification

### Confirmed environment gaps
- No repository-local CI workflow or target/runner manifest was found.
- No local Docker/Podman-compatible daemon/socket was found.
- The inspected development-host user cgroup ancestors have unlimited CPU and memory ceilings.
- No independent target controller or teardown evidence is available in this session.
- No no-op target-control check has been run.

### Unverified external possibilities
- GitHub Actions may be enabled or disabled; repository metadata and empty runs for one SHA do not answer that.
- An external CI service or separate runner may exist outside this repository/host; no evidence was available in the inspected context.
- A separately administered VM/hypervisor may be available, but it has not been identified or authorized.

### Accepted limitations
- This is static discovery only; it does not prove that no external runner exists.
- systemd-run, bubblewrap and unshare being installed does not establish target readiness.
- No numeric resource quota or profile value is inferred.
- Graph lifecycle runtime remains NOT READY; Gate v2 acceptance does not waive callback, receipt, resource-handoff or measured-profile gates.

## 7. Acceptance boundary and next work

A3.12.43 is ACCEPTED for static target-availability discovery only. The result is **E0 target NOT READY**.

Next: **W4.15-A3.12.44 — Disposable E0 Target Provisioning Proposal and Explicit Authorization Package (PROPOSED; documentation-only)**. Compare concrete external ephemeral runner and separately managed disposable VM/runner candidates, define exact isolation/quota/artifact/no-op/teardown requirements, and present the smallest safe provisioning plan for explicit approval. Do not provision, install, configure, create a VM/container/runner, alter host cgroups, change network policy or execute a no-op process until separately approved.

Graph Runtime, callback workload, resource stress, hung-callback tests and measured GraphLifecycleResourceProfile remain blocked.

No Runtime/test/build changes, tests, py_compile, package installation, target provisioning, VM/container creation, stress/benchmark/hung-callback experiment, numeric quota selection, commit or push occurred.
