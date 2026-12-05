# 主空間作業系統 — 程式碼與安全邊界審查

**日期：** 2026-12-05  
**範圍：** `runtime/`、`tests/`、`design/10-security.md`、`design/08-kernel.md`、L5 Landlock／Supervisor 整合  
**方法：** Git 追蹤檔案掃描、逐段人工核對、針對性回歸測試、全套 pytest

## 結果摘要

- **確認缺陷：1 項，已修復並加入回歸測試。**
- **低風險死碼：1 項，已清除。**
- 字面 `pass` 命中多數為抽象方法、例外類別、資源清理容錯、測試替身或明確的 best-effort 路徑；逐類排除，不把掃描命中數當缺陷數。
- 全套測試：**579 passed，0 failed**。
- 編譯檢查：以 `python3 -m compileall -q runtime tests` 驗證。

## MS-SEC-001 — Landlock 規則安裝失敗仍回報成功，Supervisor 仍啟動客體

**嚴重度：** High（安全邊界狀態回報錯誤）  
**狀態：** Fixed

### 根因

1. `runtime/l5/landlock.py::apply_sandbox()` 對每一條 `add_path_rule()` 的 `OSError` 都直接忽略。
2. 即使部分允許路徑不存在、無法開啟或無法加入 ruleset，函式仍呼叫 `restrict_self()` 並回傳 `{"ok": true}`。
3. `runtime/l5/supervisor.py::L5Supervisor.run()` 原先完全忽略 `apply_sandbox()` 的回傳值，且吞掉初始化例外；只要 seccomp listener 能建立，客體就會繼續執行。

這使「已要求啟用 Landlock」與「所有指定規則確實安裝」失去一致性，呼叫端可能把部分隔離誤認為完整隔離。

### 修復

- `apply_sandbox()` 現在逐條記錄失敗規則，回傳 `ok: false`、失敗路徑、存取類型與錯誤原因；只要任一規則失敗，就不會套用不完整 ruleset。
- `L5Supervisor` 在 Landlock 被明確啟用時，必須收到 `ok: true` 才能建立 seccomp listener、exec 客體；初始化例外或失敗結果一律以 exit code **125** 終止子程序。
- 子程序若在傳遞 listener 前因安全初始化失敗退出，父程序會辨識 socket EOF、回收子程序並回傳其 wait status，不再卡在等待 listener。
- 新增兩項回歸測試：
  - `test_apply_sandbox_reports_missing_rule`
  - `test_l5_landlock_failure_stops_child`

### 驗收

- `python3 -m pytest -q`：**579 passed，0 failed**。
- Landlock 相關針對性測試：**10 passed**；L5 邊界／執行策略測試：**33 passed**。
- 全套測試有 11 個非失敗警告，主要是目前測試程序在多執行緒狀態呼叫 `fork()` 的 Python deprecation warning；不影響本次測試結果。

## MS-CLEAN-001 — Catalog gate-name helper 含永不執行的死分支

**嚴重度：** Low  
**狀態：** Fixed

`runtime/catalog.py::_gate_name()` 原有一段以 `if False` 固定禁用的迴圈，沒有任何執行效果。已移除死分支，保留原有 gate ID 對應結果。這不是功能性缺陷，也不計入安全缺陷。

## 誤報排除與分類

| 命中類型 | 判定 | 理由 |
|---|---|---|
| `@abstractmethod` 內的 `pass` | False positive | 抽象契約要求子類實作，不是具體功能空殼 |
| 自訂 Exception 類別內的 `pass` | False positive | 類別宣告本身即完整 |
| `finally`／close／cleanup 的容錯 `pass` | False positive（需逐處語意判斷） | 清理階段避免次級錯誤遮蔽原始錯誤 |
| namespace 的 best-effort 掛載／ID map | 已知限制，非本次缺陷 | API 會回報 `maps_ok`、`proc_mounted`；目前設計明示 best-effort，不能把它描述成完整 namespace 保證 |
| Landlock path-rule 失敗被忽略 | **True positive：MS-SEC-001** | 影響安全規則完整性及成功狀態的可信度，已修復 |
| Catalog 的 `if False` 分支 | 真實死碼，非功能 bug | 已清除 |

## 尚未宣稱完成的事項

- Namespace 仍採 best-effort；`apply_minimal_namespace()` 的 `maps_ok`、`proc_mounted` 必須在上層診斷中被視為獨立狀態，不能僅憑 `ok` 宣稱所有子機制均成功。
- 全套測試的 fork/deprecation warnings 尚未處理；它們不是本次 Landlock 修復的回歸。
- 本審查不代表完成整個作業系統的滲透測試、核心攻擊面審查或硬體驗收。

## 變更檔案

- `runtime/l5/landlock.py`
- `runtime/l5/supervisor.py`
- `runtime/catalog.py`
- `tests/l5/test_landlock.py`
- `tests/l5/test_landlock_integration.py`
- `research/IMPLEMENTATION_GAP_REPORT.md`
- `research/MAINSPACE_CODE_AUDIT_2026-12-05.md`
