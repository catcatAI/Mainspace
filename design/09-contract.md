# 卷十：回導契約（核心規格）

| 項目 | 內容 |
| --- | --- |
| 本卷職責 | 定義跨界呼叫的完整 ABI、trap 分類、sticky、pin、錯誤碼、版本規則 |
| 上游 | `03`（handle）、`02`（L0–L5） |
| 下游 | 所有實作；任何與本卷衝突的實作都是錯的 |

---

## 0. 為什麼這一卷最不能改

**拆解器可以換代，回導契約不行。**

理由很簡單：已拆解的代碼是**編譯產物**，裡面寫死了 gate 的形狀。改契約 = 所有已安裝的應用要重新拆解，而使用者的機器上可能有幾百 GB 的拆解結果，且部分原始映像已不可得（商店下架、伺服器關閉）。

所以本卷的規則：

1. **只加不改**（I16）。新需求用新欄位／新 gate，不改既有欄位語意。
2. **版本協商**在映像載入期完成，執行期不變。
3. 任何「為了方便」而想改契約的提案，先問：能不能用新 gate 解決？能 → 不要改。

---

## 1. 版本與協商

```c
#define MS_GATE_ABI_MAJOR 2
#define MS_GATE_ABI_MINOR 1
```

- `MAJOR` 變更 = 不相容（理論上永不發生；發生則整個映像需重拆）。
- `MINOR` 變更 = 新增欄位或新 gate，舊映像照常運作。
- 映像載入時，`PO_EXEC` 檢查 `manifest.abi_required ≤ 當前支援`，不滿足則拒絕並說明。
- **執行期不得降級**：一旦綁定版本，生命期內固定（與 I3 同理，避免行為不一致）。

---

## 2. Trap 分類（修正版）

命中不是一種事件。分類錯了，適配層會長成第二個 Wine。

| 類別 | 名稱 | 判定時機 | 典型例子 | 預設去向 | 進 sticky |
| --- | --- | --- | --- | --- | --- |
| **T0** | 不可翻譯 | 拆解期靜態 + 首次執行驗證 | 特權指令、未定義指令、CPUID 洩漏、自修改 | 該函式退回殘餘映像（L5） | 否 |
| **T1** | 未支援 syscall | 執行期 trap | 冷門 syscall、ioctl 變體 | 監督進程 → 主空間服務 | **是**（僅路由） |
| **T2** | 載入期解析失敗 | **載入期**（不是 trap） | 缺少匯出、版本不符、匯入表異常 | 模組級替換或拒絕載入 | **否**（不進熱路徑） |
| **T3** | 語意歧義 | 執行期 | 路徑大小寫、時間精度、地區格式 | 人格策略回導 | 是 |
| **T4** | 需要特權 | 執行期 | raw device、IO port、MSR、驅動載入 | 拒絕 → 建議 L4 | 否 |
| **T5** | 反竄改偵測 | 執行期 | 代碼段雜湊、除錯器偵測、時序檢查 | 整進程轉 L4，禁止拆解 | 否 |

### 2.1 三個容易搞錯的點

**T0 的判定時機。** 靜態分析只能推測；真正的 T0 常常在第一次執行時才發現（例如間接跳轉到一段混淆代碼）。規則：

- 靜態判定 T0 → 拆解期就退回，不產生 IR。
- 執行期發現「這段 IR 行為與原映像不符」（自修改、校驗失敗）→ **升級為 T5**，不是 T0。因為此時已無法信任拆解結果。

**T2 不是 trap。** 原設計把它列在 trap 表裡，暗示它會在執行期發生。實際上「缺少匯出」是載入期就該知道的事。把它當 trap 會導致「執行到一半才發現缺 API」，那是無法恢復的。因此 T2 只在載入期出現，且不參與 sticky。

**T1 可以 sticky，但只 sticky 路由。** 快取的是「這個 syscall 號對應到哪個 gate／method」，不是「上次回什麼」（I7）。而且 sticky 命中後仍要驗 handle 的 generation（見 5.2）。

---

## 3. Gate ABI

### 3.1 呼叫結構

```c
struct gate_call {
    uint32_t abi_minor;     /* 協商結果，guest 只讀 */
    uint32_t gate_id;       /* 服務 ID，主空間定義 */
    uint32_t method;        /* 服務內方法 */
    uint32_t flags;         /* 見 3.3 */

    uint64_t args[4];       /* 純量參數（整數、打包結構、枚舉） */
    uint64_t arg_block;     /* 描述子陣列的 handle，0 = 無（見 3.2） */

    uint64_t cookie;        /* 呼叫點識別；主空間發放，guest 只讀 */
    uint64_t persona_tag;   /* RESERVED：主空間依執行緒 TCB 覆寫 */
};

struct gate_result {
    int32_t  status;        /* 主空間狀態碼（非 errno） */
    uint32_t trap_class;    /* 失敗時回報 T0..T5，0 = 不適用 */
    uint64_t out_len;       /* 實際寫入長度 */
    uint64_t handle_out;    /* 新發 handle，0 = 無 */
    uint64_t policy_id;     /* 被策略拒絕時帶 policy 標識（I6） */
    uint64_t aux;           /* 服務自定義（例如 errno 投影提示） */
};
```

**設計取捨**：

- **參數上限四個純量。** 超過就用 `arg_block`。限制參數個數是刻意的——它逼服務設計者把介面做粗，而粗介面跨界成本低。
- **不傳指標。** `arg_block` 與 buffer 都是 handle（或客體位址 + 顯式 pin 請求）。主空間負責 pin／unpin。
- **`persona_tag` 標 RESERVED。** guest 填什麼都無效，主空間在入口處覆寫。這是不變式 I3 的執行點。
- **`cookie` 由主空間發放。** 見 3.4。

### 3.2 描述子陣列（解決 ABI 表達力）

原設計的 `in_handle / in_len / out_handle / out_len` 只能表達「單一 buffer」，無法表達 `iovec`、`sendmsg` 的 control message、`OVERLAPPED`、APC。本版改用描述子陣列。

`arg_block` 指向客體記憶體中的陣列，主空間 pin 後解析：

```c
struct ms_desc {
    uint32_t kind;      /* DATA | IOVEC | CONTROL | STRING | HANDLE_ARR */
    uint32_t rights;    /* 本次操作需要的 rights（READ/WRITE） */
    uint64_t len;       /* 長度（IOVEC 時為元素數） */
    uint64_t handle;    /* kind=DATA 時為 buffer handle */
    uint64_t uptr;      /* 客體位址；kind=IOVEC 時指向 ms_iovec[] */
};

struct ms_iovec { uint64_t base; uint64_t len; };
```

| 需求 | 表達方式 |
| --- | --- |
| 單一 buffer（read/write） | 一個 `DATA` 描述子 |
| 分散聚集（`readv`） | 一個 `IOVEC` 描述子，`uptr` → `ms_iovec[]` |
| 控制訊息（`sendmsg` 傳 fd） | `IOVEC` + `HANDLE_ARR`（fd 被轉成 handle） |
| 路徑字串 | `STRING` 描述子（含長度上限，防超長） |
| 大型結構 | `DATA` 描述子 + 版本欄位 |

**限制**：描述子陣列最多 16 個；`IOVEC` 最多 1024 個元素（超過回 `MS_E_TOO_MANY`）。上限存在的理由是可預測的成本與可稽核的資源使用。

### 3.3 flags

| flag | 語意 |
| --- | --- |
| `ASYNC` | 非同步完成；結果經 event handle 或 upcall 回報 |
| `MAY_BLOCK` | 允許阻塞（主空間可將其排入慢路徑） |
| `TIMED` | `args[3]` 是逾時（ns） |
| `NO_STICKY` | 此呼叫點不得進 sticky（用於一次性、敏感的呼叫） |
| `MAY_UPCALL` | 客體已註冊處理器，允許主空間反向呼叫（見第 6 節） |
| `PRIVILEGED` | 需要額外審核（診斷用；不代表繞過策略） |

### 3.4 cookie 的發放（修正權限提升）

原設計讓 guest 提供 cookie 當 sticky 索引。問題：guest 可以**偽造或重用別人的 cookie**，命中別人的 sticky entry，等於借用別人的路由（若該路由綁定了特權 handle，就是權限提升）。

修正：

1. 呼叫點由拆解器在編譯期標記（每個 gate site 一個 `site_id`）。
2. `PO_EXEC` 時，主空間為每個 `site_id` 發一個 **opaque cookie**，寫進映像的**唯讀 patch slot**（與 trap slot 同一頁，映射為 `PROT_READ`）。
3. `gate_call.cookie` 必須等於該 slot 的值；不符 → 不走 sticky，走慢路徑並記診斷（可能是映像被改）。
4. sticky 表以 `(cookie, generation_of_handle)` 為鍵，不以 guest 提供的值直接索引。

**guest 能做的只有「讀」**。改不了，也借不到。

---

## 4. 成本模型與 in-process 服務集合

原稿宣稱「BOUND_FAST ~10–30 cycles」，但沒說在什麼條件下成立。10–30 cycles 只有一種情況可能：**完全在同一個進程、無系統呼叫、無 pin、無鎖競爭**。

### 4.1 in-process 服務集合的判準

一個服務可以進「in-process 集合」（即 10–30 cycles 級）當且僅當：

1. 不 pin 任何客體記憶體（純量或 handle-only）；
2. 策略決策已快取，且 TTL 未過；
3. 服務實作在主空間進程內（不是 broker、不是獨立服務）；
4. 不會阻塞、不產生 upcall；
5. 只操作單一物件（不跨物件做原子性）；
6. 不產生新的 handle（除預先配置的 handle 池）。

六條全中 → 快路徑。任一不中 → 按 µs 級計。

### 4.2 誠實的成本表

| 情況 | 成本 | 說明 |
| --- | --- | --- |
| in-process 集合 + sticky 命中 | **10–30 cycles** | 一次函式呼叫 + 一次 generation 比對 |
| in-process 集合 + sticky 未命中 | +100–300 cycles | 需查策略快取 |
| 一般 gate（帶描述子） | 0.5–3 µs | 一次模式切換 + 驗證 |
| 帶 pin 的 gate | +1–5 µs | pin／unpin + 頁表操作 |
| upcall（主空間 → 客體） | +2–10 µs | 反向切換 |
| seccomp unotify（L5） | 3–10 µs | 每 syscall |

**對外承諾只有一個數字：一般路徑 < 5 µs，快路徑 10–30 cycles。** 其餘都是診斷數字。

---

## 5. Handle 生命週期（契約側）

完整狀態機見卷四 2.2。契約側只規定**客體看到的行為**：

| 情況 | 回傳 |
| --- | --- |
| handle 有效，rights 足夠 | 正常 |
| handle 有效，rights 不足 | `MS_E_RIGHTS`（不是 `EACCES`；投影層再轉） |
| handle 在 `CLOSING`，且這是進行中的呼叫 | 允許完成（grace） |
| handle 在 `CLOSING`，新呼叫 | `MS_E_STALE_HANDLE` |
| handle 在 `REVOKING` | `MS_E_REVOKING`（可重試） |
| handle 已 `FREED` | `MS_E_STALE_HANDLE`（不可重試） |
| index 越界／generation 從未存在 | `MS_E_BAD_HANDLE` |
| job 已終止 | `MS_E_JOB_GONE` |

---

## 6. Upcall（反向呼叫）

主空間有時需要主動通知客體：非同步 IO 完成、APC、訊號、視窗訊息。

### 6.1 三種完成回報

| 機制 | 客體行為 | 適用 |
| --- | --- | --- |
| **event handle** | 客體 `wait(event)` | 預設；最安全 |
| **upcall** | 主空間呼叫客體的註冊函式 | 需要低延遲、且客體已宣告 `MAY_UPCALL` |
| **ioport** | 客體輪詢一個共享佇列 | 高頻（網路、GPU fence） |

### 6.2 Upcall 的四條規則

1. 只有 `MAY_UPCALL` 的呼叫點能收到 upcall。
2. Upcall 只能在使用者態執行（不能在中斷上下文），且必須在客體宣告的「可中斷點」發生（`enter_alertable()`）。
3. Upcall 期間客體不得再發起同一 gate 的呼叫（避免重入死鎖）；違反回 `MS_E_REENTRANT`。
4. Upcall 必須有界：客體處理器超過 50 ms 未返回，主空間標記該客體為「不合作」，後續改用 event handle 回報。

**第 3 條是死鎖的主要來源**：客體在 upcall 裡呼叫主空間，主空間又在等客體，這是典型的循環等待。用「同一 gate 不可重入」把它變成明確的錯誤，而不是掛住。

---

## 7. Sticky Binding（修正版）

### 7.1 狀態機

```
                 ┌──────────────┐
   首次 miss ───▶│   UNBOUND    │◀──────────── 失效
                 └──────┬───────┘
                        │ 驗證 + 發 cookie
                        ▼
                 ┌──────────────┐   權限／租約將到期
                 │   PROBING    │──────────────┐
                 └──────┬───────┘              │
                        │ 驗證通過              ▼
                        ▼                ┌───────────────┐
                 ┌──────────────┐        │ BOUND_GUARDED │
                 │  BOUND_FAST  │◀───────│（每次複查）    │
                 └──────┬───────┘        └───────────────┘
                        │ 失效事件
                        ▼
                 ┌──────────────┐
                 │ INVALIDATED  │──▶ 回 UNBOUND
                 └──────────────┘

  拒絕路徑：PROBING ──▶ REJECTED（帶 policy_id，TTL 後重試）
```

### 7.2 失效事件（封閉清單）

| 事件 | 動作 |
| --- | --- |
| handle 被 `revoke`／`close` | 所有引用該 handle 的 entry → INVALIDATED |
| handle 的 rights 變更 | 同上（用 epoch 一次失效，見 7.3） |
| 策略模組重載 | 全部 `BOUND_FAST` → `BOUND_GUARDED`，並清策略快取 |
| 服務版本變更（主空間更新） | 全部 → INVALIDATED |
| job 終止 | 該 job 全部 → INVALIDATED |
| 客體映像被判定竄改（T5） | 該 job 全部 → INVALIDATED，且不得再 sticky |
| 主空間重啟 | 全部（記憶體中的表消失，重建後為空） |

### 7.3 為什麼 sticky 存 handle 不會造成權限提升

原設計的風險：sticky entry 存了「已驗證的特權 handle」，之後直接使用，若 handle 被收回或 rights 被縮減，快取仍然放行。

修正：entry 存的是 `(index, generation, rights_epoch)`，且每次快路徑命中都做**一次 generation 比對**（單次記憶體讀取，成本已含在 10–30 cycles 內）：

```c
if (entry.generation != table[entry.index].generation) → INVALIDATED
if (entry.rights_epoch != table[entry.index].rights_epoch) → INVALIDATED
```

`rights_epoch` 是每個 handle 表項的一個 32 位元計數器，任何 rights 變更遞增。這使「縮權」立即生效，不需要走訪整個 sticky 表。

### 7.4 BOUND_GUARDED 的用途

有些呼叫不能全速：租約即將到期、策略 TTL 短、跨 tenant 邊界。這些進 `BOUND_GUARDED`：每次呼叫都複查一次（+100–300 cycles），但仍是 in-process，不切換模式。

---

## 8. Pin 的契約

```c
ms_status ms_pin(ms_handle buf, uint32_t flags,
                 uint64_t *addr, uint64_t *len);
ms_status ms_unpin(ms_handle buf);
```

| 規則 | 說明 |
| --- | --- |
| 租約 | 預設只在本次 gate 內有效；`PIN_LONG_LIVED` 需 `RIGHT_PIN` 且經 `PO_PIN` |
| 上限 | per-job 位元組與次數上限；超限 `MS_E_QUOTA` |
| 不可重入 | 同一 buffer 可多次 pin（計數），必須等量 unpin |
| 強制解除 | job 終止時全部解除，不管租約 |
| 不可 munmap | 租約期內客體 `munmap` 該區 → `MS_E_BUSY` |
| 位址不穩定 | pin 得到的位址不得跨呼叫快取（客體可能 realloc） |
| 寫入可見性 | pin 為 write 時，主空間寫入對客體立即可見（同一實體頁） |

---

## 9. 錯誤碼（封閉集合）

| 碼 | 語意 | 可重試 |
| --- | --- | --- |
| `MS_E_BAD_HANDLE` | 從未存在的 handle | 否 |
| `MS_E_STALE_HANDLE` | 存在過但已回收／關閉 | 否 |
| `MS_E_REVOKING` | 正在被強制回收 | 是（短延遲） |
| `MS_E_RIGHTS` | rights 不足 | 否 |
| `MS_E_POLICY` | 被策略拒絕（帶 `policy_id`） | 否 |
| `MS_E_JOB_GONE` | job 已終止 | 否 |
| `MS_E_NOSPACE` | 容量不足（`PO_RESERVE` 失敗） | 使用者清理後 |
| `MS_E_QUOTA` | 配額超限 | 否 |
| `MS_E_NOMEM` | 記憶體不足 | 否 |
| `MS_E_TOO_MANY` | 描述子／iovec 超限 | 否 |
| `MS_E_REENTRANT` | upcall 中重入同一 gate | 否 |
| `MS_E_RESTART` | 主空間重啟中 | 是（冪等服務） |
| `MS_E_DEGRADED` | 短路模式（策略／resmgr 不可用） | 是（稍後） |
| `MS_E_BUSY` | 物件正在被 pin／遷移 | 是 |
| `MS_E_NOTSUP` | 服務不支援此方法 | 否 |
| `MS_E_IO` | 底層 IO 錯誤（帶 errno 提示於 `aux`） | 視情況 |

**規則**：不得新增「其他」錯誤碼。新增必須同時更新投影層的對照表，否則客體會收到無法解釋的錯誤。

---

## 10. 併發與順序保證

| 保證 | 內容 |
| --- | --- |
| 同一 handle 的順序 | 同一執行緒對同一 handle 的呼叫，按程式順序生效 |
| 跨執行緒 | 無全域順序；需要順序者用 event／barrier |
| 取消 | `ASYNC` 呼叫有 `cancel_token`；取消是請求，不是保證（回 `MS_E_BUSY` 表示已在執行） |
| 重入 | 同一 gate 在 upcall 中不可重入（`MS_E_REENTRANT`） |
| 原子性 | 單一 gate 呼叫內，主空間狀態變更要嘛全做、要嘛全不做（journal 兩階段） |

---

## 11. 一致性測試（契約的驗收）

契約的價值取決於能不能被測。至少這七組：

1. **handle 生命週期**：grant → close → 使用（STALE）→ 重用 index（generation 增加）→ 舊 handle 失效。
2. **sticky 失效**：bound 後 revoke handle → 呼叫不得命中快路徑。
3. **權限提升**：偽造 cookie、改寫 patch slot（應觸發 segmentation fault 或 `MS_E_POLICY`）。
4. **pin 洩漏**：大量 pin 不 unpin → 應在 job 終止時全部釋放，且無記憶體洩漏。
5. **upcall 死鎖**：在 upcall 中呼叫同一 gate → 應回 `MS_E_REENTRANT`，不掛住。
6. **描述子邊界**：0 個、16 個、17 個描述子；iovec 1024／1025 個。
7. **版本協商**：`abi_required` 高於支援 → 拒絕載入並給可讀訊息。

這七組每次契約變更都要跑；跑不過不得發版。
