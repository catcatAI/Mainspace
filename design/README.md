# Mainspace 原始設計基線

本目錄保存 Mainspace 原始架構設計卷冊。總綱入口為 [DESIGN.md](../DESIGN.md)。

這些文件是**設計基線**，不是目前程式實作的完整描述。若後續研究或工程實作發現原設計不可行、存在安全風險或需要改變，應先記錄差異與決策，再修訂設計；不可讓程式碼或研究筆記暗中改寫既有不變式。

## 卷冊索引

| 文件 | 主題 |
|---|---|
| [01-principles.md](01-principles.md) | 設計原則、不變式、判準與反模式 |
| [02-layers.md](02-layers.md) | 分層模型、邊界與接縫 |
| [03-mainspace.md](03-mainspace.md) | Mainspace 物件、Handle、策略與生命週期 |
| [04-resources.md](04-resources.md) | 資源自治、容量與健康語意 |
| [05-storage.md](05-storage.md) | 儲存、放置、分層、GC 與快照 |
| [06-memory.md](06-memory.md) | 記憶體、虛擬記憶體、zram 與 swap |
| [07-adapter.md](07-adapter.md) | 適配層、ABI、HLE 與二進位翻譯 |
| [08-kernel.md](08-kernel.md) | 宿主核心 mechanism 與使用邊界 |
| [09-contract.md](09-contract.md) | 回導契約與 API 邊界 |
| [10-security.md](10-security.md) | 威脅模型、隔離層級與安全規則 |
| [11-runtime.md](11-runtime.md) | Runtime、工作階段、顯示與排程 |
| [12-components.md](12-components.md) | 成熟元件選型、授權與自研邊界 |
| [13-roadmap.md](13-roadmap.md) | 原始設計路線與階段 |
| [14-observability.md](14-observability.md) | 診斷、事件與決策可觀測性 |
| [15-risks.md](15-risks.md) | 風險、未解問題與明確不做 |
| [16-glossary.md](16-glossary.md) | 名詞與識別字索引 |
| [17-agent-surface.md](17-agent-surface.md) | AI/Agent 開發者介面 |
| [18-hardware.md](18-hardware.md) | 硬體能力、量測與資源租約 |
| [19-runtime-lifecycle.md](19-runtime-lifecycle.md) | Runtime 啟停、狀態機與持久化 |

## 閱讀路徑

- 初次閱讀：DESIGN.md → 01-principles.md → 04-resources.md。
- Mainspace 核心：03-mainspace.md → 09-contract.md → 10-security.md。
- 儲存與記憶體：04-resources.md → 05-storage.md → 06-memory.md。
- 相容性與執行：02-layers.md → 07-adapter.md → 08-kernel.md → 11-runtime.md。
- 風險審查：13-roadmap.md → 14-observability.md → 15-risks.md。

## 基線限制

原始總綱描述以既有宿主 OS 提供核心機制的 Runtime 部署模型。後續 Mainspace 子系統規格可能探索更完整的 OS 能力，但這不代表已決議改成獨立核心或可開機系統；部署模型的變更必須透過正式設計決策處理。
