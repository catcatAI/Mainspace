# Mainspace（主空間作業系統）

**設計預覽版 · Design Preview · 0.1.0**

Mainspace 是一個還在工程驗證階段的作業系統架構與軟體原型專案。它探索如何以「主空間」統一管理物件、能力、應用程式、資源與生命週期，並把圖形呈現、音訊、輸入、儲存治理與 AI 應用放進同一套可檢查、可測試的架構。

這份 Repository 同時包含四種內容：

| 內容 | 位置 | 用途 |
|---|---|---|
| 設計文件 | [DESIGN.md](DESIGN.md)、[design/](design/README.md)、[docs/](docs/README.md) | 架構基線、不變式與子系統規格 |
| 工程計畫 | [plans/](plans/README.md) | 依依賴順序排列的工作包與驗收閘門 |
| 程式原型 | `runtime/`、`tests/` | 可執行的 runtime 與測試 |
| 本機 Demo | [ui/](ui/README.md) | 用瀏覽器操作的軟體 Demo，內含三個應用程式 |

目前版本的首要目的不是提供可安裝的桌面系統，而是驗證：**這套設計能否拆解成明確契約、能否逐步實作、能否在安全邊界內整合，以及已完成的部分是否有測試與紀錄支持。**

> **目前定位：設計預覽版（Design Preview）**
>
> 這是供架構審閱、工程研究與可實作性驗證的早期版本。它包含設計基線、子系統規格、執行程式原型、純軟體模型與測試；不代表完整作業系統已經存在，也不保證目前能作為日常桌面環境使用。

## 先看清楚：這是什麼、不是什麼

| 現在是 | 現在不是 |
|---|---|
| 可閱讀、可追蹤的架構設計與子系統規格 | 可安裝或可取代現有作業系統的映像檔 |
| 可執行的軟體原型，且有測試與紀錄 | 完整、穩定的 OS 核心 |
| 本機、離線的瀏覽器 Demo，內含三個應用程式 | 正式的桌面 Shell 或視窗合成器 |
| 逐步驗證中的子系統與工作包 | 日常可用的桌面環境 |
| 明確列出的安全與實驗邊界 | 已證明的硬體隔離或資料安全保證 |

## 快速開始：本機 Demo

Demo 是本機使用者空間的軟體，用瀏覽器開啟。**目前的 UI 是佔位形式**：它是一個臨時的呈現轉接層，用來操作底層 runtime，不是最終的 native Shell 或視窗合成器。版面、互動與實作都會再改。

需要 Python 3.11 以上。在 Repository 根目錄執行：

    PYTHONPATH=. python3 ui/server.py --root .runtime-state/demo --port 8765

再開啟 <http://127.0.0.1:8765/>。伺服器只綁定 127.0.0.1，會拒絕其他位址。

若要安裝到固定位置，使用安裝腳本（不改動系統 Python，不需要 venv）：

    scripts/install-demo.sh --prefix "$HOME/.mainspace"

腳本會建立 `mainspace-demo` 啟動器，資料放在 `$HOME/.mainspace-demo`。

### Demo 包含什麼

- **工程計算機**：Graph-native 的力學、壓力、電學、化學與單位換算公式，每筆結果都有節點與執行計畫來源。
- **文字編輯器**：UTF-8 純文字的建立、開啟、儲存與字數統計。
- **檔案管理員**：在共用的 Demo 工作區內瀏覽、讀取、建立、寫入、改名與刪除。
- 兩個應用共用同一個工作區，但各自只拿到自己的能力介面，拿不到工作區擁有者、主機路徑或目錄 FD。
- 首次使用需要本機註冊或登入；登出後回到鎖定的公開外殼。
- 整個介面可在繁體中文與英文之間切換。
- 自動檢查點預設 30 分鐘；重要寫入會立即產生檢查點。啟動時比對工作區內容，發現變更只回報，不自動回滾。
- 程式被 SIGKILL 終止後，runtime 鎖由核心釋放，重新啟動不需要人工刪檔。實體停電與檔案系統層 power-fail 尚未測試。
- UI 來自 `ui-package/` 的資源套件，啟動時檢查 manifest 與 sha256；套件驗證失敗時自動回退到 Repository 內的 `ui/index.html`。

### Demo 的邊界

- 三個應用都在同一個程序內、以目前系統使用者身分執行。能力介面是 Mainspace 的 API 邊界，不是對抗惡意程式的 OS 沙箱。
- 只載入第一方白名單套件。沒有任意 shell、任意主機路徑、上傳即執行、LAN 監聽或遠端管理。
- 沒有雲端依賴，也沒有顯示、音訊或儲存硬體後端。
- Demo A 已在目前來源上完成 bounded 驗收，可用 `scripts/acceptance-demo-a.sh` 重跑；Demo B 與 Demo C 尚未驗收。
- 完整說明與限制見 [ui/README.md](ui/README.md)。

## 專案想解決什麼

- **統一的語意與物件管理**：以物件、Handle、能力與生命週期作為系統服務的共同基礎。
- **Graph-native 應用模型**：讓應用程式、執行單元、函式庫、資料與能力以節點及關係描述；解析後固定執行計畫，減少對傳統巢狀路徑結構的依賴。
- **系統級資源治理**：由系統理解資料與工作負載的語意，再決定放置、保留、回收與遷移；決策必須可追溯。
- **完整的 Presentation 子系統**：顯示、視窗、場景、合成、素材、美術、動畫、音訊、輸入與無障礙能力都是系統架構的一級部分，不是事後附加的裝飾。
- **明確的服務優先級**：OS critical path 優先；Presentation continuity 次之並保有最低自持資源；一般應用與背景工作最後。壓力下應保留 last-known-good 畫面，而不是讓普通應用拖垮系統呈現。
- **硬體安全邊界**：先以靜態審查、純函式與 mock 驗證設計。日用主機不作為核心隔離、Guest、驅動或實體裝置實驗平台。
- **Unified AI 的乾淨重建**：以原專案作為研究參考，在 Mainspace 中建立有明確契約的版本，不直接搬入未審查的舊實作。

## 目前做到哪裡

下表區分「已有軟體原型」與「完整系統能力」，避免把模型或 mock 測試誤認為已完成的 OS 功能。

| 子系統 | 目前狀態 | 尚未代表的能力 |
|---|---|---|
| Mainspace 核心與既有 Runtime | 有既有程式、物件/Handle/Policy/生命週期修正及回歸測試 | 尚非完整、穩定的 OS 核心 |
| Graph-native Application | Graph、CAS、ExecutionPlan、Registry、版本固定與 in-process Supervisor 原型 | 尚無通用二進位載入器、OS process isolation 或完整應用生態 |
| Presentation | 資源優先權、顯示自持模型、場景契約、決策重播、素材描述及 CPU 幾何光柵化原型 | 尚無完整 Compositor、Window Manager、桌面 Shell、實際 GPU/DRM/顯示與音訊後端 |
| Storage Fabric | 虛擬儲存架構規格與現有元件靜態盤點 | 尚無多實體裝置配置、資料遷移或硬體管理整合 |
| FS capability boundary | 純記憶體 MockFsBackend 與能力/描述物件原型 | 尚未接入完整 FsService；不是 Linux 核心路徑安全驗證 |
| 本機 Demo（UI 為佔位形式） | 登入、三個應用程式、共用工作區、檢查點與崩潰後重啟都在本機運作；Demo A bounded 驗收 | 尚無正式 Shell/Compositor；Demo B/C 未驗收；無硬體後端 |
| Unified AI | Mainspace 遷移策略、契約起點與遷移帳本 | 尚無完整 SNN、學習、記憶與端到端自主運行系統 |
| 硬體隔離與資源限制 | 有設計、靜態審查與部分 mock 邊界 | 尚未完成真實 kernel isolation、PID namespace、cgroup 硬限制或獨立 VM 驗證 |

詳細的最新狀態與測試範圍以 [PROJECT_STATUS.md](PROJECT_STATUS.md) 及各工作包紀錄為準。

## 架構與工程文件

README 只負責介紹與導覽；詳細內容由各自的權威文件維護。

| 想了解 | 從這裡開始 |
|---|---|
| 專案最新狀態、已完成與缺口 | [PROJECT_STATUS.md](PROJECT_STATUS.md) |
| 原始整體架構與設計不變式 | [DESIGN.md](DESIGN.md)、[design/README.md](design/README.md) |
| 已選定的子系統規格 | [docs/README.md](docs/README.md) |
| 外部 AI、產品與 Mainspace 交互／應用設計參考總目錄 | [MAINSPACE_REFERENCE_CATALOG.md](docs/MAINSPACE_REFERENCE_CATALOG.md) |
| 工程主線、依賴與階段閘門 | [plans/README.md](plans/README.md) |
| 原始碼觀察、稽核與缺口證據 | [research/README.md](research/README.md) |
| 已完成變更、測試與事故紀錄 | [records/README.md](records/README.md) |
| Graph-native 應用架構 | [Graph Native Application](docs/GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md) |
| Presentation 系統 | [Presentation System](docs/PRESENTATION_SYSTEM_ARCHITECTURE.md) |
| OS / Presentation / App 資源優先級 | [Resource Priority and Presentation Continuity](docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md) |
| Storage Fabric | [Storage Fabric Architecture](docs/MAINSPACE_STORAGE_FABRIC_ARCHITECTURE.md) |
| Unified AI Mainspace 遷移 | [Migration Plan](plans/UNIFIED_AI_MAINSPACE_MIGRATION.md)、[Unified AI README](applications/unified_ai/README.md) |

## 工程成熟度標記

- **RESEARCH**：已觀察或分析，尚未成為正式規格。
- **SPECIFIED**：架構或契約已寫明，尚不代表已有實作。
- **IMPLEMENTED**：程式碼已存在。
- **TESTED**：指定範圍的測試已通過；必須同時標明測試範圍。
- **INTEGRATED**：已與指定的上游/下游元件整合。
- **VERIFIED**：在明確列出的環境與邊界內完成驗證；不得把 mock 驗證寫成核心或硬體驗證。

「有原型」不等於「可投入使用」；「測試通過」也不等於「安全性已被證明」。

## 安全與實驗邊界

- 日用主機只用於文件、靜態檢查、編譯，以及經界定的純軟體/mock 驗證。
- 不在日用主機執行真實 Guest/KVM、namespace/mount/Landlock 核心整合、裝置節點、ioctl、GPU/DRM、DMA、VFIO、韌體/驅動修改或實體磁碟實驗。
- 真實核心隔離與裝置行為若要驗證，必須另行審查，並使用獨立、可丟棄、具資源上限且不直通實體硬體的測試環境。
- mock、純記憶體模型與靜態審查只能支持其實際涵蓋的結論。

相關規範見 [Host-safe Development Plan](plans/HOST_SAFE_DEVELOPMENT_PLAN_2026-12-05.md) 與 [Hardware Access Inventory](research/HARDWARE_ACCESS_INVENTORY.md)。

## 版本說明

### 0.1.0 — Design Preview

此版本建立公開閱讀入口，並以目前 Repository 中可追溯的設計與程式為基礎，呈現 Mainspace 的早期工程狀態。

- 保留原始 Mainspace 設計基線與不變式卷冊。
- 建立 Graph-native Application、Presentation、Storage Fabric 等新子系統架構與工作計畫。
- 形成可獨立測試的軟體原型，包括 Graph/CAS/Registry、資源優先權與決策管線、Presentation Supervisor、CPU 幾何光柵化及純記憶體 FS backend。
- 提供可操作的本機 Demo：瀏覽器 UI（目前為佔位形式）、三個內建應用程式、本機帳號、共用工作區、檢查點與崩潰恢復。
- 建立研究、計畫、規格與實作紀錄分離的文件治理方式。
- 明確揭露尚未完成的核心隔離、實體顯示/音訊、儲存裝置整合與 Unified AI 能力。

這個版本的驗收目標是**驗證設計與工程路徑是否可實做**，而不是宣告功能完整或進入穩定版。

### 後續版本方向

- **Design Preview 後續迭代**：補足契約、可測試原型、跨模組整合與風險審查。
- **Prototype / Integration**：在明確隔離環境中驗證更多端到端流程；此階段仍不等於日常可用。
- **Alpha**：具備可重現的整合建置與受控執行環境，並公開已知限制。
- **Beta / Release**：需另訂穩定性、安全、相容性、升級/復原與使用者體驗門檻；目前不預設日期。

## 目前不提供

- 可直接安裝或取代現有作業系統的映像檔。
- 可供日常使用的完整桌面環境。
- 正式的 native Shell、視窗管理員或視窗合成器；Demo 的瀏覽器 UI 只是臨時轉接層。
- 對真實硬體隔離、顯示穩定性或資料安全的全面保證。
- 已完成的 Unified AI 自主生命週期與學習系統。

## 公開發布準備度

公開前稽核紀錄見 [PUBLIC_RELEASE_AUDIT_2026-12-05.md](records/PUBLIC_RELEASE_AUDIT_2026-12-05.md)。Git 歷史中的已知本機絕對路徑已從目前遠端 master 的可達歷史清除；Repository 仍為 Private，完整第三方來源審查、工作目錄整合驗收與最終發布審核尚未完成。

## 授權與公開貢獻

本專案原創程式碼與文件採用 Apache License 2.0，完整條款見 [LICENSE](LICENSE)。除非個別檔案或目錄另有明確聲明，該授權不代表第三方元件、外部引用、商標、專利以外的素材、字型、圖像、音效或未來資產自動取得相同授權；其來源與再散布權利仍須逐項確認。

目前也尚未建立正式的貢獻流程；若要提交修改，請先以 Issue 或討論確認工作範圍、契約與安全邊界。任何涉及核心、硬體、儲存裝置或實際顯示/音訊後端的變更，都必須先完成風險審查。

---

**Mainspace 的目標不是把一堆功能堆在一起，而是建立一套能說明自己如何管理狀態、能力、資源與呈現，並且能逐步被工程驗證的系統。**
