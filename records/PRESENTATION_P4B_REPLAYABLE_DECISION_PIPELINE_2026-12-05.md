# P4b — Replayable Resource Decision Pipeline

**日期：** 2026-12-05  
**狀態：** IMPLEMENTED / TESTED（synthetic in-memory reference only）

## 目標

將 P1 Resource Priority Arbiter、P4a Multi-resource Budget Arbiter、P2 Presentation Supervisor 與 P3 Frame Deadline Scheduler 串成可重播、可追溯的 dry-run pipeline。所有階段必須使用同一份 immutable metrics snapshot，不允許不同時間點的 metrics 混入同一輪決策。

## 實作

- `runtime/resource_decision.py`
  - `MetricsSnapshot`：單調 sequence/timestamp、aggregate pressure、contention-domain metrics、capacity/demand tuples。
  - `SyntheticMetricsProvider`：只接受有界 tuple，不讀取主機資料。
  - `ResourceDecisionPipeline`：Priority → Resource Budget → Presentation → Frame Scheduler。
  - `DecisionTrace` / `DecisionEvent`：schema version 1、單調 event sequence、snapshot sequence、原因與結構化欄位。
  - `ReplayReport` / `replay_report()`：提供 decisions、trace events、dropped event count。
- Domain metrics 以各 domain 最大壓力聚合；單一 disk/controller 的壓力不會被其他健康 domain 平均掩蓋。Storage tail latency、queue pressure 使用獨立欄位。
- CPU_TIME allocations 映射為 OS-critical、Presentation-control、interactive app、background app class budgets。Frame scheduler 同時套用總預算與每類 ceiling。
- Resource allocation infeasible 時 fail closed：記錄 failure、保留現有 Presentation state、抑制該輪 scheduler dispatch。
- Trace ring bounded；超限丟棄最舊事件並增加 dropped_events。Snapshot、domain metrics、capacities、demands、frame inputs 都設數量上限。

## 驗證

命令：

`python3 -m pytest -q tests/test_resource_decision.py tests/test_resource_budget.py tests/test_frame_scheduler.py tests/test_resource_priority.py tests/test_presentation_supervisor.py`

結果：**71 passed in 0.11s**。

另通過：
- `python3 -m py_compile runtime/resource_decision.py runtime/frame_scheduler.py`
- `git diff --check`

## 安全與限制

- 僅使用 caller-supplied synthetic metrics/capacities/demands 與記憶體內物件。
- 未讀取 `/proc`、`/sys`、psutil、diskstats、cgroups、NIC、block device 或 memory controller。
- 未操作 OS scheduler、cgroups、I/O shaping、真實 compositor、GPU、display/audio device。
- CPU/storage/network 數值仍是 synthetic units，不是實際配額或吞吐保證。
- 這些測試只驗證 Python policy pipeline 與 deterministic replay，不代表 kernel、硬體或真實顯示鏈路安全。
- 沒有執行 `tests/l5/`，沒有執行 VM/Guest/hardware integration，沒有 commit/push。

## 下一步

P5 Asset schema / CAS asset loader / license provenance。仍須維持 OS critical > Presentation continuity > ordinary apps 的優先序，並讓資產解碼/載入受資源預算約束；不要把資產 pipeline 放進 compositor critical path。
