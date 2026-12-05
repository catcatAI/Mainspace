# Unified AI — Mainspace Native

這是 Mainspace graph-native Unified AI 的獨立實作區，不是原版 Unified-AI-Project 的鏡像或 fork。

目前狀態：**M0 來源只讀初勘；尚未遷入原始碼、模型權重、checkpoint、記憶資料或執行依賴。**

設計原則：
- 以能力規格與驗證結果遷移，不以複製檔案遷移。
- 每個功能是可版本化的 GraphNode / CAS artifact，透過 typed relations 組合。
- State、Neural Parameters、Memory Records、Learning Events 分離。
- 版本由 ApplicationRegistry 固定；Runtime 使用 pinned ExecutionPlan。
- 原版 repo 保持獨立，不能成為執行時依賴。
- 遵守 Mainspace A 級硬體保護邊界。

主要計畫：plans/UNIFIED_AI_MAINSPACE_MIGRATION.md
遷移帳本：applications/unified_ai/MIGRATION_LEDGER.md


## Presentation

Unified AI uses the OS-level Mainspace Presentation System; it does not own a private renderer or audio stack. See `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md` and the hardware-independent contracts in `runtime/presentation.py`. Current work covers typed requests/policies only, not real rendering or playback.
