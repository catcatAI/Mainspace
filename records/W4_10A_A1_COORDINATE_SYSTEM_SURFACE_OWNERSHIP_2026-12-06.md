# W4.10a-A1 — Coordinate, System Surface & Ownership Resolution

**日期：** 2026-12-06  
**狀態：** ACCEPTED（語意／責任契約）；numeric geometry and runtime OPEN  
**唯一主計畫：** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**契約：** `docs/SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md`

## 1. Scope

完成 W4.10a-A 第一輪稽核列出的四項 OPEN：SystemRail/SystemTray composition、notification ownership、logical coordinate/responsive mapping、component owner matrix。只做文件與設計決策，不實作 runtime。

## 2. Decisions and acceptance

| ID | 項目 | 結果 | 凍結決策 | 尚未凍結 |
|---|---|---|---|---|
| A1-01 | SystemRail / SystemTray | ACCEPTED | Rail 常駐；Tray 是獨立 OS-owned surface，由 Rail 召回；共用 OS Shell owner 但分離 surface identity/focus/lifecycle/content | 最終位置、尺寸、動畫、多 Tray policy |
| A1-02 | Notification ownership | ACCEPTED | NotificationService 擁有 canonical record/state；Rail 是摘要入口、Tray 是活動操作投影、ConversationHistory 是可回溯投影 | retention/durability/redaction/grouping/rate limits/AI consent |
| A1-03 | Coordinate model | ACCEPTED | DisplayLogicalSpace、WorkspaceLogicalSpace、ComponentLocalSpace；logical_unit；明確 versioned transform/mapping；穩定 hit geometry | breakpoint 數值、實際 display backend、跨螢幕 workspace spanning |
| A1-04 | Safe area / anchors | ACCEPTED | OS provider 提供 safe insets；語意 anchor；anchor resolution 輸出 bounds/available extent/mapping generation | 數值與各 component 精確 anchor pair |
| A1-05 | Responsive composition | ACCEPTED | expanded/compact/constrained 三種語意 profile；以 available logical extent、input modality、safe insets、text/accessibility 為輸入；狀態保留 | 數值門檻、compression order、touch target size |
| A1-06 | Component ownership | ACCEPTED | 明確 canonical state owner；PresentationSupervisor 不等於所有 Shell state owner；WindowManager 未放行前不建立競爭 window owner | typed API/schema/capability/error/retry details，依 B/C/E/H/I 展開 |

## 3. Important boundary clarifications

1. SystemTray 是獨立 surface，不是 SystemRail 內部一個任意可替換的內容區；Rail 提供召回錨點，兩者共同由 OS Shell 管理。
2. NotificationService 是資料／狀態 owner；SystemRail/SystemTray/ConversationHistory 是不同投影。Tray dismiss 不刪除 History event。
3. PresentationSupervisor 負責呈現連續性、資源與 LKG，不自動成為所有 shell component 的 canonical state owner 或全域 input focus owner。
4. Display logical coordinates 不等於 physical pixels。所有轉換須明確版本化；render、hit test、semantic bounds 同代一致。
5. Responsive profiles 是語意配置，不代表已選定數值 breakpoint 或具體裝置尺寸。
6. App 不可注入可信 SystemTray、覆蓋 SystemRail，或取得 system notification/action authority。

## 4. Acceptance criteria

- [x] SystemRail 與 SystemTray 的 surface identity、召回關係、owner、focus/trust boundary 已明確。
- [x] Notification canonical owner、三種 projection 與狀態語意已明確。
- [x] Logical coordinate spaces、unit、transform/version consistency、hit geometry rule 已明確。
- [x] Safe insets、semantic anchors 與 mapping outputs 已明確。
- [x] Responsive profiles 的輸入、狀態保留與 OS critical reachability 已明確。
- [x] 主要組件 canonical owner 與 PresentationSupervisor/WindowManager 邊界已明確。
- [x] 未將未決數值或 runtime 能力偽裝成已驗收。
- [x] 無 runtime/hardware tests；符合 A 級硬體風險界線。

## 5. Remaining OPEN items

Numeric breakpoint、safe area values、touch targets、compression order、multi-display placement/spanning、notification retention/redaction/AI consent、X/Folder exact geometry、focus arbitration 與 IME contract 留給後續 B/C/D/E/H/I 切片。它們不再阻止 System surface/coordinate/owner 語意契約凍結，但仍是 W4.10a 全體放行前的必要工作。

## 6. Validation

- 靜態交叉檢查 `docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md`、`plans/MAINSPACE_SPATIAL_DESKTOP_PLAN.md`、`docs/PRESENTATION_SYSTEM_ARCHITECTURE.md`、`docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md`。
- 本輪不執行 pytest、py_compile、VM、Guest、namespace、mount、L5、GPU、display/audio/input hardware。
- `git diff --check` 與文件相對連結檢查於同步後執行。
- 無 commit/push；保留所有既有未提交工作樹變更。
