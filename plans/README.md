# 工程計畫（Plans）

本目錄保存工程工作包、執行順序、依賴關係、階段閘門與驗收條件。計畫是未來工作的安排，不是已完成工作的證據。

## 唯一跨子系統路線

- [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) — 跨子系統主路線、依賴、成熟度、DoD 與近期順序。
- [IMPLEMENTATION_DEPENDENCY_MAP.md](IMPLEMENTATION_DEPENDENCY_MAP.md) — 模組與工作包依賴地圖。
- [MAINSPACE_MODULE_BOUNDARY_SPLIT_PLAN.md](MAINSPACE_MODULE_BOUNDARY_SPLIT_PLAN.md) — 舊/新模組邊界、相容入口與分拆順序。

## 子系統與專項計畫

- [HOST_SAFE_DEVELOPMENT_PLAN_2026-12-05.md](HOST_SAFE_DEVELOPMENT_PLAN_2026-12-05.md) — A 級硬體安全開發限制。
- [MAINSPACE_B2_REGRESSION_MATRIX.md](MAINSPACE_B2_REGRESSION_MATRIX.md) — Mainspace B2 工作包回歸矩陣。
- [MAINSPACE_FS_CAPABILITY_BOUNDARY_PLAN.md](MAINSPACE_FS_CAPABILITY_BOUNDARY_PLAN.md) — RootCapability、FileDescription、Mock/Linux backend 與 quota 路線。
- [MAINSPACE_OBJECT_HANDLE_GATE_CONTRACT.md](MAINSPACE_OBJECT_HANDLE_GATE_CONTRACT.md) — Object、Handle、Gate 的契約工作。
- [MAINSPACE_STORAGE_FABRIC_PLAN.md](MAINSPACE_STORAGE_FABRIC_PLAN.md) — Storage Fabric SF0–SF8 路線。
- [UNIFIED_AI_MAINSPACE_MIGRATION.md](UNIFIED_AI_MAINSPACE_MIGRATION.md) — Unified AI clean-room 遷移 U0–U8。

## 計畫治理

- 每個工作包需列出依賴、非目標、契約、資源上限、測試範圍、驗收結果、風險與回退方式。
- 狀態只能由程式、測試或可追溯研究更新；計畫中的預期不得冒充完成。
- 跨計畫衝突由主計畫裁決；子計畫不可自行覆蓋全域安全政策。
- 已完成工作的證據應移至 [records/README.md](../records/README.md) 所管理的紀錄。
- 研究觀察應移至 [research/README.md](../research/README.md)，正式架構則更新 docs/ 或 design/。

- [MAINSPACE_TRANSLATION_AND_HARDWARE_BRINGUP_PLAN.md](MAINSPACE_TRANSLATION_AND_HARDWARE_BRINGUP_PLAN.md) — HLE/syscall/DBT、裝置命令適配、Device Backend 與分階段硬體 Bring-up；明確列出 A 級主機邊界。
