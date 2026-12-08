# 工程計畫（Plans）

本目錄中的計畫文件不再各自構成平行路線。

## 參考來源唯一入口

- [../docs/MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md) — 外部 AI/IDE/Office/Creative Agent、Mainspace Graph Text/Spatial/Interaction/Drawing、治理與硬體研究來源；每個主計畫工作包及專項子階段都必須標註對應 ID。

## 唯一權威執行順序

- [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) — **唯一跨子系統主執行計畫**：全域波次 W0–W8、所有工作包 ID、依賴、成熟度、唯一 NEXT、專項文件登錄表與跨系統驗收清單。所有工作排序以此為準。
- [IMPLEMENTATION_DEPENDENCY_MAP.md](IMPLEMENTATION_DEPENDENCY_MAP.md) — 六類依賴證據地圖；不自行決定工作順序。

## 專項技術文件（不得另行排全域順序）

- [HOST_SAFE_DEVELOPMENT_PLAN_2026-12-05.md](HOST_SAFE_DEVELOPMENT_PLAN_2026-12-05.md) — A 級硬體安全政策、E0–E3 分級與安全驗收細節（主計畫 W0/W7/W8）。
- [MAINSPACE_MODULE_BOUNDARY_SPLIT_PLAN.md](MAINSPACE_MODULE_BOUNDARY_SPLIT_PLAN.md) — B0–B7 模組拆分細節（主計畫 W1.13；未放行前不得 broad extraction）。
- [MAINSPACE_SPATIAL_DESKTOP_PLAN.md](MAINSPACE_SPATIAL_DESKTOP_PLAN.md) — 空間式 OS 桌面組件 owner、體驗狀態、W4.10a 交付切片與驗收標準（主計畫 W4）。
- [MAINSPACE_GRAPH_TEXT_PLAN.md](MAINSPACE_GRAPH_TEXT_PLAN.md) — Graph Text schema/runtime、bounded AI 讀寫，以及人類閱讀與編輯 Workbench（主計畫 W3.12/W4.18/W5.11）。
- [MAINSPACE_PRESENTATION_ART_PIPELINE_PLAN.md](MAINSPACE_PRESENTATION_ART_PIPELINE_PLAN.md) — W4.17 Art Direction、UI 組件狀態美術、Motion/Sound、Asset Pipeline、Theme Packs 與 Localization。
- [MAINSPACE_RATIO_NATIVE_DRAWING_PLAN.md](MAINSPACE_RATIO_NATIVE_DRAWING_PLAN.md) — W4.19 比例原生繪圖／幾何工作台：有理數比例與語意錨點、每筆 StrokeObject、Object-Centric Composition（Group/Display Order/Visibility/Collections 分離，Layer 為可選 Composition Scope）、非破壞性 modifier、AI 語意物件圖＋revision-bound raster 雙重檢視、向量/點陣混合、System UI 語意元件與比例視覺資產分離、code→asset→editor→UI→editor round-trip，以及可由系統直接調用的 Native Resource Package（PackageRef；傳統路徑保留為 bootstrap／相容／fallback），並將資源包設計版本／系統相容性、單資產 revision、可調參數與完整桌面外觀 profiles 分離。
- [MAINSPACE_OBJECT_HANDLE_GATE_CONTRACT.md](MAINSPACE_OBJECT_HANDLE_GATE_CONTRACT.md) — Object/Handle/Gate 契約細節（主計畫 W1）。
- [MAINSPACE_B2_REGRESSION_MATRIX.md](MAINSPACE_B2_REGRESSION_MATRIX.md) — B2 測試案例與 release gate（主計畫 W1）。
- [MAINSPACE_FS_CAPABILITY_BOUNDARY_PLAN.md](MAINSPACE_FS_CAPABILITY_BOUNDARY_PLAN.md) — FS-C0–C5 技術細節（主計畫 W2）。
- [MAINSPACE_STORAGE_FABRIC_PLAN.md](MAINSPACE_STORAGE_FABRIC_PLAN.md) — SF0–SF8 技術細節（主計畫 W2）。
- [UNIFIED_AI_MAINSPACE_MIGRATION.md](UNIFIED_AI_MAINSPACE_MIGRATION.md) — U0–U8 clean-room 遷移細節（主計畫 W5）。
- [MAINSPACE_TRANSLATION_AND_HARDWARE_BRINGUP_PLAN.md](MAINSPACE_TRANSLATION_AND_HARDWARE_BRINGUP_PLAN.md) — T0–T7 轉譯/裝置/硬體細節（主計畫 W6/W8）。
- [../docs/APP_COMPATIBILITY_VALIDATION_PLAN.md](../docs/APP_COMPATIBILITY_VALIDATION_PLAN.md) — cross-cutting W3/W4/W6/W7/W8 staged application compatibility campaign and NATIVE/ADAPTED/TRANSLATED/VM-GUEST status model.

## 規則

1. 專項文件可以描述自己的內部依賴與技術步驟，但不得自行宣告全專案 NEXT。
2. 任何新增計畫、工作包或里程碑，必須先登錄到主計畫並取得全域 ID。
3. 專項文件的狀態若與主計畫不同，先核對 records/research 證據，再更新主計畫；不得讓兩套狀態並存。
4. 已完成工作以 records 為證據；研究觀察以 research 為證據；正式規格以 docs/design 為準。
5. 主計畫未登錄的文件不得自行成為執行任務。
6. 每個工作包／子階段必須標記 Catalog 參考 ID（必讀／條件式／無直接對應）；開始前查閱，收尾 record 記錄實際取捨。
