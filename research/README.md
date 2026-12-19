# Research — 研究證據區

此目錄只存放觀察、稽核、比較、實驗結果與缺口分析。內容不是正式規格，也不是可直接執行的實作依賴。

## 規則

- 每份研究都必須記錄日期、來源版本/commit、檢視範圍、方法、觀察事實、推論、未知項。
- OBSERVED 不等於 VERIFIED；沒有檢視的檔案標記 UNREVIEWED。
- 研究發現要進入正式設計，必須建立 ADR/規格變更；不能直接從研究文件抄成 runtime 行為。
- 原 Unified-AI-Project 的來源研究集中在此處的 `unified_ai/` 子目錄；不得存放原版資料庫、權重或使用者資料。

## 現有研究文件

- `AI_NATIVE_ENVIRONMENT_AND_AUTONOMOUS_INTERACTION.md`：AI-Native Environment 的研究定位、Mainspace／State-Memory-MCP／OpenCode-Bridge／Unified-AI-Project 職責拆分、自由探索與任務執行的分界、交互視角與 provenance，以及待驗證問題（RESEARCH/PROPOSED，非 runtime 契約）。

- `THEME_DESIGN_SYSTEM_BOUNDARY_AUDIT_2026-12-06.md`：W4.10-A0 Theme/Design System 靜態邊界稽核與分層入口/文件需求（OBSERVED/GAP/PROPOSAL）。

- `MAINSPACE_CODE_AUDIT_2026-12-05.md`：Mainspace 程式與安全邊界稽核。
- `IMPLEMENTATION_GAP_REPORT.md`：原始設計卷冊與既有實作差距。
- `HARDWARE_ACCESS_INVENTORY.md`：硬體/OS 入口與風險盤點。
- `MAINSPACE_STATIC_IMPORT_MAP_2026-12-05.md`：runtime/applications import clusters, lifecycle/resource edges, and Supervisor collision correction.
- `unified_ai/SOURCE_MANIFEST.md`：原 Unified-AI-Project 的凍結來源點與已觀察範圍。

- `MAINSPACE_FS_OBJECT_SERVICE_AUDIT_2026-12-05.md`：FS/Object Service 的物件生命週期、OPEN 回滾、路徑 TOCTOU、資源上限與 rights 契約盤點。

`research/unified_ai/` 保存原版來源 manifest、依 commit 固定的靜態觀察、模組依賴表與遷移證據。

- `MAINSPACE_FS_OBJECT_SERVICE_AUDIT_2026-12-05.md`：FS/Object Service 的物件生命週期、OPEN 回滾、路徑 TOCTOU、資源上限與 rights 契約盤點。
- `MAINSPACE_STORAGE_FABRIC_SF0_AUDIT_2026-12-05.md`：CAS、dmcache、Migration、Snapshot、GC、ResMgr 與 FS backend 的多裝置儲存整合缺口。
- `RESMGR_LOCK_ORDER_AUDIT_2026-12-05.md`：ResMgr 全域鎖、子管理器與使用者回呼的鎖序/死鎖風險盤點。

`research/unified_ai/` 保存原版來源 manifest、依 commit 固定的靜態觀察、模組依賴表與遷移證據。

- [MAINSPACE_TRANSLATION_AND_HARDWARE_T0_AUDIT_2026-12-05.md](MAINSPACE_TRANSLATION_AND_HARDWARE_T0_AUDIT_2026-12-05.md) — Adapter/Gate/Graph/Presentation/Audio/Input/Storage/L4/L5 靜態現況盤點與 T1 契約缺口；未執行 runtime 或硬體操作。

- `RESMGR_DECOMPOSITION_SOURCE_AUDIT_2026-12-06.md`：ResMgr composition root、capacity/accounting ownership、lock/callback、persistence 與消費者靜態盤點。
- `RESMGR_CHILD_LIFECYCLE_SOURCE_AUDIT_2026-12-06.md`：Migration/Quarantine/Scrub/KeyRotation lifecycle ownership、callback 與 direct child access 靜態盤點。
- `RESMGR_QUARANTINE_TRANSFER_AUDIT_2026-12-06.md`：Quarantine U↔R transfer/restore failure windows、operation identity、expiry/early-delete GC reachability 靜態稽核。
