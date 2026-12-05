# P3 Frame Deadline 與 Priority Inversion 模型

日期：2026-12-05

## 範圍

- 新增 `runtime/frame_scheduler.py`。
- 新增 `tests/test_frame_scheduler.py`。
- 只處理合成工作項目與合成時間，不讀取 host metrics、不呼叫 OS scheduler、不建立真實鎖、不操作 compositor/GPU/display/audio。
- 此工作包是 deterministic policy simulation，不是即時系統或硬即時保證。

## 實作

### FrameDeadlineScheduler

- WorkClass 明確排序：OS_CRITICAL、PRESENTATION_CONTROL、APP_INTERACTIVE、APP_BACKGROUND。
- 有界 queue，預設最多 256 個工作項目。
- 先按服務級優先權，再按 deadline、submission time、work ID 穩定排序。
- 已過 deadline 的工作丟棄並分類為 expired。
- 即使目前 budget 足夠，若估計 cost 已無法在 deadline 前完成，仍標記 deadline_missed 並丟棄。
- budget 不足但仍有機會趕上 deadline 的工作保留並 defer。
- 同一 App 僅保留最新 pending frame；新 generation 取代舊 pending frame。
- stale generation、重複 work ID、queue overflow、非有限時間與非單調 dispatch time fail closed。

### Priority inversion model

- LockContention 只描述合成鎖持有者/等待者類別與臨界區成本。
- analyze_lock_contention 模擬 priority inheritance 開啟/關閉時的 effective owner class。
- 臨界區成本必須不超過呼叫者提供的上限。
- 不建立真實 lock，也不聲稱 Python 模型能驗證核心 mutex/futex 或 scheduler 行為。

## 驗證

命令：

`python3 -m py_compile runtime/frame_scheduler.py`

`python3 -m pytest -q tests/test_frame_scheduler.py tests/test_resource_priority.py tests/test_presentation_supervisor.py`

結果：**42 passed in 0.07s**。

`git diff --check` 通過。

本輪有一次測試資料錯誤：兩個不同測試工作的 application_id 共用同一預設 generation，觸發 stale-generation 防護。修正測試 fixture 後，42 項全部通過；未放寬 runtime 驗證。

## 限制與下一步

- cost 是抽象時間單位，不代表 CPU cycles 或真實 WCET。
- dispatch 是單次離散模擬，不會執行工作本身。
- priority inheritance 僅模擬政策結果，沒有真實鎖競爭或多執行緒排程。
- 下一步 P4 應先定義 injected metrics/provider 與 dry-run decision stream；初期只接合成 provider，避免讀取主機負載或呼叫 scheduler。
