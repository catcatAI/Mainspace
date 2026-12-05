# Mainspace 文件治理與權威來源

> **全域執行排序唯一權威：** [plans/MAINSPACE_MASTER_EXECUTION_PLAN.md](../plans/MAINSPACE_MASTER_EXECUTION_PLAN.md)。其他計畫只保留專項技術細節，不得形成平行排程。

## 文件分區

| 路徑 | 權威內容 | 不應放入 |
|---|---|---|
| DESIGN.md, design/ | 原始架構基線與不變式 | 未審查研究推論、工作日誌 |
| docs/ | 已選定/收斂中的子系統規格 | 排程、原始碼觀察、完成紀錄 |
| plans/ | 工作包、依賴、順序、驗收門檻 | 研究原始資料、虛構完成結果 |
| research/ | 程式觀察、稽核、比較、實驗與缺口 | runtime 契約、未經決議的規格變更 |
| records/ | 已發生的程式變更、測試、事故、驗收 | 預期結果、未驗證宣稱 |
| runtime/ | 執行程式與穩定契約實作 | 對 plans/research/records 的執行期依賴 |
| applications/ | 由 Mainspace 管理的應用及遷移契約 | 未審查的原專案整庫複製 |
| examples/ | 可重現的參考與驗證樣例 | 未經升級的正式產品承諾 |
| tests/ | 明確界定範圍的測試 | 把 mock 說成核心/硬體驗證 |

## 變更流程

RESEARCH → SPECIFICATION → CONTRACT → IMPLEMENTATION → TEST → INTEGRATION → ACCEPTANCE

研究發現若要改變設計，需建立明確決策並更新規格；實作若偏離規格，需建立差異紀錄與修正計畫。不要只更新 README 或狀態摘要而不更新權威文件。

## 成熟度語意

- RESEARCH：已觀察或分析。
- SPECIFIED：已寫明架構或契約。
- IMPLEMENTED：程式碼存在。
- TESTED：指定測試範圍通過。
- INTEGRATED：已接入指定元件。
- VERIFIED：在明確列出的環境與條件下驗證。

這些標記不是自動的線性升級；例如 mock 測試通過不會讓核心隔離變成 VERIFIED。

## 公開版本紀律

- README 只呈現專案定位、成熟度摘要、主要入口與版本說明。
- 細節由各自權威文件維護，避免 README 與計畫/規格形成雙重真相。
- 公開前需檢查授權、第三方來源、素材授權、敏感資訊、測試事故紀錄、Git 歷史與已知安全限制。
- 未設定 LICENSE 時，不可暗示程式碼已採用開源授權。
- 發布標籤與版本號必須對應實際提交；不因 README 寫了版本就代表已建立 Git tag 或 release。
