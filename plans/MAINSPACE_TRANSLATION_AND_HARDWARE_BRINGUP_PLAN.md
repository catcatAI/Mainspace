# Mainspace 轉譯與硬體 Bring-up 計畫


> **計畫治理：** 本文件是專項技術計畫；全專案排序、依賴裁決與唯一 NEXT 以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。本文件不得自行改變跨子系統執行順序。

**文件角色：** 長期核心工程子計畫；定義相容轉譯、裝置後端與受控硬體驗證的依賴及安全閘門。  
**狀態：** SPECIFIED / PLANNED；本文件建立不代表已有轉譯引擎、驅動或硬體驗證。  
**基準日期：** 2026-12-05  
**上位文件：** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`、`design/07-adapter.md`、`design/13-roadmap.md`


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-HW-001；R-GOV-001；R-APP-001（條件式：application packaging）**。
- **階段對應：** T0–T5 依各 ABI/driver/device dossier；T6/T7 必須先完成硬體來源與安全核准；Graph application 只在 compatibility corpus/packaging 觸發時參考。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## 1. 工程定位

轉譯與硬體 Bring-up 是 Mainspace 從軟體架構原型走向可管理真實機器的重要長期工程，但不是單一「轉碼器」工作包。

必須區分：

1. **API／ABI 語意適配（HLE）**：把客體 API 投影到 Mainspace 服務契約。
2. **系統呼叫轉譯**：把客體 syscall、參數、錯誤與生命週期映射到 Mainspace Gate／服務。
3. **指令集二進位翻譯（DBT）**：在 ISA 不同時翻譯指令執行、例外、原子操作與記憶體模型。
4. **裝置 API／命令流適配**：轉換 GPU、音訊、輸入、儲存等上層命令語意。
5. **裝置後端與驅動整合**：把已授權、已驗證的裝置操作送到具體硬體。
6. **硬體 Bring-up**：在明確核准的隔離實驗設備上驗證啟動、資源管理、故障復原與裝置生命週期。

前四項可能完全在使用者態或模擬環境中進行；它們不自動取得硬體權限。第五項才接近實體裝置操作，第六項才是受控實機驗證。不得把「轉譯成功」等同「驅動可用」或「OS 已能管理硬體」。

## 2. 核心不變式

- **OS 優先**：核心生命週期、故障處理與資源保護優先於 Presentation；Presentation 保留最低自持能力；一般應用最後。
- **權限分離**：Translator 不持有任意 device node、MMIO、PIO、DMA、firmware 或 raw storage 權限。
- **語意單一來源**：適配層只轉換表示、參數與控制流；Mainspace service / contract 才定義系統語意。
- **明確能力**：每一個裝置操作必須由 capability、device policy、resource budget 與版本化 contract 授權。
- **失敗封閉**：未知命令、未知 ioctl、未知 feature、超界參數與不支援的同步語意必須拒絕或明確降級，不得假裝成功。
- **可替換與可回退**：每個 translator/backend 可獨立停用、替換；快取可丟棄，原始映像不可被翻譯流程破壞。
- **可追溯**：記錄來源 ABI/ISA、translator/backend 版本、輸入雜湊、能力授權、決策與錯誤。
- **硬體隔離**：開發主機不得作為硬體實驗台；所有實體硬體測試都需要獨立設備、核准紀錄與可恢復方案。

## 3. 分階段路線

### T0 — 現況盤點與相容目標選定

**狀態：RESEARCH COMPLETE（限定範圍靜態盤點）。** 已檢視 Gate/Mainspace、L5 Translator、Wine wrapper、Decomposer、L4/KVM、Graph Runtime、Presentation/Audio/Input 與 Storage Fabric。發現目前 L5 是有限 syscall mediation/path policy 原型，不是完整 syscall→Gate；Decomposer 尚非 DBT；Wine wrapper 會啟動宿主程序；L4 含直接 KVM open/ioctl 路徑；Presentation/Audio/Input/Storage 主要仍是軟體模型。詳見 [T0 靜態盤點](../research/MAINSPACE_TRANSLATION_AND_HARDWARE_T0_AUDIT_2026-12-05.md)。本輪只讀靜態盤點，未執行 runtime、guest、測試或硬體操作。

產出：
- 盤點目前 adapter、Gate、Graph Runtime、Registry、Supervisor、Presentation、Storage Fabric 的實際契約與缺口。
- 為每種目標建立 support matrix：來源平台/ABI/ISA/API 版本、目標服務、必要能力、未知項。
- 先選一條最小縱向路徑，不宣稱「全面相容」。

驗收：
- 每個支援宣稱都有來源、版本、測試與明確限制。
- 區分已觀察、已規格化、已實作、已測試、已整合、已驗證。
- 不執行客體二進位、不觸碰核心或裝置。

### T1 — 語意與 ABI 契約

**狀態：SPECIFIED（T1-A Draft 0.1 已建立）；待審查與純資料契約實作。**

產出：
- 版本化 ABI/persona、資料布局、呼叫約定、錯誤模型、時間與同步語意。
- Handle/FD/HANDLE、buffer、shared memory、thread、signal/exception 的生命週期映射。
- syscall/API 對照表以資料描述，包含支援狀態、能力需求、限制與拒絕原因。

驗收：
- 正向、負向、邊界、錯誤映射與版本相容測試。
- 未支援項目在載入或呼叫邊界明確失敗。
- 不使用真實 syscall interception；只做純函式與 in-memory fake。

### T2 — HLE 與 syscall translator 軟體原型

**狀態：待執行；依賴 T1。**

產出：
- HLE 模組載入與匯出解析。
- syscall decoder、argument validator、translation table、Gate adapter。
- 有界 trace、miss telemetry、capability denial 與 deterministic replay。
- buffer copy-in/copy-out 的大小、方向、生命週期與錯誤契約。

驗收：
- 使用合成呼叫與純記憶體服務 fake 驗證語意。
- 未知 syscall/API、非法 flag、指標範圍錯誤、超限 buffer 全部 fail-closed。
- translator 不可自行實作 FS、Memory、Scheduler 等主空間語意。
- 不在日用主機執行 seccomp unotify、ptrace、namespace 或 Mainspace/translated guest；通用 Linux 測試 VM 仍須逐次明確核准且不得有裝置 passthrough。

### T3 — 跨 ISA 二進位翻譯整合

**狀態：待執行；依賴 T1/T2 與成熟外部引擎評估。**

原則：
- 優先整合成熟 DBT（例如 FEX、QEMU TCG 等），不自行開發通用 DBT。
- Mainspace 負責載入政策、快取身份、資源上限、例外回導、簽章/來源追溯與回退。
- 不把 LLVM 當作完整 DBT 執行引擎；它是編譯器/最佳化工具鏈的一部分。
- 快取鍵至少綁定輸入雜湊、來源/目標 ISA、引擎版本、feature flags、persona 與安全政策版本。
- 翻譯結果視為可丟棄衍生物，不得覆寫原始二進位。

驗收：
- ISA 指令/例外/浮點/向量/原子操作符合引擎支援矩陣。
- x86 TSO → ARM 弱序等跨架構行為以 litmus/conformance suite 驗證。
- JIT/AOT 記憶體權限、W^X、程式碼簽章與快取污染防護有明確策略。
- 先使用測試 fixture 與模擬器；任何真實 guest/VM 另過安全審查。

### T4 — 裝置 API 與命令流適配

**狀態：待執行；依賴 Presentation、Audio、Input、Storage 與 Resource contracts。**

**外部技術依據：** T4 各領域 adapter/schema 設計前，應消費 `plans/MAINSPACE_HARDWARE_DRIVER_RESEARCH_PLAN.md` 對應批次的官方規格、上游 driver/source、firmware、build/runtime dependency 與版本化 evidence dossier。該研究可提早進行，但不等於 build、load、run driver 或硬體驗證；R1 Input 排在 W4.13-A1 契約定稿後、W4.13-A3 adapter scope 前。

分別建立：
- GPU：API feature negotiation、command validation、resource lifetime、fence/synchronization、surface handoff。
- Audio：format/rate/channel、buffer queue、clock、latency budget、device-loss recovery。
- Input：event normalization、timestamp、focus/capture policy、hotplug。
- Storage：block/object semantics、flush/barrier、atomicity、error propagation、device failure domains。

驗收：
- 先對 fake backend 做 deterministic replay、fuzz/property tests 與 resource-limit tests。
- 命令流驗證器與 backend 分離；無效命令不得抵達裝置後端。
- 不支援功能須可查詢、可解釋、可回退。
- 不在日用主機接觸 GPU/DRM、音訊裝置、block device 或實際 ioctl。

### T5 — Device Backend 契約與虛擬裝置整合

**狀態：待執行；依賴 T4 與 G0 安全能力。**

產出：
- Device Broker/Manager、裝置枚舉資料模型、capability grant/revoke、resource reservation。
- Backend interface：initialize、negotiate、submit、fence/wait、cancel、reset、quiesce、shutdown。
- device-loss、timeout、partial completion、hot-unplug、reset 的明確狀態機。
- 優先以 virtio、software renderer、loopback audio、synthetic block device 等虛擬/模擬後端驗證。

驗收：
- 所有 backend 呼叫有資源上限、逾時、取消與關閉路徑。
- backend 崩潰不使 OS core 或 Presentation 狀態失去自持。
- 無 passthrough、無 raw hardware access；VM 只在獨立核准後執行。

### T6 — 隔離實驗設備 Hardware Bring-up

**狀態：未核准、未開始；不得由本計畫自動啟動。**

前置閘門：
- 專用且可丟棄/可重刷的實驗設備，不是日用主機。
- 獨立核准具體設備、操作範圍、風險、電源/散熱/韌體復原方式。
- 可恢復 boot media、已驗證備份、serial/console recovery、硬體故障處置程序。
- 明確限定裝置類別與最小權限；初期不做 DMA、VFIO passthrough、任意 firmware flashing、破壞性 storage 操作。
- 先完成虛擬裝置與 backend contract 驗收。

驗收：
- 分裝置記錄枚舉、初始化、能力協商、資源分配、正常關閉、錯誤與 reset。
- 驗證 OS critical path 優先權、Presentation continuity 最低預算與 App 降級策略。
- 每一項結果都標示設備型號/韌體/driver/backend 版本、測試條件與可重現證據。
- 未通過復原測試不得擴大操作範圍。

### T7 — Early OS Lifecycle Gate

**狀態：遠期里程碑，不是當前版本宣稱。**

只有在以下條件同時成立，才可稱為進入 early OS 階段：
- 可在指定且受控的實體設備獨立啟動。
- OS 能管理至少一組必要裝置生命週期，而不只是由宿主 Linux 代辦。
- 核心服務、資源管理、Storage、Presentation、Input、Audio 有可追溯的端到端路徑。
- 驅動/後端失效可被隔離、復原或安全降級。
- 安全啟動、更新/回退、資料完整性與故障復原有明確驗收。
- 實體硬體測試範圍、限制與支援矩陣公開。

「能跑一個 translator」、「能啟動一個 VM」、「能在 Linux 上畫出畫面」都不足以單獨構成 early OS。

## 4. 硬體安全分級與禁止事項

### 日用開發主機（目前 A 級）

允許：靜態分析、文件、編譯、純函式測試、純記憶體 fake/mock、synthetic/replay、唯讀觀察既有資料。

禁止：Mainspace/translated guest、Mainspace KVM API/核心整合、namespace/mount/Landlock/seccomp kernel integration、device node/ioctl、GPU/DRM/audio/display backend、DMA、VFIO、firmware/driver 修改、實體磁碟寫入、任何可能改變硬體狀態的測試。通用 Linux VM 僅能作為隔離測試工具，且每次須另行明確核准；B0 的一次性核准不延伸到本計畫其他工作包。

### 未來獨立 VM

VM 不是零風險。必須獨立核准，使用一次性映像、CPU/RAM/IO/process/time 限制、無硬體 passthrough；不能將 VM 結果冒充實體硬體驗證。

### 未來專用實驗設備

僅能在 T6 閘門逐項核准後使用。不得把「使用者說繼續」解讀為已授權實際硬體操作。

## 5. 依賴與工作包排序

`G0 安全治理 → G1 Gate/契約 → G2 Graph/Registry/Supervisor` 是底層依賴；Presentation、Audio、Input、Storage contracts 亦是裝置適配依賴。工作包排序：

1. T0 現況盤點與支援矩陣。
2. T1 ABI/語意契約。
3. T2 HLE/syscall 純軟體原型。
4. T3 DBT 外部引擎評估與隔離整合。
5. T4 GPU/Audio/Input/Storage 命令契約與 fake backend。
6. T5 Device Backend + 虛擬裝置。
7. T6 獨立實驗設備 Bring-up（另行核准）。
8. T7 Early OS Lifecycle Gate。

T3 與 T4 可在契約成熟後平行研究，但不得讓任何一方越權操作硬體。

## 6. 成熟度標籤

| 標籤 | 意義 |
|---|---|
| RESEARCH | 已盤點來源/技術，尚未形成規格 |
| SPECIFIED | 契約、邊界與驗收條件已寫明 |
| IMPLEMENTED | 已有程式實作 |
| TESTED | 在明確測試範圍內通過 |
| INTEGRATED | 已與目標子系統整合 |
| VERIFIED | 在宣稱的真實環境完成驗證 |

任何測試報告必須寫出環境與測試邊界。mock/fake 測試只支持軟體行為，不支持 kernel isolation 或硬體可靠性宣稱。

## 7. 目前狀態與下一步

截至 2026-12-05：
- `design/07-adapter.md` 已有 HLE、syscall、二進位翻譯、L4 與 decomposer 的架構構想。
- 現有 `runtime/l5/translator.py` 是有限 Linux syscall mediation/path policy 原型，包含 libc/process_vm/seccomp 等真實 OS 邊界；不是完整 syscall→Gate translator，不得在日用主機執行或測試。
- `runtime/decomposer.py` 是反組譯/函式分析與 trap 插入原型，尚非可執行 DBT。
- `runtime/wine.py` 可啟動宿主 Wine 子程序；`runtime/l4.py` 含直接 KVM open/ioctl 路徑；兩者都不在本輪執行範圍。
- 尚無成熟 DBT 整合、GPU command translator、Audio/Input/Storage device translator 或正式 Device Backend。
- 尚未完成 kernel integration、VM 驗證或實體硬體 Bring-up。

**下一個實際工作包是 T1-A：Guest/Host ABI 與 Handle/Buffer Boundary Contract。**

- T1-A Guest/Host ABI 與 Handle/Buffer Boundary Contract 已建立 Draft 0.1：`docs/TRANSLATION_ABI_BOUNDARY_CONTRACT.md`。狀態為 SPECIFIED，尚未實作或凍結 runtime ABI；未決項目明列於文件第 10 節。
