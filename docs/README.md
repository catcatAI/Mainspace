# 架構規格（Architecture Specifications）

本目錄保存已選定或正在收斂的子系統架構、邊界與設計契約。規格描述「系統應如何工作」，不代表所有內容都已實作。

## 子系統規格

- [GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md](GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md) — Graph-native Application、typed relations、ExecutionPlan、CAS catalog、lazy loading、Registry、Runtime lease 與 Supervisor。
- [GRAPH_TEXT_ARCHITECTURE.md](GRAPH_TEXT_ARCHITECTURE.md) — AI 原生 Graph Text、bounded read/write、來源／版本追溯，以及人類 Reading/Outline/Graph/Compare/Provenance 閱讀與編輯介面。
- [THEME_DESIGN_TOKEN_CONTRACT.md](THEME_DESIGN_TOKEN_CONTRACT.md) — Theme manifest、semantic token identity/type/role、bounded values、fallback、asset provenance 與 authority boundaries（W4.10-A1 SPECIFIED；A0–A5 schema/adapters/CPU preview ACCEPTED）。
- [PRESENTATION_SYSTEM_ARCHITECTURE.md](PRESENTATION_SYSTEM_ARCHITECTURE.md) — Display、Window、Workspace、Scene Graph、Compositor、Art/Asset、Theme、Animation、Audio、Input、Accessibility 與 Presentation Supervisor。
- [MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md](MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md) — 空間式 OS 桌面、Conversation Timeline、X 雙軸 Spatial Start、Start Folder／拖放交接與語意組成基線；幾何／座標與部分 owner 仍 OPEN。
- [SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md](SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md) — OS critical path 優先、Presentation continuity 保底、一般應用最低；壓力狀態、降級策略與 last-known-good 畫面。
- [MAINSPACE_STORAGE_FABRIC_ARCHITECTURE.md](MAINSPACE_STORAGE_FABRIC_ARCHITECTURE.md) — 虛擬儲存命名空間、裝置/故障域、pool、placement、遷移、完整性與一般/專家介面。
- [PROJECT_DOCUMENTATION_GOVERNANCE.md](PROJECT_DOCUMENTATION_GOVERNANCE.md) — 文件分區、權威來源、成熟度與公開版本紀律。

## 文件使用規則

1. 本目錄保存架構規格，不保存工作排程、研究原始觀察或完成紀錄。
2. 尚未決定的設計必須標為 proposal/open question，不得以確定契約呈現。
3. 每份規格必須區分目標行為、目前實作、未實作項與安全限制。
4. 規格與程式不一致時，建立差異紀錄與修正工作包；不可默默宣稱兩者一致。
5. 跨子系統依賴與工作順序以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](../plans/MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

[DESIGN.md](../DESIGN.md) 與 [design/](../design/README.md) 保存原始 Mainspace 架構基線；本目錄則保存後續子系統規格。兩者若有張力，應明確記錄待決議事項，不應自行假設其中一方已取代另一方。

- [TRANSLATION_ABI_BOUNDARY_CONTRACT.md](TRANSLATION_ABI_BOUNDARY_CONTRACT.md) — Guest/Host ABI、buffer/handle/error/capability 與 translation trace 的初版邊界契約（T1-A Draft 0.1）。
