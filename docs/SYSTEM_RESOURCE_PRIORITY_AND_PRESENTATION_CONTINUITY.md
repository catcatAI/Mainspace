# System Resource Priority and Presentation Continuity

**Date:** 2026-12-05  
**Status:** Architecture requirement; policy design only. No OS scheduler, compositor, GPU, DRM, or device behavior is implemented by this document.

## 1. Normative priority order

Mainspace must enforce this service-class order:

1. **OS critical path — highest priority.** Kernel/runtime integrity, scheduler, memory reclamation needed for forward progress, IPC/control plane, security enforcement, essential storage and device-failure handling.
2. **Presentation continuity — second priority, with a protected minimum.** The display/session control plane, input path required for recovery, compositor scheduling, and a last-known-good visible state.
3. **Ordinary applications — lowest priority.** User applications, background jobs, optional AI workloads, indexing, compilation, animation-heavy content, and nonessential media work.

This is a service-class policy, not a claim that every OS daemon must always outrank every display task. OS work must be classified as critical, important, or deferrable. Only the critical path may consume the emergency reserve. Noncritical OS maintenance must not starve presentation indefinitely.

## 2. The key distinction: priority versus continuity

Presentation is lower priority than the OS, but it must not be disposable.

When the OS needs resources:
- preempt or throttle ordinary application work first;
- suspend/defer noncritical background OS work next;
- reduce presentation's optional work (animation, effects, blur, high-resolution assets, refresh rate, nonessential surfaces) only as necessary;
- preserve a minimum presentation control-plane budget and a stable visible state;
- never allow an application to monopolize compositor, input, or display-control resources.

The compositor must not need to rebuild the entire desktop just because an application stalls or an OS service performs a bounded critical operation.

## 3. Presentation continuity contract

The future Presentation Supervisor must define and enforce:

- **Last-known-good frame/state:** retain a validated scene/frame state independently of application frame production.
- **Stable fallback:** if an app stops submitting frames, keep its last valid frame or replace only its bounded region with a system-owned neutral/error surface; never interpret missing app frames as permission to clear the whole display.
- **Independent system surface:** system status/recovery UI must not depend on an ordinary app process.
- **Bounded compositor work:** per-frame node, surface, damage-region, asset decode, and time budgets; no unbounded traversal or synchronous app callback on the critical frame path.
- **Reserved minimum resources:** protected CPU scheduling budget, memory for compositor/control state, bounded queue capacity, and recovery reserve. Exact quantities are platform profiles to be measured, not invented now.
- **Input recovery path:** retain a minimal input/focus path for switching workspace, dismissing a failed app, or reaching recovery UI.
- **Graceful degradation:** disable optional effects, reduce animation, lower refresh/quality, defer expensive asset decode, and preserve readable static UI.
- **Recovery:** compositor restart or backend reset must restore from a validated scene snapshot, not trust stale application buffers.
- **No priority inversion:** lock ownership, IPC, buffer fences, and callbacks must not let a low-priority app hold a resource required by OS-critical or presentation-control work. Use bounded critical sections, priority inheritance/ceiling where supported, and asynchronous handoff.

The retained-frame contract is a software/display-stack requirement. A physical monitor can still lose signal if the kernel display driver, GPU, link, or display mode is reset. Hardware-level continuity needs separately validated backend support and cannot be promised by the software model alone.

## 4. Resource classes and pressure response

Suggested logical classes:

| Class | Examples | Pressure behavior |
|---|---|---|
| OS-critical | scheduler/control plane, memory safety/reclaim progress, security, essential IPC | Protected; may preempt lower classes |
| Presentation-control | compositor control, input recovery, shell status surface | Protected minimum; may borrow briefly, must remain bounded |
| Presentation-quality | animation, blur, transitions, high-res decode, optional media | First presentation work to degrade |
| App-interactive | foreground application computation | Throttle under OS pressure; preserve state |
| App-background | indexing, batch jobs, idle AI inference, prefetch | Pause/defer/cancel according to policy |

The exact mapping from service to class must be explicit and auditable. Foreground status alone must not grant an app authority over OS or compositor resources.

## 5. Pressure state machine

Use explicit states, with hysteresis to prevent oscillation:

- **NORMAL:** all classes receive configured budgets.
- **CONSTRAINED:** stop speculative app work, reduce background concurrency, cap app memory/CPU growth.
- **OS_CRITICAL:** reserve OS-critical resources; pause/throttle ordinary apps; freeze nonessential presentation effects; keep static presentation continuity.
- **RECOVERY:** release pressure gradually, restore optional quality in stages, and avoid restarting all suspended workloads at once.

Transitions must use measured signals (memory pressure, run-queue delay, I/O latency, compositor deadline misses, backend health), not a single CPU percentage. Entry and exit thresholds require hysteresis and minimum dwell periods. Recovery must be gradual.

## 6. Scheduling and isolation rules

- Do not run ordinary app code inside compositor or OS-critical threads.
- Do not execute untrusted callbacks while holding scheduler, compositor-global, or OS metadata locks.
- Use bounded message queues and reject/coalesce stale frame submissions.
- Apply per-app CPU, memory, I/O, surface, frame-rate, and asset-decode budgets.
- Keep OS-critical and presentation-control memory reservations separate from app reclaim domains where the eventual kernel design permits.
- Do not let application allocation failure cascade into compositor allocation failure.
- Avoid hard real-time claims until the scheduler, interrupt paths, drivers, and worst-case execution times are measured.
- Never use unbounded "highest priority" threads as a substitute for resource budgets; that can starve the rest of the system.

## 7. Linux black-screen observation: diagnostic boundary

A brief black screen followed by recovery is consistent with several possible display-path events, including compositor/display-server restart, GPU driver reset, display modeset or link retraining, monitor signal renegotiation, or a power-management transition. It does **not** by itself prove that Linux gave applications too much priority or that the OS scheduler is misconfigured.

A diagnosis requires timestamp-correlated system and display logs, kernel messages, compositor/session logs, GPU/driver details, and whether the monitor reports loss of signal. Do not change kernel parameters, drivers, power settings, or display modes as an experiment without a separate risk review.

## 8. Implementation sequence

1. **P0 — policy contract:** specified in this document.
2. **P1 — pure software arbiter:** implemented in `runtime/resource_priority.py`; focused tests pass. Uses synthetic metrics only and makes no OS scheduler/device calls. See `records/RESOURCE_PRIORITY_ARBITER_P1_2026-12-05.md`.
3. **P2 — Presentation integration:** implemented in `runtime/presentation_supervisor.py`; retains last-known-good SceneFrame, owns independent shell/fallback descriptors, bounds/coalesces submissions, and tests app stalls/recovery. See `records/PRESENTATION_SUPERVISOR_P2_2026-12-05.md`.
4. **P3 — software lifecycle/deadline model:** implemented in `runtime/frame_scheduler.py`; deterministic frame deadlines, bounded queue, stale-frame coalescing, deferred/expired/missed work, and synthetic priority-inheritance analysis. Focused P1/P2/P3 regression: 42 passed. See `records/PRESENTATION_P3_FRAME_DEADLINE_2026-12-05.md`.
5. **P4a — multi-resource budget model:** implemented in `runtime/resource_budget.py`; includes CPU time, memory capacity/bandwidth, storage bandwidth/IOPS/queue slots and network bandwidth. Minimum reservations are fail-closed, surplus is priority allocated with same-class fair sharing. Synthetic storage/memory/network pressure inputs now participate in P1 state transitions. Focused regression: 57 passed. See `records/PRESENTATION_P4A_MULTI_RESOURCE_BUDGET_2026-12-05.md`.
6. **P4b — metrics provider and dry-run decision stream:** next; define injected provider contracts and replayable samples. Begin with synthetic providers only. Host metrics remain out of scope until separate approval.
7. **P5 — OS resource integration:** observation-only first, through explicitly injected providers; no automatic scheduler changes.
8. **P6 — platform resource enforcement:** only after design review and isolated test environment; evaluate per-device I/O control, memory bandwidth, network shaping, starvation, lock inversion, and recovery. Do not assume every platform supports hard reservations.
9. **P7 — real display backend:** separate device-risk review. No daily-host GPU/DRM/driver experiments under the current hardware safety boundary.

## 9. Acceptance criteria

- Synthetic OS-critical pressure reduces app/background work before destroying presentation state. P1 now verifies the advisory policy decision; P2 must verify actual retained scene/fallback behavior in a software-only model.
- A stalled app cannot clear or stall the system-owned shell surface. P2's software model now verifies independent shell state and app-local fallback descriptors.
- Last-known-good frame/state remains selected while app submissions stop. P2's software model now verifies retention; physical display continuity remains unverified.
- Presentation quality degrades in a deterministic order and recovers with hysteresis.
- No untrusted app callback executes on the compositor critical path.
- Priority inversion scenarios are covered by bounded software tests; P3 models inheritance but does not validate real mutex/scheduler behavior.
- Frame deadline, expired, deferred, and coalesced work paths are covered by deterministic synthetic tests.
- Tests distinguish policy simulation from actual scheduler/kernel/display validation.


## 10. Multi-resource budgets and bandwidth isolation

CPU priority alone is insufficient. A process can leave CPU available while monopolizing a shared storage device's throughput, IOPS, or request queue. The OS may then be unable to complete journal, metadata, service startup, paging/reclaim-related, or recovery I/O. Mainspace therefore treats **priority** and **resource reservation/caps** as separate controls.

The resource model must account for distinct dimensions and contention domains:

| Resource dimension | Example contention domain | Why it is separate |
|---|---|---|
| CPU time | CPU set / scheduling pool | Execution time and run-queue pressure |
| Memory capacity | NUMA node / memory pool | Resident capacity and reclaim pressure |
| Memory bandwidth | Memory controller / NUMA node | A workload can saturate memory channels without exhausting capacity |
| Storage bandwidth | Physical/shared block device | Sequential throughput contention |
| Storage IOPS | Physical/shared block device | Random small-I/O contention differs from throughput |
| Storage queue slots | Device/controller queue | One app must not fill every outstanding request slot |
| Network bandwidth | NIC / link / traffic class | Background sync must not starve control-plane traffic |

Each device or shared path is a separate contention domain. All consumers sharing the same physical bottleneck must map to the same domain; separate partitions on one disk do not create independent physical bandwidth. Stacked devices (device mapper, RAID, namespaces) require topology-aware mapping to avoid double counting or missing shared bottlenecks.

### Reservation and allocation rules

- Every consumer declares a minimum service floor and a desired ceiling for each resource domain.
- Reserve OS-critical and presentation-control minimums before allocating application demand.
- If minimum reservations exceed declared capacity, report an infeasible plan; never silently overcommit and claim the guarantees still hold.
- Allocate remaining capacity by OS-critical → presentation-control → interactive app → background app.
- Consumers at the same priority share surplus through deterministic fair allocation, not identifier-order preference.
- Apply independent budgets for storage throughput, IOPS and queue slots. Limiting MB/s alone does not stop small random I/O from exhausting IOPS or request queues.
- Include tail-latency and queue-wait observations in pressure decisions. Bandwidth utilization alone can hide severe tail-latency problems.
- Preserve a small OS I/O path for journal/metadata/recovery and a Presentation-control path for required state/assets; ordinary app I/O must not consume every queue slot.
- Admission control must reject or defer work before it enters an unbounded device queue. Per-app queues must be bounded.
- A foreground app does not receive unlimited bandwidth. It remains subject to the same per-domain caps and reservations.

### Software reference implementation

- `runtime/resource_budget.py` defines CPU_TIME, MEMORY_CAPACITY, MEMORY_BANDWIDTH, STORAGE_BANDWIDTH, STORAGE_IOPS, STORAGE_QUEUE_SLOTS and NETWORK_BANDWIDTH.
- `ResourceCapacity` identifies a dimension, contention-domain ID and synthetic units per accounting window.
- `ResourceDemand` declares owner class, consumer, minimum and desired amounts.
- `ResourceBudgetArbiter` reserves minimums, fails closed when infeasible, then allocates surplus by priority and fair sharing within each class.
- `runtime/resource_priority.py` accepts synthetic storage bandwidth/IOPS/queue/tail-latency, memory-bandwidth and network-bandwidth pressure inputs with escalation and hysteresis.
- Focused regression across resource budgets and Presentation P1–P3: 57 passed. See `records/PRESENTATION_P4A_MULTI_RESOURCE_BUDGET_2026-12-05.md`.

These are synthetic units and policy decisions, not enforced bandwidth guarantees. No host metrics, cgroups, block devices, memory controllers, NICs or kernel interfaces are accessed.

### Future platform enforcement boundary

On Linux, future adapters may investigate cgroup v2 I/O controls (such as per-device weight/max), CPU and memory controllers, network traffic control, and hardware-specific memory-bandwidth controls where supported. These mechanisms have different semantics and availability; not every device can guarantee strict bandwidth reservations. Device firmware, internal garbage collection, retries, thermal throttling and hardware faults can still violate expected service rates. Any real enforcement requires a capability probe, measured device topology, explicit failure policy and isolated platform validation. It is not part of the daily-host software-only phase.


## 11. P4b：Synthetic Metrics Replay 與決策追溯

已新增純軟體決策管線：

- `runtime/resource_decision.py`：`MetricsSnapshot`、`DomainMetric`、`SyntheticMetricsProvider`、`ResourceDecisionPipeline`、`DecisionTrace` 與 `ReplayReport`。
- 每份 snapshot 有單調 sequence/timestamp，將 aggregate pressure 與每個 contention domain 的量測綁成同一個不可變輸入；domain 壓力採最大值聚合，避免單一飽和磁碟被健康磁碟平均掩蓋。
- 管線依序執行 P1 pressure state、P4a resource allocation、P2 Presentation Supervisor、P3 frame scheduler；各階段 trace 都引用同一 snapshot sequence。
- Resource allocation infeasible 時 fail closed：保留目前可見狀態、記錄錯誤，且不提交新的 scheduler work。
- CPU_TIME allocations 會轉成四種 WorkClass 的獨立 class budget；總預算與 class budget 同時限制 dispatch，避免 App 消耗 OS 或 Presentation 保留額度。
- Trace schema version 1，event sequence 穩定；記錄壓力轉換理由、domain 壓力、每筆 allocation/throttle、frame submission、last-known-good 數量、deadline/queue 結果。
- Trace event ring 有明確上限；溢位時丟棄最舊事件並累計 `dropped_events`。Replay snapshot、domain metric、capacity、demand、frame input 均有數量上限。
- `replay_report()` 提供 decisions、trace events 與 drop count，可用同一組 synthetic snapshots 驗證決策與 trace 確定性。

P4b focused regression：**71 passed**（P1/P2/P3/P4a/P4b 合併測試）。`py_compile` 與 `git diff --check` 通過。

限制：這是可重播的 policy/reference pipeline，不是即時 metrics collector、kernel scheduler、cgroup controller、I/O shaper、真實 compositor 或 device queue。DomainMetric 由呼叫端提供；本階段不讀取 /proc、sysfs、psutil、diskstats、cgroups、NIC 或任何主機資源。CPU/storage capacity 仍是 synthetic units，不構成實際服務保證。
