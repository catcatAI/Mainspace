# Mainspace 主機零實驗風險開發計畫


> **計畫治理：** 本文件是專項技術計畫；全專案排序、依賴裁決與唯一 NEXT 以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。本文件不得自行改變跨子系統執行順序。

- 日期：2026-12-05
- 狀態：計畫（A 級主機保護約束；待執行）
- 適用範圍：目前日常使用的開發主機
- 核心決策：主機不得承擔實體硬體實驗風險；允許受控虛擬機與經審核的唯讀觀測。
- 原則：主機安全優先於功能進度；不以「可回復」作為執行高風險操作的理由。


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-GOV-001**。
- **階段對應：** Phase 0–5：每階段必讀主機風險分級、依賴循環與測試邊界；E1/硬體章節另查 R-HW-001。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## 1. 決策與承諾邊界

使用者選定 A：

> 目前日常使用的主機完全不能承擔任何實驗風險；可用 VM 和唯讀觀測。

本計畫將它落成下列工程約束：

1. 不在日常主機上執行會改變實體硬體、核心、驅動、韌體、裝置狀態或分割區的實驗。
2. 不把實體裝置交給 Mainspace runtime、guest、測試程序或 AI agent 控制。
3. 所有硬體管理、裝置生命週期、DMA、GPU、儲存、電源管理等功能，先以虛擬後端／mock 驗證。
4. 唯讀觀測僅限經逐項審核的被動資料來源；「只讀」不是絕對零風險，不允許任意 sysfs/debugfs/ioctl 探測。
5. 不宣稱物理零風險。本計畫目標是取消實驗程式對實體硬體的控制能力，並把剩餘主機風險降到最低。
6. 不因開發需要而要求使用者承擔主機故障、資料損毀或不可逆設定變更。

## 2. 執行環境分級

| 級別 | 環境 | 可做事項 | 禁止事項 |
|---|---|---|---|
| E0 | 純軟體單元測試 | mock、純函式、狀態機、資源帳本、契約測試 | 直接讀寫實體裝置 |
| E1 | 虛擬硬體 | QEMU TCG 預設；QEMU/KVM CPU acceleration 僅在逐次明確核准後使用；專案專屬虛擬磁碟、虛擬 CPU/RAM/GPU/顯示/網路模型 | VFIO/實體裝置 passthrough、USB/PCI/GPU/磁碟直通 |
| E2 | 唯讀觀測 | 僅讀取核准清單中的被動系統資訊 | 主動硬體探測、裝置 ioctl、寫入型 sysfs、debugfs、SMART/NVMe 指令型測試 |
| E3 | 實體硬體控制 | **本主機不開放** | 驅動載入、韌體更新、DMA、PCI reset、電源管理、裝置初始化、實體磁碟寫入等全部禁止 |

E1 的虛擬機本身仍會消耗主機資源，因此必須限制 CPU、RAM、磁碟容量與執行時間。虛擬化不是無成本，也不是自動安全。

## 3. 現有程式基線（已知，不代表已完成風險盤點）

目前程式庫已具備：

- `runtime/l5/landlock.py`、`runtime/l5/supervisor.py`：近期已修正 Landlock 規則不完整時 fail-closed；指定 Landlock 失敗時不啟動 guest。
- `runtime/sensors.py`：讀取 hwmon、EDAC、NVMe 的 Linux sysfs 路徑，程式註明為唯讀；目前實作以檔案列舉與讀取為主。
- `runtime/l4.py`：L4/KVM/VFIO 介面尚非完整實作。
- `runtime/hwledger.py`、`runtime/aiadvisor.py`、`runtime/resmgr.py`：已有硬體帳本、顧問與資源管理相關模組。

近期測試基線：579 passed、0 failed。這只代表當時自動化測試通過，不代表已證明整台主機沒有硬體風險，也不代表所有硬體路徑都已盤點。

**特別注意：** `runtime/sensors.py` 的 smoke 路徑會實際讀取主機 sysfs。未完成逐路徑審核前，不把它當作日常 CI／壓力測試的一部分；單元測試優先使用暫存目錄與固定 fixture。

## 4. Phase 0 — 凍結風險邊界與建立清單

第一階段只讀檢查，不執行硬體操作。

### 4.1 程式入口盤點

逐一盤點：

- `/dev`、`/sys`、`/proc` 的存取點；
- `ioctl`、`mmap`、`open`、`write` 等可能觸及裝置的入口；
- `mount`、`umount`、namespace、seccomp、Landlock 等核心介面；
- PCI、DRM、GPU、NVMe、SMART、EDAC、hwmon、DMA、KVM、VFIO；
- subprocess／CLI 是否可能呼叫系統管理命令；
- 測試是否會建立真實 namespace、掛載、變更網路或操作 block device；
- agent／插件／guest 是否能繞過 runtime 直接存取主機裝置。

### 4.2 產出文件

建立 `research/HARDWARE_ACCESS_INVENTORY.md`，每個入口必須記錄：

| 欄位 | 說明 |
|---|---|
| 模組／函式 | 具體程式位置 |
| 存取目標 | 路徑、裝置類型、核心介面 |
| 操作類型 | 被動讀取／主機資源消耗／寫入／控制／未知 |
| 觸發方式 | CLI、runtime、guest、測試、背景任務 |
| 可否模擬 | fixture、mock、虛擬後端 |
| 政策 | `VIRTUAL_ONLY`、`READ_ONLY_APPROVED`、`HOST_RESOURCE_BOUNDED`、`PHYSICAL_CONTROL_BLOCKED`、`UNKNOWN_REQUIRES_REVIEW` |
| 證據 | 程式行為、測試、審核者與日期 |

未知一律視為拒絕，不得默認安全。

## 5. Phase 1 — 建立 Host Protection Policy

在 HAG（Hardware Access Governance）正式實作前，先定義單一政策來源：

- **Default Deny**：未明確列入 allowlist 的硬體操作拒絕。
- **No Physical Control**：本主機的實體控制權永不授予 Mainspace guest／agent。
- **Backend Identity**：明確區分 virtual、approved-read-only、physical。
- **Operation Classification**：read、write、initialize、reset、power、dma、passthrough 分開分類。
- **Policy ID**：每次拒絕都能指出規則 ID 與原因。
- **Audit Trail**：記錄時間、模組、操作類型、目標類型、policy ID；避免記錄不必要的敏感內容。
- **No Self-Elevation**：應用、guest、AI 不得自行修改政策或把 virtual backend 升級成 physical backend。
- **Fail Closed**：政策載入失敗、後端身份不明、審核缺失時拒絕操作。

政策不能只靠應用程式自律。對受管 guest，還必須以 VM 裝置配置、無直通、無共享裝置等外層限制形成能力邊界。

## 6. Phase 2 — 虛擬後端優先

所有可開發的硬體能力先提供虛擬後端：

| 能力 | 虛擬化方式 | 驗證內容 |
|---|---|---|
| CPU | 虛擬核心／排程模型 | 配額、搶占、延遲、故障 |
| RAM | 虛擬容量與頁面模型 | reserve/commit、reclaim、OOM |
| GPU/VRAM | 純軟體帳本與虛擬裝置 | 配額、context、資源回收 |
| Storage | 專案專屬虛擬磁碟映像 | CAS、snapshot、GC、migration、故障注入 |
| Display | 虛擬 framebuffer | surface、compose、focus、frame budget |
| Input | 合成事件 | 路由、權限、丟失與重複事件 |
| Network | 虛擬網路或完全離線 mock | policy、隔離、連線生命週期 |
| DMA/IOMMU | 純資料模型 | 映射權限、越界拒絕、解除映射 |

不得用實體裝置直通來「讓模擬更真實」。

### E1 VM 預設限制

- 預設使用 QEMU TCG 軟體模擬；若需 QEMU/KVM CPU acceleration，必須對該次 VM 取得獨立明確核准。這不授權 Mainspace KVM API、L5 guest 或裝置 passthrough。
- 不啟用 PCI、GPU、USB、NVMe、block device passthrough。
- 不共享主機敏感目錄；不共享剪貼簿；不使用 host device mapping。
- 虛擬磁碟放在專案專屬目錄，使用可丟棄映像與快照。
- 網路預設關閉；確有必要時使用隔離網路，不橋接主機 LAN。
- 設定 CPU、RAM、磁碟與執行時間上限；避免 host OOM。
- 測試映像與正式資料分離，測試不得指向主機真實 block device。

## 7. Phase 3 — 唯讀觀測白名單

E2 不是任意讀取主機，而是明確的資料契約：

1. 逐項審核來源路徑與檔案語意。
2. 只讀取被動數值檔；禁止任意 ioctl、debugfs、裝置節點開啟與主動探測。
3. 限制讀取頻率、檔案數、資料大小與逾時。
4. 讀取失敗回報 `unknown/unavailable`，不得把缺欄位當作數值 0。
5. 觀測資料只供顯示／診斷；不得觸發寫入、超頻、降壓、風扇控制、裝置重設或自動修復。
6. 不做 burn-in、benchmark、壓力測試或會改變硬體負載的量測。
7. 若某介面是否有副作用不明，移出 allowlist，回退到 fixture。

初始候選只包括經審核的被動資訊檔；`runtime/sensors.py` 目前讀取的 hwmon／EDAC／NVMe 路徑必須逐個檢查，不能因為模組註解寫「read-only」就整體自動核准。

## 8. Phase 4 — 測試與安全驗收

### 純軟體測試

- 使用 tmp_path／fixture 模擬 sysfs，不依賴真實主機硬體。
- 注入不存在、權限拒絕、格式錯誤、超大輸出、逾時等情況。
- 測試所有未授權 physical operation 都回拒絕。
- 測試未知 backend、政策缺失、政策解析錯誤時 fail-closed。
- 測試 guest 無法取得 host 裝置節點或共享目錄。
- 測試虛擬磁碟操作只觸及專案映像。

### 負向驗收

| 測試 | 必須結果 |
|---|---|
| guest 請求 physical GPU | 拒絕 |
| guest 請求 PCI/VFIO passthrough | 拒絕 |
| agent 請求裝置 reset／power control | 拒絕 |
| backend 身份未知 | 拒絕 |
| HAG 政策載入失敗 | 拒絕 |
| guest 嘗試開啟 host block device | 無裝置可見，且測試失敗 |
| 虛擬磁碟測試 | 只改動專案測試映像 |
| sensor 缺少欄位 | 回報 unknown，不偽造 0 |

### 主機安全驗收界線

自動化測試通過不等於實體硬體安全已被證明。驗收報告必須分開標示：

- `CODE_REVIEWED`：程式路徑已審查；
- `UNIT_TESTED`：mock／fixture 測試通過；
- `VM_VERIFIED`：在無直通的虛擬環境驗證；
- `READ_ONLY_REVIEWED`：唯讀資料來源逐項核准；
- `PHYSICAL_CONTROL_NOT_TESTED`：實體控制未測、也不在本主機允許範圍。

## 9. 禁止操作清單

本計畫期間，禁止在日常主機上由 Mainspace 開發／測試流程執行：

- `sudo` 或任何需要提升權限的實驗命令；
- `modprobe`、`insmod`、`rmmod`、驅動綁定／解除綁定；
- firmware／BIOS／UEFI 更新；
- VFIO bind、PCI reset、GPU reset、DMA 實體映射；
- `mount`、`umount`、`mkfs`、`fdisk`、`parted`、`blockdev`、對實體磁碟的低階寫入；
- `swapon`、`swapoff`、zram 實體配置變更；
- 電源管理、電壓、時脈、風扇控制；
- SMART/NVMe 自我測試、burn-in、硬體壓力測試；
- 任何無法明確證明只作用於 mock／虛擬映像的命令。

若工具或測試無法證明目標是虛擬資源，停止執行並改用 fixture。

## 10. Phase 5 — 整合既有子系統

在 Phase 0–4 驗收後，才逐項將既有模組接入政策：

- `runtime/sensors.py`：預設 fixture；核准後才允許 E2 被動觀測。
- `runtime/hwledger.py`：將資料來源與可信度一併記錄，區分測得、推估、未知。
- `runtime/resmgr.py`：只對虛擬資源執行分配／回收決策。
- `runtime/l4.py`：保留介面與 mock；本主機不實作 KVM/VFIO passthrough。
- `runtime/l5/`：維持 fail-closed；測試優先用 mock／非特權測試，不為測試而擴大主機權限。
- `runtime/aiadvisor.py`：只能提出建議，不得直接改變硬體或政策狀態。

## 11. 里程碑與退出條件

| 里程碑 | 交付 | 完成條件 |
|---|---|---|
| M0 主機保護基線 | `research/HARDWARE_ACCESS_INVENTORY.md` | 所有已知入口分類；未知入口封鎖 |
| M1 政策規格 | HAG policy schema／decision contract | default-deny、fail-closed、無自我升權 |
| M2 虛擬後端 | virtual device backends | 核心資源可在 mock／VM 中運作 |
| M3 隔離驗收 | VM profile + negative tests | 無 host device passthrough，資源有上限 |
| M4 唯讀白名單 | E2 source allowlist | 每個來源逐項審核，無主動探測 |
| M5 端到端驗證 | Host-Safe integration report | 核心流程在虛擬環境完整運作，實體控制路徑拒絕 |

任何階段若發現未分類的實體存取路徑，先停止相關功能，不以臨時放行解決。

## 12. 第一個實際任務

**先完成 M0：硬體存取面盤點。**

只讀程式碼與測試，不跑硬體 smoke、不執行 privileged 測試、不修改系統設定。優先確認：

1. sensors 的實際 sysfs 讀取路徑與呼叫者；
2. L4、VFIO、GPU、storage、DMA 的所有入口；
3. CLI／subprocess 的系統命令入口；
4. 測試中可能建立真實 namespace、mount 或觸及裝置的案例；
5. guest／agent 能否直接接觸主機裝置。

完成盤點與分類後，再依證據決定 HAG 最小實作範圍。不要先寫一個龐大的硬體防火牆，再回頭猜哪些地方需要它。


## 13. 執行記錄（2026-12-05）

- [x] M0 第一輪唯讀程式碼盤點已建立：`research/HARDWARE_ACCESS_INVENTORY.md`。
- [ ] M0 尚未完成：目前為 `PARTIAL_CODE_REVIEWED`，仍需盤點其餘 shell、測試、外部程序與間接入口。
- [x] 已確認 `runtime/l4.py` 的 KVM 探測會以 `O_RDWR` 開啟 `/dev/kvm` 並執行 ioctl；`KVMRunner` 會建立並執行 guest。
- [x] 已確認 `tests/test_l4.py` 會直接使用真實 host KVM；A 級主機上禁止執行此測試模組。
- [x] 已確認 `runtime/sensors.py` 的預設路徑會讀取真實 sysfs；`tests/test_sensors.py` 含 host-path 測試，應改用 fixture。
- [x] 已確認 `runtime/selfcheck.py` 會讀取部分 `/sys`、`/proc` 並列舉 `/dev/dri`；目前未見它開啟 DRM 裝置節點。
- [x] 已標出 L5 namespace、seccomp、Landlock 的主動核心介面；這些不是實體硬體控制，但測試仍應留在隔離環境。
- [ ] 尚未執行 sensor smoke、Mainspace KVM probe/guest、privileged namespace 測試或硬體命令。另有一次經獨立核准的通用 Linux QEMU/KVM B0 測試 VM（無網路、無磁碟、無共享目錄、無硬體 passthrough），其範圍與證據見第 20 節；它不是 Mainspace KVM/L5 guest 整合。
- [ ] 尚未核准任何 E2 唯讀來源；所有 sysfs 候選仍需逐項語意審查。

該段記錄的是 M0 初始盤點當時的範圍；後續 B0 通用 Linux VM 是另行核准的一次性測試，並未修改 runtime、主機設定或實體裝置。M0 仍不得標成完成。


## 14. 執行記錄（2026-12-05，測試隔離）

- [x] `runtime/sensors.py:smoke_sensors()` 新增可注入 `SensorReader` 的選項；不傳入時維持原本 CLI 的 live host reader 行為。
- [x] `tests/test_sensors.py` 改為只建立 pytest 暫存目錄中的 hwmon / EDAC / NVMe fixture；不再依賴真實主機的感測器數量或數值。
- [x] `tests/test_l4.py` 改為 mock `os.open`、`fcntl.ioctl`、`os.close` 等 KVM 邊界；不再建立真實 VM 或執行 guest。
- [x] 安全範圍內重跑：`python3 -m pytest -q tests/test_sensors.py tests/test_l4.py`，結果 13 passed。
- [x] 上述測試只觸及 pytest 暫存目錄及 mock KVM 邊界；沒有開啟真實 `/dev/kvm`，沒有讀取主機 sysfs。
- [ ] `runtime/cli.py sensors` 仍呼叫預設 live reader；本輪未執行該 CLI。它必須繼續被視為明確的主機觀測操作，不屬於一般單元測試。
- [ ] KVM 真實整合測試尚未提供安全替代驗證；本輪只驗證 wrapper 的 mock 邊界與失敗路徑。
- [ ] 尚未執行完整 pytest suite，因其中還有 namespace、Landlock、執行程序及其他可能與宿主核心互動的測試。
- [ ] M0 全 repo 入口盤點仍未完成；M1 測試隔離只完成 Sensors 與 KVM 兩個切片。

本輪修改限於 sensor reader 的依賴注入、兩個測試模組及文件。沒有執行 KVM、sensor smoke、CLI sensors、namespace、Landlock、VM 或硬體操作。


## 15. L5 硬體邊界阻斷項（2026-12-05）

新增阻斷項：目前 L5 預設策略不能視為 A 級硬體安全配置。

程式碼證據：
- `policy.py` 將 `/dev`、`/sys` 設為 passthrough。
- `supervisor.py` 預設 Landlock policy 將 `/dev` 放入 allowed_write。
- `whitelist.py` 將 `ioctl` syscall 16 設為 DIRECT。
- `landlock.py` 雖定義 `LANDLOCK_ACCESS_FS_IOCTL_DEV`，但目前 `READ_WRITE` handled mask 未包含它。

可能結果：只要宿主憑證允許開啟某個 device node，guest 便可能透過 passthrough 存取該節點並直接呼叫 ioctl。尤其 `/dev/kvm` 位於 passthrough 前綴。這是靜態程式碼路徑風險，尚非實際利用證明；本輪沒有開啟任何裝置或執行 guest。

**決策：在此阻斷項修復及負向測試完成前，不得在受保護日常主機上執行任何不受信任 guest。**

後續工作順序：
1. 先用純函式測試設計 default-deny device path policy。
2. 將 ioctl 改為預設攔截／拒絕，僅允許明確審核的虛擬裝置操作。
3. 檢查 Landlock ioctl-dev handled rights 與 kernel feature compatibility；安全配置不可靜默降級。
4. 加入 `/dev/kvm`、`/dev/dri`、raw block device、未知 device node 的負向測試。
5. 以 mock syscall boundary 測試 supervisor 行為。
6. 只有在純軟體負向測試通過後，才規劃獨立、可丟棄且非日常主機的 kernel integration 環境。

本輪沒有修改 L5 policy、seccomp filter、Landlock rights 或執行任何 guest。


## 16. 純策略／路徑測試的安全範圍驗證

- [x] 執行 `tests/l5/test_boundary_policy.py`、`tests/l5/test_exec_policy.py`、`tests/l5/test_dirfd_policy.py`，與已隔離的 Sensors/KVM 測試一起執行。
- [x] 合計 `47 passed`。
- [x] 沒有啟動 guest、KVM、seccomp supervisor、namespace 或 Landlock sandbox。
- [x] 沒有呼叫硬體控制命令。
- [ ] 這些通過只代表現有純策略與路徑 helper 測試符合目前程式行為；其中部分測試仍明確把 `/dev`、`/sys` 視為 passthrough，不能解讀成硬體安全已通過。
- [ ] L5 device boundary blocker 仍未修復；47 passed 不解除第 15 節的執行阻斷。

目前安全測試切片：Sensors fixture + KVM mock + L5 純策略/路徑 helper。完整 pytest suite 仍禁止在 A 級日常主機上盲目執行。

## 17. L5 hardware-safe Landlock profile 第一階段

已將 `L5Supervisor(landlock=True)` 的預設 policy 改為硬體安全基線：`/dev` 僅可列舉，僅 `/dev/null` 允許一般讀寫；`LANDLOCK_ACCESS_FS_IOCTL_DEV` 納入 handled rights，但不授予任何 device node。要求 Landlock ABI >= 5，不足或初始化失敗時沿用 fail-closed exit 125。

同時移除 `/tmp`、`/home`、`/root`、`/var`、`/run`、`/sys` 的廣泛讀寫授權；有 `sandbox_root` 時只授權該工作區。`/proc` 目前仍唯讀，尚有 host-state exposure，不能宣稱完整隔離。

驗證：`py_compile` 通過；純策略與 mock 測試 37 passed（含既有 boundary/exec/dirfd policy tests）。沒有執行 guest、KVM、namespace、Landlock kernel integration、裝置節點 open/ioctl 或硬體測試。這是第一階段程式碼防線，尚未完成 release qualification。

## 18. Guest inherited-FD mitigation (2026-12-05)

- [x] 在 child `exec` guest 前，關閉所有 >= 3 的繼承 FD；先關閉 seccomp listener 副本與控制 socket，再呼叫 Linux `close_range(2)`。
- [x] 舊核心回傳 `ENOSYS` / `EINVAL` 時，使用 `RLIMIT_NOFILE` 上限的 `os.closerange()` 相容路徑。
- [x] 非預期錯誤不繼續執行 guest，採 fail-closed。
- [x] 新增 `tests/l5/test_supervisor_fd_hygiene.py`；與 hardware-safe profile 測試合計 6 passed。
- [x] `py_compile`、`git diff --check` 通過。
- [ ] FD 測試目前是 mock/unit 層，不是實際 fork/exec/kernel integration；尚未驗證所有執行環境與標準 FD 0/1/2 的來源。
- [ ] 不代表 L5 硬體安全 release blocker 已解除；沒有執行 guest、裝置、KVM、namespace 或 Landlock 核心整合測試。

## 19. Namespace fail-closed and sandbox-root validation

- [x] `namespace=True` now requires an explicit `{ok: True}` result; exceptions and unsuccessful results terminate child startup with exit 125.
- [x] Namespace uid/gid map setup failure is fatal.
- [x] Private mount propagation failure is fatal.
- [x] Requested `/proc` mount failure is fatal; no implicit `/proc` directory creation.
- [x] `sandbox_root` now requires an absolute, existing directory with read/write/search access; the canonical real path is used.
- [x] Child no longer creates the host sandbox directory implicitly; `chdir` failure terminates startup.
- [x] Added pure/mock startup and namespace failure tests; combined targeted suite: 13 passed.
- [ ] Directory-FD/openat2-based race-resistant sandbox-root pinning is not implemented; external path replacement races remain to be assessed.
- [ ] Standard FDs 0/1/2 still inherit caller-provided objects and need an explicit IO capability policy.
- [ ] No real namespace, mount, Landlock kernel integration, guest, device or hardware operation was run. L5 hardware-safe release blocker remains active.

## 20. Explicit Hardware-Safe L5 profile

- [x] 新增 `profile="hardware_safe"`，並提供 CLI `run --profile hardware_safe`。
- [x] 硬體安全模式強制 Landlock + user/mount namespace；拒絕關閉或自訂覆蓋隔離設定。
- [x] 要求既存 sandbox root；CLI 不在此模式下自動建立目錄。
- [x] 標準 FD 只接受一般檔案、pipe、socket、`/dev/null`；拒絕其他字元／區塊裝置 FD。
- [x] Hardware-safe seccomp filter 對 ioctl、ptrace、mount、module loading、perf、bpf、userfaultfd、mknod/mknodat、io_uring_setup 回傳 EPERM。
- [x] Landlock ABI-v5 全部已知 filesystem rights 納入 handled mask；workspace 不獲 device-node creation 或 ioctl 權限。
- [x] `/dev` 僅可列舉，`/dev/null` 可讀寫；`/proc` 只有 namespace/private mount 成功後才可用。
- [x] 新增 profile/seccomp/stdio 測試；本輪指定測試 21 passed，`py_compile`、CLI help、`git diff --check` 通過。
- [ ] 尚未做真實 kernel integration；沒有執行 guest、namespace、mount、Landlock enforcement 或硬體操作。
- [ ] `legacy` profile 不受上述硬體安全保證涵蓋。
- [ ] Translator `/dev`、`/sys` passthrough 尚未在策略層移除；硬體安全模式由 Landlock/namespace/seccomp 聯合限制。
- [ ] 尚未完成 x86_64 平台強制檢查與 directory-FD race-resistant sandbox pinning。

### 20.1 Hardware-safe profile tightening

- [x] 標準 FD 政策收緊為僅允許 pipe/FIFO、`/dev/pts/*` PTY 與 `/dev/null`；拒絕一般檔案及 socket FD，避免把既有主機檔案／socket 能力傳給 guest。
- [x] Seccomp 檢查 `AUDIT_ARCH_X86_64`，拒絕非 x86_64 audit architecture 與 x32 syscall ABI；runtime 僅允許 Linux x86_64/amd64。
- [x] `close_range` 不可用時改為列舉 `/proc/self/fd` 並逐一關閉；列舉或非 EBADF close 失敗皆 fail closed。
- [x] FD fallback failure test 加入；本輪指定純/mock 測試 24 passed。
- [ ] 以上仍未經真實 seccomp/Landlock/namespace kernel integration 驗證。

### 20.2 Translator 路徑政策收斂

- [x] Translator 支援 `hardware_safe` profile。
- [x] 只允許 `/usr`、`/lib`、`/lib64`、`/bin`、`/sbin`、`/etc`、`/proc` 唯讀系統前綴及精確 `/dev/null` passthrough。
- [x] `/dev/kvm`、`/dev/dri`、其他 `/dev`、`/sys`、`/tmp`、`/home`、`/var`、`/run`、`/opt` 等路徑改為 sandbox remap。
- [x] 相對路徑在 Hardware-Safe 下也進入 sandbox policy；legacy 行為保留。
- [x] 路徑先正規化再比對系統前綴，避免 `/tmp/../dev/kvm` 取得 `/tmp` passthrough。
- [x] Seccomp 拒絕 `chdir`、`fchdir`、`pivot_root`、`chroot`、`unshare`、`setns`、`name_to_handle_at`、`open_by_handle_at`。
- [x] 本輪選定純/mock 測試 63 passed；`py_compile`、`git diff --check` 通過。
- [ ] Sandbox 仍以字串路徑操作，存在驗證與使用間的路徑替換競態；下一步必須固定 directory FD，並改為 beneath-only dirfd 相對操作。
- [ ] 尚未進行真實核心隔離或 guest 驗證。

### 20.3 Sandbox Root directory-FD 固定

- [x] Hardware-Safe 啟動時以 `openat2` 固定 workspace `O_PATH` directory FD，拒絕 symlink、magic-link 與 root escape。
- [x] 透過 FD 檢查 workspace 必須是目前使用者擁有、且不可 group/world writable 的目錄；拒絕 filesystem root 與共享／系統根目錄。
- [x] child 使用 `fchdir(sandbox_fd)`；Landlock workspace rule 直接使用同一個 pinned FD。
- [x] Translator 的 workspace open/stat/exec 使用相對 pinned FD 的 `openat2(RESOLVE_BENEATH|RESOLVE_NO_MAGICLINKS)`。
- [x] unlink/rmdir/rename/mkdir 改為先開啟安全 parent dirfd，再使用 `dir_fd` 操作；不再以絕對路徑字串操作 workspace。
- [x] Hardware-Safe 拒絕 chmod/chown 類 metadata mutation，以及尚未支援的非 AT_FDCWD 相對 dirfd 操作。
- [x] `/dev` 不再授予目錄列舉；只允許 `/dev/null`。`/proc` 不再整體唯讀開放，只授予 `/proc/self`。
- [x] guest 環境變數清空後以最小 PATH/HOME/locale 重建，避免繼承 shell tokens。
- [x] Seccomp 擴大封鎖 host process signal/pidfd/process_vm、timestamp/xattr、I/O port、reboot/kexec/swap/quota 及新 mount API。
- [x] 本輪純/mock 測試 74 passed；`py_compile`、CLI help、`git diff --check` 通過。
- [ ] 尚未在 disposable VM 做真實核心整合驗證；openat2 policy 本身仍是 mock 測試。
- [ ] 尚未整合 cgroup CPU/RAM/IO 限額，guest 資源耗盡風險仍在。
- [ ] 尚未建立 PID namespace；目前依靠 Landlock `/proc/self` 與 seccomp 限制同 PID namespace 的 host process 觸及面。
- [ ] 非 AT_FDCWD dirfd 操作仍採保守拒絕，功能尚未完整。

### 20.4 openat2 起點修正

- [x] 修正 `RESOLVE_BENEATH` 的起點：先開啟 `/` 的暫時 `O_PATH` FD，再以該 FD 解析 canonical workspace 相對路徑，避免誤以 Supervisor cwd 為基準。
- [x] 測試確認 openat2 收到的 dirfd 指向 `/`，且使用 `NO_MAGICLINKS|NO_SYMLINKS|BENEATH`。

### 20.5 Workspace mount-crossing guard

- [x] Translator `openat2` 增加 `RESOLVE_NO_XDEV`，禁止穿越 workspace 內的 bind mount／其他掛載點。
- [x] Hardware-Safe seccomp 封鎖 guest 直接呼叫 `openat2`（437），避免繞過 Supervisor 的路徑解析政策；Supervisor parent 自身的 openat2 不受 guest filter 影響。

### 20.6 Network surface reduction

- [x] Hardware-Safe seccomp 封鎖 socket/socketpair 建立及 connect/bind/listen/accept/sendto/recvfrom/recvmsg 等網路操作。
- [x] `sendmsg` 保留給 child 在 exec 前透過預先建立的私有 control socket 傳遞 seccomp listener FD；socket 建立被封鎖、繼承 socket stdio 被拒絕，control socket 在 exec 前關閉。


## 21. Graph-Native Application Architecture（Phase 6，2026-12-05）

目標：應用的權威表示從目錄階層轉為節點與 typed edges；目錄僅保留為
legacy compatibility projection。第一個實作切片是純軟體圖解析器與工程計算器，
不接觸核心隔離、真實 guest、裝置或硬體。

- [x] 新增 `runtime/graph.py`：NodeKind、GraphNode、GraphEdge、Relation、
  ApplicationGraph、ExecutionPlan、GraphRuntime、NodeHandle。
- [x] 節點身份包含 kind/name/version/content hash/ABI/trust；metadata 參與 descriptor
  digest。若未提供 artifact digest，目前產生的是 descriptor placeholder。
- [x] Typed edges：requires、uses、calls、loads、provides、owns、grants、
  version_of。
- [x] Resolver 對 requires/uses/calls 建立初始硬依賴閉包；loads 記錄為
  deferred frontier，於首次命中時展開；檢查缺失節點、循環、版本衝突與 exact constraint。
- [x] 產生 deterministic plan hash（包含節點 metadata）與固定節點索引；執行時透過 NodeHandle
  直接命中節點，不依賴資料夾路徑。
- [x] 新增 `examples/engineering_calculator/`，將 SI 單位與工程公式拆成
  獨立 graph nodes；含 F=ma、p=F/A、V=IR、P=VI、單位換算。
- [x] 新增純軟體測試：`tests/test_graph_runtime.py`、
  `tests/test_engineering_calculator.py`。
- [x] 初始 active closure 不含 loads 目標；後續 21.4/21.5 完成 deferred expansion
  與首次使用載入。此處早期狀態已由後續記錄更新。
- [ ] 尚未整合 CAS、manifest、trust verification、Mainspace Handle/Rights、
  object manager、lifecycle 或 legacy filesystem projection。
- [ ] 尚未提供 graph persistence、atomic publication、snapshot/rollback、
  reference counting/GC、ABI range solver 或 runtime dynamic dependency discovery。
- [ ] Python GraphRuntime 是架構原型，不是安全邊界；不得將其 NodeHandle
  視為可隔離惡意程式碼的核心 capability。
- [ ] 工程計算器僅為功能/架構驗證，不是認證工程軟體；尚無誤差傳播、
  公差分析、材料資料、規範表與完整量綱代數。

本階段的驗證只能執行指定純軟體測試及 Python demo；不得執行 L5 guest、
KVM、namespace、mount、Landlock 核心整合、裝置節點或硬體測試。


### 21.1 Phase 6.1–6.4 驗證記錄

- [x] `python3 -m py_compile runtime/graph.py examples/engineering_calculator/*.py tests/test_graph_runtime.py tests/test_engineering_calculator.py` 通過。
- [x] `python3 -m pytest -q tests/test_graph_runtime.py tests/test_engineering_calculator.py`：**13 passed**（含 trust metadata identity/plan pinning、計算來源記錄與 CLI provenance 測試）。
- [x] 計算器 demo 正常啟動，Execution Plan 含 8 個節點；entry 回報 ready。
- [x] CLI 子命令 force/pressure/voltage/power/convert 可呼叫 graph node，輸出 formula node ID、version、content hash 與 plan hash。
- [x] 實際計算結果：12 kg × 9.81 m/s² = 117.72 N；117.72 N / 0.01 m² = 11772 Pa；12 V × 2 A = 24 W；2500 mm = 2.5 m。
- [x] 負向測試涵蓋缺失節點、循環依賴、版本衝突、plan 外節點、無 call 權限、偽造 handle、跨量綱轉換與無效面積。
- [x] `git diff --check` 通過。
- [x] 以上只執行純 Python 編譯、pytest 指定測試及 calculator demo；未執行完整 pytest suite、L5 guest、KVM、namespace、mount、Landlock 核心整合、裝置或硬體操作。


### 21.2 Phase 6.3–6.4 增量：CAS Lazy Loading 與共享節點

- [x] GraphRuntime 新增 bind_lazy：第一次呼叫時才從 CAS 取 artifact，
  驗證 SHA-256 與 Execution Plan 固定的 content_hash，再呼叫受控 factory。
- [x] 同一節點重複呼叫只載入一次；RLock 保護並行首次呼叫，避免重複載入。
- [x] 缺失 CAS artifact、內容 Hash 不符時 fail closed；Hash 不符不會呼叫 factory。
- [x] 工程計算器的 units/formula 節點改為 CAS-backed lazy binding；啟動時不載入
  公式實作，首次使用才綁定。
- [x] 兩個 Application roots 共用同一 Library node 的測試。
- [x] 新版 graph 指向新 Library version，舊 ExecutionPlan 與舊 Runtime 仍固定
  使用 v1；新 Plan 只包含 v2。
- [x] 當時 Resolver 仍將所有宣告的 loads edges 放進 Plan；此限制已由 21.4
  Deferred Graph Expansion 階段取代。
- [x] 計算器 CAS payload 是 Python source descriptor；factory 對照已 import
  的函式，沒有從 CAS 執行任意程式碼。這不是通用 binary/module loader。


### 21.3 Phase 6 增量驗證

- [x] `python3 -m py_compile runtime/graph.py examples/engineering_calculator/*.py tests/test_graph_runtime.py tests/test_engineering_calculator.py` 通過。
- [x] `python3 -m pytest -q tests/test_graph_runtime.py tests/test_engineering_calculator.py tests/test_cas.py`：**34 passed**（本輪擴充後）。
- [x] CLI demo、`force 12 9.81`、`convert 2500 mm m` 實際執行通過。
- [x] 新增並行首次載入測試：8 個執行緒呼叫同一 lazy node，factory 僅執行一次。
- [x] 新增 metadata pinning 測試：相同 artifact hash 但不同節點 metadata，Execution Plan Hash 必須不同。
- [x] `git diff --check` 通過；純軟體來源掃描未發現裝置、mount、ioctl、subprocess 或 exec 呼叫。
- [x] 未執行完整測試套件、L5 guest、KVM、namespace、mount、Landlock 核心整合或任何硬體操作。


### 21.4 Phase 6 增量：Deferred Graph Expansion

- [x] Resolver 將 `requires/uses/calls` 作為初始硬依賴閉包；`loads` 不再展開，
  只記錄為 deferred dependency frontier。
- [x] 初始 Execution Plan 仍將 deferred target 的 node ID、content hash、version、
  ABI、trust、metadata 納入 plan hash，避免延遲展開期間目標身份被替換。
- [x] 第一次呼叫 deferred node Handle 時，Runtime 才依凍結 graph snapshot
  展開該節點的硬依賴子圖。
- [x] 展開時檢查 deferred ancestry，拒絕跨越 lazy boundary 的循環依賴。
- [x] 展開時檢查與既有 active plan 的 logical node/version 衝突。
- [x] 展開後的巢狀 `loads` 關係繼續保持 deferred；Runtime 暴露後才允許註冊 loader。
- [x] 工程計算器的公式與 SI 單位改成 deferred loads；初始 active plan 僅包含
  application、entry、runtime 三個節點。首次公式呼叫只展開所需公式與硬依賴。
- [ ] 尚未支援遠端子圖取得、圖資料庫持久化、動態版本協商或跨進程 Handle。
- [ ] Plan 目前保留完整凍結 registry snapshot 作為 lazy resolver backing，
  active closure 雖然按需展開，但 metadata 記憶體仍為 O(total graph size)。


### 21.5 Phase 6.4 Deferred Expansion 驗證

- [x] `python3 -m py_compile runtime/graph.py examples/engineering_calculator/*.py tests/test_graph_runtime.py tests/test_engineering_calculator.py` 通過。
- [x] `python3 -m pytest -q tests/test_graph_runtime.py tests/test_engineering_calculator.py tests/test_cas.py`：**34 passed**。
- [x] Calculator demo 初始 plan 顯示 `nodes=3`；公式與單位節點在首次需求時才展開。
- [x] 回歸測試確認首次計算只展開指定公式及其硬依賴，其他公式保持 deferred；active plan hash 在展開後改變、重複呼叫不再改變。
- [x] CLI `force 12 9.81` 回傳 117.72 N，並輸出 expansion-aware plan hash。
- [x] `git diff --check` 通過。
- [x] 未執行完整測試套件、L5 guest、KVM、namespace、mount、Landlock 核心整合或任何硬體操作。


### 21.6 Phase 6.7：共享 Registry Snapshot

- [x] ApplicationGraph 增加 revision；只有實際新增節點／關係才遞增。
- [x] 同一 revision 的 resolve() 共用同一份不可變 GraphSnapshot，不再每個
  ExecutionPlan 複製整份 node map / edge list。
- [x] Snapshot 預先建立 outgoing-edge index；解析與延遲展開直接查鄰接索引，
  Plan hash 只處理活動節點來源的相關邊，不再每次掃描整張 edge list。
- [x] Registry mutation 發布新 snapshot；舊 Plan 持有舊 snapshot，延遲展開不會
  混入後來新增的節點或邊。
- [x] 聚焦測試新增 snapshot sharing、mapping immutability、revision reuse、
  mutation publication 與 old-plan snapshot isolation。
- [ ] Snapshot 仍保存該 revision 的完整 in-memory graph；尚未做到磁碟分區、
  遠端索引、CAS metadata paging 或只載入局部 graph segment。

### Phase 6.9C / Multi-domain calculator safety note

- [x] CAS root pin/unpin is serialized cross-process with the exclusive coordination lock.
- [x] Root registry and CAS blob/manifest publication use unique temporary files, file fsync, atomic replace, and parent-directory fsync.
- [x] GraphRuntime close waits for in-flight node calls before releasing resources.
- [x] Multi-domain calculators were run as six bounded thread-pool tasks (three workers) inside one OS process; all completed.
- [x] Per-task monitor recorded lifecycle, duration, PID, plan hash, loaded nodes, and temporary CAS bytes.
- [ ] Do not run a multi-OS-process stress test on the daily-use host. Defer it to a disposable VM with hard CPU/RAM/process/time limits.
- [ ] No L5 guest, KVM, namespace, mount, Landlock kernel integration, device access, or hardware-impacting test was run in this phase.

### Phase 6.10 — Graph Application Supervisor (software-only)

- Added bounded in-process application lifecycle supervision; each instance
  owns a separate Runtime/Handle/lazy-load state while plans may reference the
  same immutable Library node.
- Added fail-isolated invocation, in-flight drain before close, idempotent stop,
  factory-failure recording, instance caps, and per-instance plan/load snapshots.
- Process RSS is reported only as a process-global observation, never as
  per-instance attribution. No OS process spawning or resource-control action.
- Validation is limited to pure Python tests. Multi-process/resource-limit
  experiments remain VM-only under the A-level host protection boundary.

### Phase 6.11 — Durable Application Registry (software-only)

- Persist application ID -> immutable CAS catalog hash, root node ID, and
  resolved Execution Plan hash. Reopen re-resolves the exact catalog and
  verifies plan identity rather than scanning/reconstructing the whole graph.
- Registry snapshots are CAS blobs selected by an atomically replaced pointer;
  advisory file locking serializes cooperating local writers.
- CAS GC understands registry roots and recursively retains referenced graph
  catalogs, metadata shards, and artifact hashes. Unregistering the last
  reference permits collection on the next GC.
- Supervisor can start a fresh Runtime from a registered catalog/plan through
  an explicit application factory. Live Runtime/handles are not serialized.
- Crash-before-pointer-switch may leave an extra pinned snapshot (safe leak).
  Distributed/multi-host locking and automatic orphan-pin reconciliation are
  not implemented. All tests remain pure software tests on disposable tmp_path
  data; no hardware, kernel integration, or OS process experiments.


### Phase 6.12 — Versioned Graph Applications (software-only)

- ApplicationRegistry v2 retains multiple immutable named versions per
  application and atomically switches an active-version pointer.
- Legacy registry v1 snapshots remain readable; first mutation publishes v2.
- Supervisor pins the exact selected version in each new instance. Existing
  instances remain on their original Plan after activation/rollback.
- CAS GC follows every retained version; Runtime leases preserve a removed
  version while an old instance is alive.
- Focused tests: 79 passed (registry, supervisor, graph store, CAS, graph
  runtime, engineering calculator). No full suite or L5/hardware tests.
- Unified-AI-Project Mainspace-native clean-room migration plan and ledger
  created. Original repository was only inspected read-only; no source code,
  checkpoint, model, memory, or runtime data was copied or executed.


### Unified AI Mainspace M1 — State Container Contract (software-only)

- Added applications/unified_ai/contracts.py as a clean-room package; no
  original Unified-AI-Project source or data was copied.
- Implemented immutable UnifiedAIState / StateDatum, revision-checked
  StateDelta, deterministic StateSnapshot hashing, and LearningEvent target
  types that distinguish model parameters from memory/retrieval/config writes.
- Unknown values remain absent; no default value is silently promoted to an
  observation. Package has no I/O, model loading, task/thread creation, device
  probing, or hardware calls.
- Focused validation: 89 passed across contracts and the existing graph/CAS/
  registry/supervisor/calculator suites. No full suite or hardware test.


### Presentation System — P0 Contracts (software-only)

- Added `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md` as an OS-level architecture
  covering display, window/workspace, scene/compositor, art/assets, theme/design
  system, animation, audio, input, accessibility and policy supervision.
- Existing DisplayBroker/InputRouter are documented as software skeletons;
  GuestWindowBridge is not treated as side-effect-free because it shells out to
  X11 utilities.
- Added `runtime/presentation.py` typed contracts for asset references, window
  geometry, theme tokens, semantic accessibility nodes, bounded animation,
  audio cues/policy and accessibility preferences.
- No real renderer, GPU, display device, audio device, microphone, subprocess,
  or original AI process was run. Next: CPU reference scene graph and Mock
  AudioSink only.

- Presentation graph vocabulary added to Graph NodeKind/Relation. A resolver
  parity defect was found and fixed: CASGraphCatalog.resolve_metadata now
  filters descriptive edges through RESOLUTION_RELATIONS, matching the
  in-memory resolver. Regression tests verify scene->theme/audio references do
  not pull those nodes into an executable plan.
- Combined focused validation after this change: 136 passed (presentation,
  graph runtime/store, registry/supervisor, CAS, Unified AI contracts,
  calculator, and existing display/input software tests).

### Presentation P1 — CPU Scene Plan and Mock Audio (software-only)

- Added `runtime/scene.py`: bounded SceneGraph -> deterministic DrawCommands,
  parent-relative bounds, inherited visibility/opacity, asset hash accounting,
  node/depth limits. It does not rasterize pixels.
- Added `runtime/audio.py`: AudioMixer + MockAudioSink with mute/master gain,
  bounded voices, priority preemption and non-compounding speech ducking.
- No display/audio device, GPU, microphone, X11 subprocess, or real playback was
  invoked by these new components.
- Combined focused validation: 148 passed, including existing display/input
  software suites. Full suite and all hardware integration remain deferred.

## 20. B0 一次性通用 Linux VM 核准例外（2026-12-05）

本節記錄一次已完成的特定核准，不改變 A 級日用主機保護原則，也不構成後續工作包的常設授權。

- [x] 使用者明確核准：一次性、隔離、無硬體 passthrough VM，僅供 W1.13-B0 的 WireHost Unix socket ownership/reconnect 與 Runtime lock ownership 驗收。
- [x] 使用 QEMU 8.2.2 + KVM CPU acceleration；generic qemu64 CPU、2 vCPU、2048 MiB RAM。
- [x] Guest 使用 RAM-only initramfs；無 guest disk/block device、無網路介面、無 host filesystem share、無 USB/PCI/VFIO/GPU/NVMe/SATA passthrough；display none，serial console only。
- [x] Host QEMU process 設定 CPU/記憶體/檔案/時間限制；Guest 的 /tmp 與 /dev/shm 使用有容量上限的 tmpfs。
- [x] Guest 執行 15 項 B0 測試，15 passed in 3.59s；Guest exit 0、QEMU exit 0，並確認 VM 關機且無 QEMU process 殘留。
- [x] 原始 console、VM profile、命令、資源限制與 SHA-256 已保存於 records/evidence/；驗收標準與完整決策見 records/W1_13_B0_DISPOSABLE_VM_ACCEPTANCE_STANDARD_2026-12-05.md、records/W1_13_B0_DISPOSABLE_VM_EXECUTION_2026-12-05.md。
- [x] 此 VM 是通用 Linux 測試 guest，不是 Mainspace L5/translated guest；沒有執行 Mainspace KVM API、namespace/unshare、mount mediation、Landlock/seccomp integration 或任何實體裝置操作。
- [ ] 本核准只適用 W1.13-B0，不延伸到 W1.13-B1、W2.6、W2.15、W5.9、W7 或任何其他 VM/kernel integration 工作包。後續每個 VM 工作都必須重新取得明確核准並建立自己的驗收標準。
- [ ] 這次測試不代表實體硬體驗證，不代表 L5 隔離安全，不代表 KVM/VFIO/裝置後端已實作。

這次 QEMU/KVM VM 使用主機 CPU virtualization acceleration 與有限主機 RAM/CPU 資源；它不是零主機資源消耗。批准的安全邊界是「無物理裝置 passthrough、無網路/共享目錄/guest disk、一次性 RAM-only guest、明確資源限制」，不是「完全不使用主機資源」。
