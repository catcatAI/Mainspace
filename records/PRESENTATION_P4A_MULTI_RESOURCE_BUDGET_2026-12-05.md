# P4a Multi-Resource Budget & Bandwidth Arbitration

日期：2026-12-05

## 動機

CPU shares / priority 無法保證 OS 在共享 I/O 裝置上仍有服務能力。應用程序即使沒有占滿 CPU，也可能占滿同一磁碟的吞吐量、IOPS 或裝置佇列，讓 OS journal、必要 metadata、swap/reclaim 相關 I/O 或服務啟動讀取延遲。故資源管理必須從單一 CPU priority 擴展為 per-contention-domain multi-resource budget。

## 新增實作

- `runtime/resource_budget.py`
- `tests/test_resource_budget.py`
- 擴展 `runtime/resource_priority.py` 的合成壓力欄位。

### ResourceDimension

- CPU_TIME
- MEMORY_CAPACITY
- MEMORY_BANDWIDTH
- STORAGE_BANDWIDTH
- STORAGE_IOPS
- STORAGE_QUEUE_SLOTS
- NETWORK_BANDWIDTH

每個 ResourceCapacity 都屬於明確 domain_id，例如 disk0、memory-controller0、nic0。不同磁碟不能錯誤地共用同一容量池；同一磁碟的所有競爭者必須映射到相同 domain。

### Allocation policy

- 每個 consumer 對每個 resource domain 提供 minimum 與 desired。
- 先保留所有 minimum；最低保留量總和超過容量時，拒絕產生計畫（fail closed），不偽稱能保證物理上不存在的頻寬。
- 剩餘容量依 OS_CRITICAL → PRESENTATION_CONTROL → APP_INTERACTIVE → APP_BACKGROUND 順序分配。
- 同一優先級內以 deterministic water-filling 分配，避免 consumer ID 排序造成固定偏袒。
- 明確輸出 allocation、throttled、capacity 與使用總量。

### Pressure metrics

ResourcePriorityArbiter 新增合成 normalized pressure：
- storage_bandwidth
- storage_iops
- storage_queue
- storage_latency (pressure/SLO signal, not a directly allocatable capacity)
- memory_bandwidth
- network_bandwidth

儲存吞吐、IOPS、queue 壓力會與原有 I/O pressure 一起觸發 OS_CRITICAL；記憶體頻寬與網路頻寬壓力至少觸發 CONSTRAINED。退出也納入相應壓力欄位及 hysteresis。

## 驗證

命令：

`python3 -m py_compile runtime/resource_priority.py runtime/resource_budget.py`

`python3 -m pytest -q tests/test_resource_budget.py tests/test_frame_scheduler.py tests/test_resource_priority.py tests/test_presentation_supervisor.py`

結果：**57 passed in 0.07s**。

`git diff --check` 通過。

涵蓋共享磁碟 OS/PRESENTATION 最低保留、storage bandwidth/IOPS/queue/tail-latency 分離、memory/network bandwidth 分離、應用限額、不可行最低保留 fail-closed、未知/重複 domain、同級公平分配及 pressure transition。

## 明確限制

- 所有 capacity / demand 均為呼叫者提供的合成整數單位/視窗；不是實測 MB/s、IOPS、GB/s 或網路速率。
- 這是 allocation policy model，尚未對接 Linux cgroup v2 io.max/io.weight、blkcg、memory controller、resctrl/MPAM、tc/qdisc 或任何裝置。
- 實體磁碟可能因內部 GC、快取耗盡、錯誤重試、韌體/控制器停頓而無法提供宣告容量；OS 保留量不能保證硬體故障時仍有進度。
- 不同工作負載對 sequential throughput、random IOPS、tail latency 的影響不同，未來必須同時量測 latency/queue depth，而不是只看 bandwidth utilization。
- 多層裝置（partition、device mapper、RAID、NVMe namespaces）必須映射到正確共享 contention domain，避免重複計算或漏算。
- 下一步應將 ResourceBudgetPlan 與 P1/P2/P3 decision stream 串接，再建立 replayable synthetic metrics provider；host observation 仍須獨立批准。

追加驗證：壓力輸入補入 storage tail-latency，並納入 OS_CRITICAL 升級及恢復遲滯；更新後聚焦回歸 **57 passed in 0.07s**。
