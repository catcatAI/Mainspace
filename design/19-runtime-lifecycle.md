# 卷二十：執行時生命週期（軟體層實作）

| 項目 | 內容 |
| --- | --- |
| 本卷職責 | 把「啟動／關閉」收斂為軟體層 runtime 生命週期：狀態機、journal/checkpoint、機制自檢、策略／資源 stub、session、PowerAdapter 邊界 |
| 上游 | `03`（可靠性/Journal）、`08`（機制自檢）、`11`（session/電源）、`18`（能力/防繞行） |
| 下游 | 實作（`runtime/` Python 骨架） |
| 範圍 | **僅軟體層**：不碰機器電源、不裝系統服務、不做開關機 |

---

## 0. 為什麼這卷獨立

卷十二談「跑得起來」的體驗（幀、排程、電源模式），卷九談內核機制。但「runtime 本身怎麼起來、怎麼乾淨地停、崩潰後怎麼恢復」在既有卷冊裡散在卷四 6、卷九 6、卷十二 5。實作第一步需要一份**可執行的、可驗證的**生命週期契約，否則每個開發者會各自發明啟停順序。

本卷把該契約凍結為軟體層，並明確把「機器電源」切出去。

---

## 1. 範圍與「不做，但能做」

| 類別 | 本輪做 | 本輪不做（但介面預留） |
| --- | --- | --- |
| 狀態機 | `OFFLINE→BOOTING→READY/DEGRADED/FAILED→DRAINING→STOPPED/STOPPED_UNCLEAN` | — |
| Journal/Checkpoint | append-only + replay + checkpoint | 分散式/跨機 |
| 機制自檢 | 唯讀探測（cgroup v2、PSI cpu/mem、seccomp、DRI、zram） | 寫入/啟用機制 |
| 策略/資源 | stub 介面（ALLOW/DEFER、容量/健康 unknown） | 真實策略引擎、真實會計 |
| Session | boot/user 最小管理 | 完整 job 樹/cgroup 掛載 |
| 電源 | `PowerAdapter`：軟體關閉允許；機器關機/重啟永遠拒絕 | 真實 ACPI/systemd power |
| 系統整合 | 無（使用者級、本地目錄） | systemd unit、開機自啟、sudo |

**介面先行**：`PowerAdapter.request_machine_shutdown/reboot` 永遠回 `MS_E_UNAVAILABLE` + `available` + `suggestion`。未來要做，只替換 adapter 與策略，不動上層啟停語意。這與卷十九 §11.6 的防呆精神一致：不可用時回饋可用替代，不讓呼叫端瞎猜或繞行。

---

## 2. 狀態機與轉移

```
OFFLINE → BOOTING → {READY, DEGRADED, FAILED}
READY/DEGRADED → {DRAINING, DEGRADED, FAILED}
DRAINING → {STOPPED, STOPPED_UNCLEAN}
FAILED/STOPPED/STOPPED_UNCLEAN → {BOOTING, OFFLINE}
```

- 每次轉移必須合法（`can_transition`）；非法轉移回傳 False，不改狀態。
- 每次轉移產生一條 decision record（I12）：`from, to, trigger, actor, policy_id, inputs, result, reversible`。
- `DEGRADED` 是「關鍵非致命機制缺失但可服務」；`FAILED` 是「致命失敗，已嘗試回滾」。

---

## 3. 啟動序列（軟體層）

| 階段 | 動作 | 失敗語意 |
| --- | --- | --- |
| S0 Preflight | 鎖定 runtime 目錄（單實例 lock）；檢查已有活實例 | 已有實例 → 拒絕或回報狀態，不盲啟第二個 |
| S1 Journal open | 讀 checkpoint + 重放 journal → 一致狀態 | 損壞 → `DEGRADED_RECOVERY` 或拒絕啟動；不得靜默丟權威狀態 |
| S2 Mechanism self-check | 唯讀探測（cgroup v2、PSI cpu/mem、seccomp、DRI、zram） | 關鍵缺失 → `DEGRADED`；致命缺失 → 不進 READY |
| S3 Core services up | diag → policy stub → resmgr stub → session manager | 任一失敗 → 停已啟動服務、記 decision record、回 `FAILED` |
| S4 Session boot | 開 `boot` session | 失敗不破壞 journal 一致性 |
| S5 Ready | 發 `runtime.boot` 事件；接受命令 | — |

啟動輸出包含：狀態、降級原因、缺失機制清單、下一步建議（防呆）。

---

## 4. 關閉序列（軟體層）

| 階段 | 動作 | 失敗語意 |
| --- | --- | --- |
| D0 Request | 接收 `shutdown(mode, timeout, reason)`；記 decision record | 未知 mode → 拒絕並回可用 mode |
| D1 Stop admitting | 停止新 session/job/請求；標 `DRAINING` | — |
| D2 Drain | 有界等待進行中工作；逾時依策略轉 revoke | 逾時記錄被中止項目，不靜默 |
| D3 Revoke & flush | 撤銷 handle、結束 session、寫 checkpoint、append journal | 落盤失敗升級為明確錯誤 |
| D4 Stop services | 反向順序停止 | 單一服務停不掉 → 記錄、有界重試、最後 `STOPPED_UNCLEAN` |
| D5 Exit | 釋放 lock；回報最終狀態與未完成項 | — |

**不做**：D5 後不呼叫 OS 關機、不送 reboot、不碰 systemd power target。

Mode：`soft` / `drain` / `force`。`force` 跳過優雅 drain，結果標 `STOPPED_UNCLEAN`。

---

## 5. 機制自檢（唯讀）

探測項目與判定：

| 探測 | 關鍵? | 不可用時 |
| --- | --- | --- |
| cgroup v2 | 是 | DEGRADED/FAILED |
| PSI memory | 是 | DEGRADED/FAILED |
| seccomp | 是 | DEGRADED/FAILED |
| PSI cpu | 否 | 記錄缺失 |
| DRI | 否 | 記錄缺失（GPU 路徑不可用） |
| zram | 否 | 記錄缺失 |

探測**只讀**，絕不寫入或啟用。缺失回報必須含 `available_list`、`missing_list`、`suggestion`。

---

## 6. CLI 契約（軟體層）

```
ms-runtime start   [--mode=software] [--root=DIR]
ms-runtime stop    [--mode=soft|drain|force] [--timeout-ms=N] [--reason=...]
ms-runtime status  [--json]
ms-runtime doctor  [--json]
ms-runtime restart [--mode=soft|drain|force]
```

- `--root` 指定 runtime 狀態目錄（預設 `.runtime-state`），一律在使用者目錄內，不碰系統路徑。
- 所有輸出為 JSON，便於機器驗證（I21）。
- `doctor` 為唯讀，不改狀態。

---

## 7. 磁碟佈局

```
.runtime-state/
  journal.jsonl      # append-only 權威狀態記錄
  checkpoint.json    # 最近一致快照
  decisions.jsonl    # decision records (I12)
  events.jsonl       # 事件面
  status.json        # 目前狀態（可重建）
  runtime.lock       # 單實例鎖
```

全部在使用者目錄內；不寫 `/etc`、不寫系統服務。

---

## 8. PowerAdapter 邊界（能做但不做）

```python
PowerAdapter.capability() -> {software_shutdown: True, machine_shutdown: False, machine_reboot: False}
request_machine_shutdown(ctx) -> {accepted: False, error: "MS_E_UNAVAILABLE",
                                 available: [...], suggestion: ...}
request_machine_reboot(ctx)   -> 同上
```

未來接機器電源時：替換 adapter + 策略，上層不變。未授權環境永遠拒絕。

---

## 9. 驗收（軟體層）

1. 兩次 `start` 不產生第二個實例（lock 生效）。
2. `stop` 後有 checkpoint；`status` 顯示 `STOPPED/STOPPED_UNCLEAN`。
3. 模擬崩潰後 `restart` 能重放 journal 並回到可服務狀態。
4. `doctor` 列出機制可用/缺失與建議，且不改狀態。
5. 任一拒絕（含 machine power）回傳 `error` + `available` + `suggestion`。
6. 所有轉移都有 decision record（I12）。

---

## 10. 明確不做

| 不做 | 理由 |
| --- | --- |
| 實際開關機 | 本輪優先級低；需授權、需機器層 adapter |
| systemd unit / 開機自啟 | 系統整合，需授權 |
| sudo / 安裝套件 | 未授權 |
| 真實 cgroup 掛載改動 | 機制層，非軟體骨架 |
| 顯示經紀 / GPU | 卷十二範疇，後續階段 |
| 真實容量會計 | Phase 2 範疇 |
| 真實 syscall 邊界 / L3-L5 客體 | 需 seccomp/翻譯/監督進程，後續階段 |

---

## 11. 與既有卷冊的關係

- 卷四 6（可靠性/Journal）：本卷實作其軟體側。
- 卷九 6（機制自檢）：本卷實作唯讀探測。
- 卷十二 5（暫停與恢復）：本卷只做 runtime 層，不做 s2idle/S3。
- 卷十九 §11.6（不可用回饋）：本卷 PowerAdapter 與 doctor 遵循五欄拒絕回應精神。
- 不變式：I6（可歸因）、I12（決策記錄）、I20（AI 不在確定性路徑）。

---

## 12. 實作狀態（隨程式碼更新）

| 元件 | 狀態 | 備註 |
| --- | --- | --- |
| runtime 生命週期 | ✅ 已實作 | start/stop/status/doctor/restart，27 tests |
| contract primitives | ✅ 已實作 | GateCall/GateResult、MsError 穩定碼、Trap/Flags、HandleTable |
| mainspace 最小核心 | ✅ 已實作 | 物件表、per-job HandleTable、gate dispatch、服務註冊 |
| object service (GATE_OBJECT) | ✅ 已實作 | open/close/lookup |
| fs service (GATE_FS) | ✅ 已實作（軟體層） | open/read/write/stat/close，sandbox root，路徑越界拒絕，rights 檢查 |
| mem service (GATE_MEM) | ✅ 已實作（軟體層） | alloc/map/write/read/free，配額檢查，slot 代理 |
| sticky binding | ✅ 已實作（最小） | 路由決策快取，hit/miss/evict 統計 |
| demo | ✅ 可跑 | `ms-runtime demo` 透過 gate 做 fs round-trip |
| contract wire | ✅ 已實作（軟體層） | Unix socket 幀格式，host/guest，端到端驗證 |
| guest demo | ✅ 可跑 | `examples/guest_hello.py` 透過 wire 呼叫主空間 |
| L5 監督進程 | ✅ 最小實作 | seccomp user-notif 攔截 openat/read/write/close；syscall→GATE_FS 轉譯；synthetic fd 對映 |
| 真實 C 客體 | ✅ 已驗證 | C 程式 open/write/read/close/fstat/lseek 經過 seccomp→translator→mainspace→sandbox |
| 真實 Linux CLI（部分） | ⚠️ 部分通過 | `/bin/cat`、`/bin/ls` 在 sandbox 內跑通；`cp`/`git` 仍有路徑解析與非攔截 syscall 問題 |
| L3 完整轉譯 / git | ❌ 未完成 | 需處理 fstatat/newfstatat 路徑語意、dup/fcntl、mmap、相對路徑、更多 syscall |
