# 卷十七：名詞與識別字索引

| 項目 | 內容 |
| --- | --- |
| 本卷職責 | 一份可 grep 的權威清單：名詞、不變式、trap、階梯、策略點、錯誤碼 |
| 使用方式 | 程式碼註解只引用這裡的識別字，不另造縮寫 |

---

## 1. 名詞

| 名詞 | 定義 | 卷 |
| --- | --- | --- |
| 主空間 Mainspace | 語意權威。持有物件表、能力表、策略、生命週期、資源經紀。使用者態。 | 一、四 |
| AI 顧問層 AI Advisor | 提供自然語言理解、資源預測、應用識別、診斷解釋的建議層。**不是決策者**，輸出須經主空間確定性規則驗證。 | 一、十二、十五 |
| AI 工作界面 Agent Surface | 對 AI（與人）公開的對應件表面：目錄、型別化綁定、可執行範例、試跑。由契約生成，不手寫。 | 十八 |
| 硬體能力 Hardware Capability | 一個功能在某個裝置上的實測成本（時間／token、峰值記憶體）；不是布林值。 | 十九 |
| 能力三態 Capability State | declared／measured／verified；缺 `measured_by` 與日期者只能停在 declared。 | 十九 |
| 裝置解析 Device Resolution | 建立物件時把需求解析成實際可用裝置的唯一位置（`resolve_torch_device`）。 | 十九 |
| 綁定約束 Binding Constraint | 真正限制規模的資源；本專案為 host RAM 7 GB，不是 9.9 GiB VRAM。 | 十九 |
| 幻影讀數 Phantom Reading | 暫停後仍前進的 counter 讀數（`drm-cycles-ccs` 約 0.92）；不是 GPU 被用了。 | 十九 |
| 對帳 Reconcile | 用物理工作量（matmul 次數）驗證 duty 這類代理指標。 | 十九 |
| 計算租約 Compute Lease | AI 宣告需求、主空間回傳的硬體能力 handle；帶 resolved device、預算、降級原因與量測日期。 | 十九 |
| 對應件 | 一個可被呼叫的服務方法、策略點、錯誤碼或結構。目錄的最小單位。 | 十八 |
| 目錄 catalog | 機器可讀的對應件清單（`ms.catalog`），含版本、穩定性、成本、是否阻塞、生命週期、錯誤集合。 | 十八 |
| 穩定性等級 stability | frozen（語意凍結）／stable／experimental／deprecated（需帶遷移路徑）。 | 十八 |
| 成熟度 maturity | declared／implemented／wired／verified／production。每條需附可跑的驗證指令與日期，附不出就降回 declared。 | 十八 |
| 墓碑 Tombstone | 已移除對應件的目錄條目，帶 `replaced_by`；編譯期回「已移除，改用 X」。 | 十八 |
| 生命週期型別 lifetime kind | borrowed／owned／pinned／runtime（C 邊界，無型別保護）。 | 十八 |
| `ms-trial` | 在 sandbox 內試跑程式並回傳結構化失敗點的執行器。 | 十八 |
| 運行庫 Runtime | 主空間之下的能力服務實作（mem、fs、store、net、gfx…）。 | 三 |
| 適配層 Adaptation Layer | 把客體 ABI 投影成主空間服務呼叫的薄層。無狀態。 | 八 |
| 人格 Persona | 一組 ABI 語意參數（Win10、glibc 2.31、Android 14…）。無可執行邏輯。 | 八 |
| 能力 Capability | 對某物件的一組 rights，以不透明 handle 表示。 | 四 |
| 拆解 Decompose | 安裝期把二進位轉成主空間 IR + 殘餘映像。 | 八 |
| 命中 Miss | 執行期遇到未拆解／未支援的語意。 | 十 |
| 導回 Redirect | 命中後把請求交回主空間處理，再返回原執行流。 | 十 |
| 殘餘映像 Residual Image | 未拆解部分的原始二進位，保留原始佈局與簽章。 | 三 |
| 策略點 Policy Point | 主空間中必須執行授權決策的位置。 | 四 |
| Job | 資源歸屬與回收單位。對應一個 cgroup v2 子樹。 | 四 |
| 租戶 Tenant | 資料與命名空間的隔離單位。 | 十一 |
| 工作階段 Session | 一組 job 與顯示經紀的生命期（boot／user／kiosk）。 | 十二 |
| 顯示經紀 Display Broker | 持有 DRM master、負責合成與輸入的獨立進程。 | 十二 |
| 資源經紀 resmgr | 做放置、遷移、回收、保留決定的服務（主空間策略側）。 | 五 |
| 容量面 Capacity Surface | 使用者可見的唯一容量數字 `A`。 | 五 |
| 健康面 Health Surface | 使用者可見的單一健康燈（綠／黃／紅）。 | 五 |
| 意圖 Intent | 物件宣告的需求類別：DURABLE／LATENCY／DISCARDABLE／BULK。 | 五 |
| 可再生 Regenerable | 物件是否可由擁有者重建。決定能否自動回收。 | 四、五 |
| 決策記錄 Decision Record | 每筆自動決策的因果記錄。 | 五、十五 |
| 隔離區 Quarantine | 自動化移走不可再生資料的唯一去處，有 TTL。 | 六 |
| 池 Pool | 一組裝置的容量集合，對使用者呈現為單一數字。 | 六 |
| 內容尋址儲存 CAS | 以內容雜湊為識別字的儲存（blob + chunk）。 | 六 |
| 置換池 Swap Pool | 唯一的實體置換空間；客體的 pagefile 是投影。 | 七 |
| 信任層級 trust_tier | manifest 標記的隔離級（restricted／standard／vm）。 | 三、十一 |
| 契約 Contract | 卷十定義的 gate ABI 與行為保證。只能加不能改。 | 十 |

---

## 2. 不變式索引

| 編號 | 一句話 | 主題 |
| --- | --- | --- |
| I1 | 權威狀態只在主空間 | 狀態 |
| I2 | 跨界只傳 handle，不傳指標 | 邊界 |
| I3 | 人格生命期內不可變 | 人格 |
| I4 | 殘餘映像永遠保留，拆解可回退 | 可回退 |
| I5 | 內核無人稱分支 | 內核 |
| I6 | 拒絕必須可歸因（policy_id） | 稽核 |
| I7 | sticky 只快取路由 | 效能 |
| I8 | 跨界點 unwind-safe | 例外 |
| I9 | 容量面守恆且可稽核 | 資源 |
| I10 | 不刪不可再生資料 | 資源 |
| I11 | 殘餘映像的 ambient authority 是顯式例外 | 邊界 |
| I12 | 決策必留痕 | 自動化 |
| I13 | 放置只看意圖與觀測，不看裝置名 | 儲存 |
| I14 | 置換池唯一，客體 pagefile 是投影 | 記憶體 |
| I15 | 不自寫驅動；先 upstream | 成熟件 |
| I16 | 契約只加不改 | 契約 |
| I17 | 安全決策在策略，不在人格 | 安全 |
| I18 | 顯示不進主空間熱路徑 | 即時性 |
| I19 | 只露兩個數字（容量、健康） | 介面 |
| I20 | AI 不在確定性路徑上 | AI |
| I21 | 介面由契約生成且可被機器驗證 | AI |
| I22 | 裝置字串必須等於張量所在裝置 | AI |
| I23 | 加速器的啟用必須有同功能實測勝過 CPU | AI |
| I24 | 硬體能力只能經由計算租約取得 | AI |

---

## 3. Trap 分類

| 碼 | 名稱 | 時機 | 去向 |
| --- | --- | --- | --- |
| T0 | 不可翻譯 | 拆解期／首次執行 | 退回殘餘映像 |
| T1 | 未支援 syscall | 執行期 | 監督進程 → 主空間 |
| T2 | 載入期解析失敗 | 載入期 | 模組替換或拒絕載入 |
| T3 | 語意歧義 | 執行期 | 人格策略回導 |
| T4 | 需要特權 | 執行期 | 拒絕 → 建議 L4 |
| T5 | 反竄改偵測 | 執行期 | 整進程轉 L4 |

---

## 4. 執行模式階梯

| 碼 | 定義 | 隔離級 |
| --- | --- | --- |
| L0 | 原生應用（為主空間編譯） | S0 |
| L1 | 已拆解應用（IR） | S0 |
| L2 | 客體 + HLE | S1 |
| L3 | 客體 + syscall 轉譯 ± 二進制翻譯 | S1 |
| L4 | 完整 OS 於微虛擬機 | S3 |
| L5 | 殘餘映像直接執行（seccomp unotify 收斂） | S2 |

隔離級：S0（僅 gate）、S1（shim + Landlock + namespace）、S2（直接 syscall + seccomp unotify）、S3（硬體虛擬化）。

---

## 5. 策略點

| 碼 | 觸發 |
| --- | --- |
| `PO_OPEN` | 取得新物件 handle |
| `PO_EXEC` | 建立新執行映像（含 trust_tier 升降） |
| `PO_CONNECT` | 建立網路連線 |
| `PO_MAP` | 映射可執行記憶體 |
| `PO_IOCTL` | 裝置控制 |
| `PO_GPU_SUBMIT` | 提交 GPU 命令流 |
| `PO_GRANT` | 傳遞 handle |
| `PO_PIN` | 釘住客體 buffer |
| `PO_RESERVE` | 承諾容量 |

---

## 6. 錯誤碼

| 碼 | 語意 | 可重試 |
| --- | --- | --- |
| `MS_E_BAD_HANDLE` | 從未存在 | 否 |
| `MS_E_STALE_HANDLE` | 存在過但已回收 | 否 |
| `MS_E_REVOKING` | 正在被強制回收 | 是 |
| `MS_E_RIGHTS` | rights 不足 | 否 |
| `MS_E_POLICY` | 策略拒絕（帶 policy_id） | 否 |
| `MS_E_JOB_GONE` | job 已終止 | 否 |
| `MS_E_NOSPACE` | 容量不足 | 使用者清理後 |
| `MS_E_QUOTA` | 配額超限 | 否 |
| `MS_E_NOMEM` | 記憶體不足 | 否 |
| `MS_E_TOO_MANY` | 描述子／iovec 超限 | 否 |
| `MS_E_REENTRANT` | upcall 中重入 | 否 |
| `MS_E_RESTART` | 主空間重啟中 | 是（冪等） |
| `MS_E_DEGRADED` | 短路模式 | 是（稍後） |
| `MS_E_BUSY` | 物件被 pin／遷移中 | 是 |
| `MS_E_NOTSUP` | 服務不支援此方法 | 否 |
| `MS_E_IO` | 底層 IO 錯誤 | 視情況 |
| `MS_E_DEVICE_UNAVAILABLE` | 請求的硬體裝置不可用（卷十九） | 否（回饋可用替代） |

---

## 7. 結構與服務名

| 名稱 | 內容 | 卷 |
| --- | --- | --- |
| `gate_call` / `gate_result` | 跨界呼叫與結果 | 十 |
| `ms_desc` / `ms_iovec` | 描述子陣列與分散聚集 | 十 |
| `handle_entry` | handle 表項（含 generation、rights_epoch、refcount、state） | 四 |
| `object_traits` | `regenerable` / `intent` / `durability` | 四 |
| `persona_desc` | 人格參數表 | 八 |
| `policy_query` / `policy_reply` | 策略介面 | 四 |
| `device_class` | 裝置抽象（不看裝置名） | 六 |
| `ms_handle` | 對外不透明的 u64 handle | 四 |
| `ms.catalog` | 生成的對應件目錄（JSON） | 十八 |
| `ms-trial` | sandbox 試跑器（CLI） | 十八 |
| `requires.hardware` | 目錄第三軸：device、dtype、max_host_rss_mib、measured_at、state | 十九 |

服務名：`mem`、`thread`、`time`、`fs`、`store`、`net`、`gfx`、`gpu`、`input`、`sync`、`crypto`。

---

## 8. 常用縮寫（僅限這些）

| 縮寫 | 全稱 |
| --- | --- |
| HLE | High-Level Emulation（函式庫級模擬） |
| BT | Binary Translation（二進制翻譯） |
| CAS | Content-Addressable Storage |
| TCB | Trusted Computing Base |
| PSI | Pressure Stall Information |
| DAMON | Data Access Monitor |
| VFIO | Virtual Function I/O |
| COW | Copy-on-Write |
| GC | Garbage Collection（儲存回收） |
| TTL | Time To Live |
| p99 | 第 99 百分位延遲 |
| RSS | Resident Set Size（host 記憶體高水位） |
| XPU | Intel Xe 運算裝置（本專案為實驗性路徑） |
| duty | GPU cycle 使用率（`drm-cycles-ccs` 比值） |

---

## 9. 文件地圖（速查）

```
README.md                  導覽與索引
DESIGN.md                  卷一 總綱
design/01-principles.md    卷二 原則與不變式
design/02-layers.md        卷三 層與接縫（含 L5）
design/03-mainspace.md     卷四 主空間
design/04-resources.md     卷五 一數一燈
design/05-storage.md       卷六 儲存
design/06-memory.md        卷七 記憶體
design/07-adapter.md       卷八 適配層
design/08-kernel.md        卷九 內核機制
design/09-contract.md      卷十 回導契約
design/10-security.md      卷十一 安全
design/11-runtime.md       卷十二 執行時
design/12-components.md    卷十三 選型
design/13-roadmap.md       卷十四 路線
design/14-observability.md 卷十五 診斷
design/15-risks.md         卷十六 風險
design/16-glossary.md      卷十七 名詞
design/17-agent-surface.md 卷十八 AI 工作界面
design/18-hardware.md      卷十九 硬體使用
```
