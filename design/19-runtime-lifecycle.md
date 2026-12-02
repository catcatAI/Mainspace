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
| mainspace 最小核心 | ✅ 已實作 | 物件表、per-job HandleTable、gate dispatch、服務註冊、PolicyModule 已接線（explainable 決策 + 決策記錄） |
| object service (GATE_OBJECT) | ✅ 已實作 | open/close/lookup |
| fs service (GATE_FS) | ✅ 已實作（軟體層） | open/read/write/stat/close，sandbox root，路徑越界拒絕，rights 檢查 |
| mem service (GATE_MEM) | ✅ 已實作（軟體層） | alloc/map/write/read/free，配額檢查，slot 代理 |
| sticky binding | ✅ 已實作（v1 最小） | 路由決策快取；`Mainspace.gate` lookup/bind；`close_handle` 依 handle generation 失效；hit/miss/evict 統計；`tests/mainspace/test_sticky_integration.py` |
| demo | ✅ 可跑 | `ms-runtime demo` 透過 gate 做 fs round-trip |
| contract wire | ✅ 已實作（軟體層） | Unix socket 幀格式，host/guest，端到端驗證 |
| guest demo | ✅ 可跑 | `examples/guest_hello.py` 透過 wire 呼叫主空間 |
| daemon / IPC | ✅ 已實作（軟體層） | `ms-runtime serve` 啟動 Supervisor + WireHost（Unix socket），外部 guest 可連線呼叫 gate；SIGINT/SIGTERM 優雅停止；`WireHost.stop()` 一併關閉活動連線（stop 後不再讕默回應）；`WireGuest.reconnect()` 支援 host 重啟；`tests/wire/test_reconnect.py` |
| CLI L5 run | ✅ 已實作 | `ms-runtime run --sandbox <dir> -- <cmd...>` 以 seccomp+ADDFD 監督真實 Linux 程式 |
| L5 監督進程 | ✅ 已實作（fd 注入） | seccomp user-notif 攔截 open/openat/newfstatat/execve/execveat；SECCOMP_IOCTL_NOTIF_ADDFD 把 sandbox fd 注入 tracee，fstat/mmap/dup/fcntl 等由核心直接處理真實 fd |
| exec 路徑控制 + fd 注入轉譯 | ✅ 已實作（第二階段） | execve/execveat：系統前綴/相對/已在 sandbox 內 → CONTINUE；DENY → EACCES；REMAP 需改寫 → 監督者 os.open(resolved) + ADDFD（不 SEND）注入 tracee fd，把 tracee 路徑字串改寫為 /proc/self/fd/<n>，最後 CONTINUE，消除 open→exec TOCTOU 視窗；注入失敗 fail-closed；`runtime/l5/translator.py` `_exec_rewrite_path`、`_inject_fd(send=...)`；tests/l5/test_exec_policy.py |
| dirfd 路徑控制 | ✅ 已實作（第一階段） | `openat`/`newfstatat` 帶 dirfd：以 `/proc/<pid>/fd` 解析基準目錄，允許區域（sandbox 內/系統前綴）交回核心，其餘 EACCES，無法解析則交回核心；真實驗證：Python `os.open(dir_fd=...)`/`os.stat(dir_fd=...)` 在 sandbox 內讀回 `dirfd-ok` |
| 真實 C 客體 | ✅ 已驗證 | C 程式 open/write/read/close/fstat/lseek 經過 seccomp→fd 注入→sandbox 真實 fd |
| 真實 Linux CLI（部分） | ⚠️ 部分通過 | `/bin/cat`、`/bin/ls`、`/bin/cp`、`/usr/bin/git init/add/commit`、網路 `git clone` 在 sandbox 內跑通；L3 完整轉譯（execve/更廣 syscall 面）未完成 |
| L3 完整轉譯 / git | ⚠️ 部分通過 | git init/add/commit/clone 已跑通；**網路 git clone 已驗證**（`git clone --depth 1 https://github.com/psf/requests`，exit 0，7.9M）；syscall 面已擴充相對路徑 passthrough；完整 exec 轉譯（注入可執行 fd + 重寫 argv）仍為後續 |
| exec 實跑驗證 | ✅ 已驗證 | `/bin/sh -c 'exec /data/evil_binary'` → `Permission denied`（EACCES）；`/bin/sh -c '/bin/true'` → exit 0；C 客體經 L5 寫 `/tmp/l5test.txt` 正確 |
| 長跑 soak（1 小時） | ✅ 已完成 | `ms-runtime soak --duration 3600`（wall clock，JSON lines 進度）；短跑驗證 3s：21000 open/close、21000 sticky 失效、live handle 0、objects 0；長跑（PID 119954，日誌 `/tmp/rtsoak2.log`，`--duration 3600 --report-interval 60`）完成：3600.2s、10723 chunks、21,446,000 open/close 平衡、live_handles 0、sticky_size 0、objects 0、leaked false；**需用 nohup/BKG 啟動，SYNC 背景下會被工具清理**；無洩漏 |
| gate 量測 / 壓測工具 | ✅ 已實作 | `ms-runtime bench`（`runtime/bench.py`）：STAT p50≈62.8µs、READ p50≈9.1µs（2000 samples，Python 軟體層）；5 萬次 open/close：handle live=0、objects_delta=0；sticky 5000 輪每輪依 generation 失效；`cycles_available: false`（誠實回報，不以 µs 反推） |
| L5 路徑邊界策略 | ✅ 已整理（第一階段） | `runtime/l5/policy.py` 可測策略表；passthrough/deny/remap；`tests/l5/test_boundary_policy.py`（18 tests）；決策記錄 §13；L5 translator 相對路徑 passthrough（kernel cwd 解析） |
| 機制自檢 seccomp | ✅ 已改善 | kernel config 檢查（CONFIG_SECCOMP + CONFIG_SECCOMP_FILTER）；本機 seccomp self=0 仍 DEGRADED（正確：runtime 自身未啟用 filter，但 kernel 支援） |
| 容量/健康會計 + 放置規則 + 遷移排程 + 隔離區 + 原子更新 + 快照引用 + 背景 scrub + GC mark-sweep + 金鑰輪替 + 事件面 | ✅ 已實作（軟體層，Phase 2/3/5 骨架） | `runtime/resmgr.py` + `runtime/placement.py` + `runtime/migration.py` + `runtime/quarantine.py` + `runtime/update.py` + `runtime/snapshot.py` + `runtime/scrub.py` + `runtime/gc.py` + `runtime/keyrotation.py` + `runtime/events.py`：容量面會計恆等式、R 策略、place/migrate/reclaim/reserve/freeze/override、放置規則 R1–R7、遷移排程、隔離區、原子更新三段式、快照引用、背景 scrub、GC mark-sweep、金鑰輪替、事件面（needs_decision/auto_handled/needs_action/system_limited、穩定 ID、24h dedup、acknowledge、list 過濾、events.jsonl 持久化、決策記錄）；tests: resmgr 16、placement 14、migration 23、quarantine 24、update 26、snapshot 21、scrub 19、gc 26、keyrotation 21、events 20 |

---

## 13. L5 路徑邊界策略（第一階段，決策記錄 I12）

策略表（完整可測，見 `runtime/l5/policy.py` 與 `tests/l5/test_boundary_policy.py`）：

| 類別 | 決策 | 說明 |
| --- | --- | --- |
| 系統前綴（`/lib`、`/usr/bin`、`/etc`、`/tmp`、`/home`、`/proc`、`/dev` 等） | PASSTHROUGH | 直接放行，核心處理真實 fd；含 dot 後綴（`/etc/ld.so.cache`） |
| 相對路徑 + 有 sandbox | REMAP（在 sandbox 內）/ DENY（逃逸） | confinement 檢查，`os.path.normpath` 後必須在 sandbox_root 內 |
| 相對路徑 + 無 sandbox | PASSTHROUGH | 交由核心 |
| 非系統絕對路徑 + 有 sandbox | REMAP 進 sandbox | `path.lstrip("/")` 接到 sandbox_root |
| 非系統絕對路徑 + 無 sandbox | REMAP 到原路徑 | 保持既有寬鬆行為 |
| 路徑穿越導致逃逸 sandbox | DENY（EACCES） | 不得靜默放行 |

已知寬鬆點（第一階段接受，Phase 4 Landlock 強化）：
- 系統前綴為粗粒度，前綴內的 `..` 由核心處理；完整穿越防護留給 Landlock/namespace。
- `/tmp`、`/home`、`/etc` 全 passthrough，sandbox 隔離語意相對寬鬆，以利真實程式。
- dirfd（`openat`/`newfstatat`/`execveat`）只能以 `/proc/<pid>/fd` 事後解析；非路徑 fd、權限不足或 race 時交回核心（已知寬鬆點）。
- `execve` 允許時以 `CONTINUE` 交回核心（核心文件載明 TOCTOU 視窗）；完整 exec 轉譯（注入可執行 fd + 重寫 argv）為後續。

## 14. 第一階段封版檢查清單

對照路線圖 Phase 0 / Phase 1 驗收項（`design/13-roadmap.md` §1–§2）：

### Phase 0：打樁

| 驗收項 | 狀態 | 證據 |
| --- | --- | --- |
| 開機到桌面 < 15s | N/A（軟體層，無桌面） | — |
| 機制自檢全綠 | ⚠️ 部分 | `ms-runtime doctor`（唯讀）；seccomp 在本機為 0 → DEGRADED；見 `tests/test_state.py` |
| 契約一致性測試第 1、2、7 組 | ✅ | `tests/contract/*`（34→56 tests 全綠） |
| 主空間骨架（物件表、handle、journal、PO_OPEN/PO_EXEC） | ✅ | `runtime/mainspace/manager.py`、`tests/mainspace/*` |

### Phase 1：契約 + 兩個服務

| 驗收項 | 狀態 | 證據 |
| --- | --- | --- |
| `fs` 服務 open/read/write/stat/close 走 gate + 描述子 | ✅ | `tests/mainspace/test_fs.py` |
| `mem` 服務 配置/映射/共享記憶體 | ✅ | `tests/mainspace/test_mem.py` |
| sticky v1（BOUND_FAST/BOUND_GUARDED/失效事件） | ✅ 最小 | `runtime/contract/sticky.py`；整合 `Mainspace.gate` + close 失效；`tests/mainspace/test_sticky_integration.py`；hit/miss/evict 統計；壓測發現並修掉「CLOSE 後仍綁定已死 generation」的每輪洩漏 |
| L3 最小路徑：syscall 轉譯表 + shim，跑真實 Linux CLI | ⚠️ 部分 | `ms-runtime run --sandbox <dir> -- /bin/cat|ls|cp|git` 跑通；`tests/l5/test_l5.py`、`tests/l5/test_translator.py` |
| `git clone` 中型 repo 成功 | ✅ 已驗 | 本地 repo clone exit 0；**網路 clone 已驗**：`psf/requests` depth 1 exit 0、7.9M；`/tmp/l5sb/cloned/a.txt` 內容正確 |
| 一般 gate < 5µs、快路徑 10–30 cycles | ⚠️ 部分 | `ms-runtime bench --iterations 2000`：STAT p50=62.8µs/p99=88.8µs、READ p50=9.1µs/p99=13.9µs（Python 解釋器開銷，非 C/Rust 目標）；`cycles` 無法量測（需硬體 counter），工具明確回報 `cycles_available: false` |
| sticky 失效測試第 2 組通過 | ✅ 已壓測 | `tests/contract/test_sticky.py` + integration；bench sticky 5000 輪：每輪 close 依 generation 失效、`sticky_size=0`、`bounded=true` |
| 無 handle 洩漏（壓測） | ⚠️ 部分（5 萬次已過） | `ms-runtime bench --stress-rounds 50000`：open=close=50000、live handle=0、`objects_delta=0`；1 小時長跑未做 |

### 共同門檻

| 門檻 | 狀態 |
| --- | --- |
| 契約不變（只加欄位） | ✅ 既有欄位未改語意 |
| 可回退（功能可關） | ✅ `PERSONA_DECOMPOSE` 等旗標；L5 run 可不使用 |
| 可解釋（決策記錄） | ✅ I12 decision records；L5 policy 決策可測 |
| 不碰硬體 | ✅ 無新暫存器寫入 |

### 缺口（第一階段未封版原因）

1. ~~`git clone` 未驗證~~ → 已驗證；~~execve 完全未攔截~~ → execve/execveat 路徑控制已接上；**exec 完整轉譯已實作**：REMAP 路徑以 fd 注入 + 路徑改寫消除 open→exec TOCTOU 視窗（`_exec_rewrite_path`）；argv 重寫為 /proc/self/fd/<n>；execveat 帶 dirfd 或 AT_EMPTY_PATH 已解析。
2. ~~gate µs/cycles 實測未做~~ → `ms-runtime bench` 完成軟體層 µs 實測（Python 開銷，非 C/Rust 目標）；cycles 需硬體 counter，工具明確回報不可用（不以 µs 反推）。
3. ~~handle 洩漏 / sticky 失效壓測~~ → 已做 5 萬次 open/close（無洩漏）與 5000 輪 sticky 失效（bounded）；**1 小時長跑仍未做**。
4. ~~seccomp 探測語意與容量會計為 stub~~ → 已接線。
5. ~~daemon/IPC 跨程序重連壓測未做~~ → 已驗證：in-process 20 次重連迴圈、host 重啟後 `reconnect()`；**真實背景下** 10 次同連線重連、kill host 後呼叫得 `BrokenPipeError`（不讕默）、重啟後 `reconnect()` 再呼叫 status=0。發現並修掉 `WireHost.stop()` 後殘留連線仍可回應一次的 race。
6. ~~execveat 帶 dirfd 或 AT_EMPTY_PATH 不解析~~ → 已解析（真實 C 客體以 `execveat(AT_EMPTY_PATH)` 執行 `/proc/self/exe` 並寫檔成功）；~~exec 完整轉譯~~ → 已實作（fd 注入 + 路徑改寫）。仍餘：Landlock/namespace 完整收斂為 Phase 4（Landlock 已接線，namespace 已實作 `runtime/l5/namespace.py`，opt-in `--namespace`；maps/proc mount 在受限容器環境 graceful degradation）。

### 證據命令

```bash
PYTHONPATH=. python3 -m pytest -q
PYTHONPATH=. python3 -m runtime.cli --root /tmp/rttest doctor --json
PYTHONPATH=. python3 -m runtime.cli --root /tmp/rttest start
PYTHONPATH=. python3 -m runtime.cli --root /tmp/rttest status --json
PYTHONPATH=. python3 -m runtime.cli --root /tmp/rttest demo
PYTHONPATH=. python3 -m runtime.cli --root /tmp/rttest run --sandbox /tmp/l5sb -- /usr/bin/git --version
PYTHONPATH=. python3 -m runtime.cli --root /tmp/rttest run --sandbox /tmp/l5net -- /usr/bin/git clone --depth 1 https://github.com/psf/requests /tmp/l5net/requests
PYTHONPATH=. python3 -m runtime.cli --root /tmp/rttest run --sandbox /tmp/l5sb2 -- /bin/sh -c 'exec /data/evil_binary'  # 預期 EACCES
PYTHONPATH=. python3 -m runtime.cli --root /tmp/rtbench bench --iterations 2000 --stress-rounds 50000 --sticky-rounds 5000
# 長跑需用 BACKGROUND（SYNC 內背景下會被工具清理）
PYTHONPATH=. python3 -m runtime.cli --root /tmp/rtsoak soak --duration 3600 --report-interval 60
```
