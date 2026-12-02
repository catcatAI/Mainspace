# 卷四：主空間

| 項目 | 內容 |
| --- | --- |
| 本卷職責 | 物件管理器：命名、handle、策略、生命週期、可靠性 |
| 上游 | `01-principles.md`（I1、I2、I6） |
| 下游 | `05`、`09`、`10`、`11`、`14` |

---

## 0. 主空間不是翻譯器

主空間不是「syscall 翻譯器」，是**物件管理器**。它回答三個問題：

1. 這個東西是什麼？（物件、型別、命名空間）
2. 誰可以對它做什麼？（能力、rights、策略）
3. 它什麼時候消失？（job、生命週期、回收）

它**不回答**：這個 API 該回 `EINVAL` 還是 `ERROR_INVALID_PARAMETER`（人格的事）、這一幀何時送（顯示經紀的事）、這顆碟放哪（resmgr 的事）。

---

## 1. 物件命名空間

**不要用路徑。** 路徑把「命名」「階層」「權限」綁死，導致 drive letter、scoped storage、mount namespace 全部無法優雅表達。

三元組：

```
(type, namespace, name)
```

| 欄位 | 內容 | 誰決定 |
| --- | --- | --- |
| `type` | file、dir、device、socket、event、surface、gpu-context、shm、token… | 主空間（封閉集合） |
| `namespace` | `per-job`、`per-tenant`、`global-ro`、`persona-private` | 主空間 |
| `name` | 該命名空間內的名字，**大小寫語意由人格投影決定** | 人格投影 |

人格投影負責把 `C:\Users\x\a.txt` 或 `/home/x/a.txt` 映射到三元組，並負責大小寫摺疊、符號連結解析、`..` 邊界檢查。主空間只認三元組。

**別名（alias）**是獨立的物件，指回目標；刪除別名不刪目標。這讓 `C:` 與 `/` 可以同時指向同一個 `per-tenant` 命名空間而不產生兩份真相。

---

## 2. 能力句柄

主空間沒有 ambient authority **在 gate 路徑上**（殘餘映像的例外見卷三 2.4）。

### 2.1 對外形態

```c
typedef uint64_t ms_handle;   /* 對客體不透明 */
```

客體不得解讀位元。內部佈局（不對外承諾）：

```
handle = (generation:u32 << 32) | index:u32
```

- `index` 指向 per-process handle table 的表項。
- `generation` 在 index 重用時遞增。改為 32 位元（原設計 u16，65536 次重用在高頻開關檔的程式上會 ABA）。
- **rights 不在 handle 裡**，在表項裡。guest 拿到 u64 改不動自己的權限。

表項：

```c
struct handle_entry {
    object_ref obj;          /* 物件指標（主空間內部） */
    uint32_t   rights;       /* bitmap */
    uint16_t   scope;        /* job / tenant / global */
    uint16_t   flags;
    uint32_t   generation;   /* 與 handle 高 32 位比對 */
    uint32_t   refcount;     /* 進行中的呼叫數，用於安全釋放 */
    uint8_t    state;        /* VALID / CLOSING / REVOKING / FREED */
};
```

### 2.2 handle 生命週期（修正版）

原設計的狀態機有一條死路：`close()` 指向 `REVOKED`，而 `REVOKED` 沒有出邊，`FREED` 只能從 `REVOKING` 到達。結果是自願關閉的 handle 永遠不回收。本版重畫：

```
                    grant()
                      │
                      ▼
                 ┌─────────┐  close()   ┌──────────┐  refcount==0  ┌────────┐
                 │  VALID  │───────────▶│ CLOSING  │──────────────▶│ FREED  │
                 └────┬────┘            └──────────┘               └────────┘
                      │ revoke()                ▲
                      ▼                         │ index 可重用
                 ┌───────────┐  最後一個呼叫結束 │ generation++
                 │ REVOKING  │──────────────────┘
                 └───────────┘

  任何狀態下被使用：
    CLOSING  → 允許（grace：已進入的呼叫完成）
    REVOKING → MS_E_REVOKING（可重試）
    FREED    → MS_E_STALE_HANDLE（不可重試）
```

四條規則：

1. **`close` 是自願釋放，`revoke` 是強制回收**（策略降級、job 終止、人格違規）。
2. **`CLOSING` 是 grace 狀態**：進行中的呼叫（`refcount > 0`）允許完成，新的呼叫拒絕並回 `MS_E_STALE_HANDLE`。這避免「關閉後還有人用」的 use-after-free。
3. **`FREED` 是唯一終態**，只有兩條入邊：`CLOSING` 且 `refcount==0`，`REVOKING` 且最後一個呼叫結束。
4. **區分「從來沒有」與「曾經有但被收回」**：`MS_E_BAD_HANDLE`（index 越界／generation 從未存在）vs `MS_E_STALE_HANDLE`（存在過但已回收）。除錯時這個區別值幾個小時。

### 2.3 授予與傳遞

- `grant(handle, rights_subset)` 只能縮減，除非持有 `RIGHT_GRANT`。
- 跨進程傳遞走 `send_handle`，主空間檢查 `(persona, tenant, job)` 關係後發新 handle。
- 傳遞是**轉移**還是**複製**要明示：`SEND_MOVE` 讓來源 handle 進入 `CLOSING`。
- `rights` 的封閉集合：`READ`、`WRITE`、`EXEC`、`MAP`、`GRANT`、`SEND`、`WAIT`、`SIGNAL`、`ADMIN`、`PIN`。不得新增未在文件中的 right。

---

## 3. 策略點

策略點是「必須問一句」的位置。設計上要少而硬：**每個策略點都要能回答「為什麼不是兩個」**。

| 策略點 | 觸發 | 預設決策 | 為什麼在這裡 |
| --- | --- | --- | --- |
| `PO_OPEN` | 取得新物件 handle | 依 persona 路徑規則 + job 範圍 | 唯一的命名解析點 |
| `PO_EXEC` | 建立新執行映像 | 檢查簽章、拆解清單、`trust_tier`、人格一致性 | 隔離級只能在此升降 |
| `PO_CONNECT` | 建立網路連線 | 依 job 的網路 profile | 網路是主要外洩面 |
| `PO_MAP` | 映射可執行記憶體 | 拒絕 W+X，除非人格明確要求 | JIT 與反竄改的交界 |
| `PO_IOCTL` | 裝置控制 | 白名單制，預設拒絕 | 裝置是唯一能碰硬體的使用者態入口 |
| `PO_GPU_SUBMIT` | 提交 GPU 命令流 | 檢查 context 歸屬與 job | GPU 記憶體可繞過所有行程隔離 |
| `PO_GRANT` | 傳遞 handle | 檢查 job 邊界 | 權限只能在此收縮或轉移 |
| `PO_PIN` | 把客體 buffer 釘住供主空間讀寫 | 檢查長度上限、租約 | 原設計缺這個點，pin 等於零成本取得讀寫能力 |
| `PO_RESERVE` | 承諾容量（配置、快照、安裝） | 檢查容量面（I9） | 讓「可用量」不可能被超賣 |

### 3.1 策略模組的位置

策略模組跑在主空間**外**（獨立進程、受限權限），主空間只透過固定介面查詢。這樣策略可以替換、審計、重啟，而不影響主空間穩定性。

介面只有一個動詞：

```c
struct policy_query { uint32_t point; ms_handle obj; uint32_t rights; u64 ctx[4]; };
struct policy_reply { uint8_t decision; uint64_t policy_id; uint32_t ttl_ms; };
/* decision: ALLOW / DENY / ALLOW_ONCE / DEFER */
```

`policy_id` 是 I6 的載體：任何拒絕都要能回指到一條可讀的規則。

### 3.2 策略快取

快取鍵 `(point, obj_type, rights_set, persona, job_profile)`，TTL 由策略給。**快取的是決策，不是資料**（I7）。快取失效由三件事觸發：TTL、物件狀態變更、策略模組重載。

---

## 4. 生命週期與身分

### 4.1 Job 是回收單位

借鏡 Windows Job Object 的成功經驗：

- 每個進程屬於且僅屬於一個 job。
- job 下所有執行緒、handle、映射、GPU context、surface 在 job 終止時一次回收。
- 子進程預設繼承 job，除非顯式 `job_breakaway`（需 `JOB_BREAKAWAY` right）。
- job 對應一個 cgroup v2 子樹（內核提供限制與回收機制，主空間提供語意）。

### 4.2 身分三元組

```
(persona_id, tenant_id, job_id)
```

三者一起決定可見命名空間與可用能力。**persona 由執行緒 TCB 查表填入，不是 guest 傳入**（卷十 3.3）。

### 4.3 `regenerable` 與 `intent`（資源治理的接口）

每個物件在建立時帶兩個欄位，它們同時服務相容性與資源治理：

```c
struct object_traits {
    uint8_t  regenerable;  /* 0 = 不可重建（使用者資料）；1 = 可重建（快取、索引、編譯產物） */
    uint8_t  intent;       /* DURABLE / LATENCY / DISCARDABLE / BULK */
    uint32_t durability;   /* 需要幾份副本才能宣告安全 */
};
```

- `regenerable = 0` 的物件：自動化不得刪除（I10），只能移入隔離區。
- `regenerable = 1` 的物件：可隨時回收，回收後由擁有者重建。
- `intent` 是放置決策的唯一輸入之一（另一個是觀測）。

**「能不能丟」與「能不能給」是同一個屬性的兩個投影**：不可重建的物件既不該被自動回收，也不該被隨手授予。

---

## 5. 位址空間策略

主空間**不搬移客體的記憶體**。客體保留自己的佈局（映像基底、堆、堆疊、JIT 區）。理由：

1. AOT 之後指標不再是位址，全面指標改寫不可行（尤其 C/C++ 的指標算術與 `container_of`）。
2. 保留佈局讓殘餘映像可在原位執行，回退成本接近零。
3. 反竄改檢查（代碼段雜湊）在保留佈局時仍可能通過。

因此交界是 **call gate**。主空間要讀寫客體 buffer 時：

```c
ms_status pin(ms_handle buf, uint64_t *out_addr, uint64_t *out_len, uint32_t lease_flags);
ms_status unpin(ms_handle buf);
```

### 5.1 Pin 的規則（原設計缺）

- pin 是**租約**，不是永久映射：預設只在本次 gate 呼叫內有效，呼叫結束自動解除（I8）。
- `LONG_LIVED` 租約僅供 DMA／GPU buffer，需 `RIGHT_PIN` 且經 `PO_PIN`。
- 每個 job 有 pin 位元組上限與 pin 次數上限；超限回 `MS_E_QUOTA`。
- job 終止強制解除該 job 全部 pin，不管租約是否到期。
- pin 的位址不得跨呼叫快取（客體可能 realloc）。
- **pin 過的區域在租約期內不可被客體 `munmap`**；嘗試則回 `MS_E_BUSY`。

---

## 6. 主空間自身的可靠性（原設計空白）

主空間是單點。它掛掉，整個系統的語意權威就沒了。因此必須定義三件事。

### 6.1 主空間的狀態分級

| 級 | 內容 | 能否重建 |
| --- | --- | --- |
| **權威狀態** | 物件表、handle 表、job 樹、配額 | 可從 journal 重建（見 6.2） |
| **衍生狀態** | 策略快取、sticky 表、熱度統計 | 可丟棄，重建即可 |
| **外部狀態** | 檔案內容、GPU context、surface | 不在主空間；主空間只有引用 |

### 6.2 Journal 與重建

- 每個改變權威狀態的操作寫一條 journal 記錄（append-only，fsync 批次）。
- 主空間啟動時：載入最近快照 + 重放 journal；重建 handle 表時 **generation 全部遞增**（舊 handle 一律失效，這是正確語意：對外從未承諾跨重啟的 handle 穩定）。
- 重建的目標不是「恢復到崩潰前一瞬間」，而是「恢復到一致且無洩漏」。崩潰時進行中的呼叫一律視為失敗。

### 6.3 熱升級與重啟語意

- 主空間可熱升級：新舊兩個實例短暫共存，透過 journal 交接所有權，舊實例在 drain 完成後退出。
- **重啟不得讓畫面黑屏**（I18）：顯示經紀持有 surface，主空間重啟期間只影響「新操作」，不影響已提交的幀。
- 客體可見的後果：正在進行的 gate 呼叫回 `MS_E_RESTART`（可重試，且是冪等安全的服務才允許自動重試）。
- job 樹在重啟後必須仍然存在；無法重建的 job（例如其客體已死）標記 `ORPHANED` 並在 TTL 後回收。

### 6.4 短路模式

當策略模組或 resmgr 不可用時，主空間進入**受限模式**：

- 只允許已經 sticky 的呼叫（決策已快取且未過期）。
- 新開啟、新連線、新執行一律拒絕，回 `MS_E_DEGRADED`。
- 已在跑的 job 不被殺。
- 健康面顯示黃燈（見卷五 5.4）。

**這是刻意的**：不確定時不做（原則 1.10），而不是全部放行。

---

## 7. 配額

| 配額 | 單位 | 超過時 |
| --- | --- | --- |
| handle 數 | per-process / per-job | `MS_E_QUOTA`，並記錄「誰在漏」 |
| pin 位元組 | per-job | `MS_E_QUOTA` |
| 映射位元組 | per-job（cgroup memory.max 為後盾） | 配置失敗，非 OOM |
| 承諾容量 | per-tenant | `PO_RESERVE` 拒絕 |
| job 數 | per-tenant | `PO_EXEC` 拒絕 |

配額的數字不暴露給客體（除 `MS_E_QUOTA` 這個錯誤碼），但**在診斷面完全可見**（卷十五）。

---

## 8. 主空間不做的事（清單）

| 不做 | 誰做 |
| --- | --- |
| 翻譯 ABI | 適配層 |
| 決定 swap 大小 | 主空間的 resmgr（不是核心物件邏輯），見卷七 |
| 合成畫面 | 顯示經紀 |
| 實作檔案系統 | 內核 + store 服務 |
| 決定資料放哪顆碟 | resmgr，見卷六 |
| 記住 guest 的最後錯誤碼 | 人格投影（thread-local） |
