# W4.10a-B — State & Focus Contract Acceptance

**日期：** 2026-12-06  
**狀態：** ACCEPTED（狀態／焦點語意契約）；runtime NOT IMPLEMENTED  
**唯一主計畫：** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`  
**契約：** `docs/SPATIAL_STATE_AND_FOCUS_CONTRACT.md`  
**前置：** W4.10a-A1 ACCEPTED

## 1. Scope

凍結 Ambient/Focus/Context/History/Overview/System-Recovery 的狀態模型、焦點仲裁、SystemTray/OS overlay focus lifecycle、focus restoration、輸入路由不變式與失效回退。只做靜態設計／文件工作；不實作 WindowManager、Input、IME、Accessibility 或 UI runtime。

## 2. Decisions accepted

| ID | Decision | Acceptance |
|---|---|---|
| B-01 | 正交狀態模型 | Workspace mode、OS overlay、keyboard focus、pointer hover/capture、accessibility cursor、attention/visibility、App lifecycle 分離；`system_recovery` 是 OS critical overlay，不是普通 mode | ACCEPTED |
| B-02 | 五種 workspace modes | ambient/focus/context/history/overview 各有進入、離開與狀態保留語意 | ACCEPTED |
| B-03 | Focus classes | keyboard focus、pointer hover、pointer capture、accessibility cursor、visual attention 分離 | ACCEPTED |
| B-04 | Focus arbitration | 全系統單一 active keyboard focus owner；blocking OS recovery 最高，使用者明確啟動的 OS modal 次之；非模態提示不竊取焦點 | ACCEPTED |
| B-05 | Focus restoration | bounded identity/generation-scoped restoration token；失效時回 OS safe focus anchor；token 不是 capability | ACCEPTED |
| B-06 | Input routing | keyboard 依 active focus；pointer 依穩定 logical hit geometry；hover 軸不搶 keyboard focus；capture 有明確取消／失效路徑 | ACCEPTED |
| B-07 | Failure behavior | Tray/history/overview failure 保留前態；target loss 回 safe anchor；App crash/stall 不清除 Shell/LKG | ACCEPTED |
| B-08 | Attention/lifecycle separation | opacity/depth/motion/pinning 不改 focus/trust/permission/scheduler priority；minimize 不等於 suspend/terminate | ACCEPTED |
| B-09 | Accessibility/privacy baseline | semantic identity 與非顏色狀態；history/folder proximity/hover 不授權 AI context | ACCEPTED |

## 3. Explicitly not accepted as implementation

- No WindowManager, global focus manager, InputRouter integration, keyboard shortcut map, IME adapter, semantic tree runtime or desktop UI exists by this acceptance.
- No exact Enter/Shift+Enter/IME composition behavior, key bindings, gesture priority, numeric timeout, animation duration, focus debounce or responsive breakpoint is selected.
- No test execution or hardware/device access occurred.

## 4. Validation

- Cross-read A1 coordinate/owner contract, Spatial Desktop experience specification, Spatial Desktop plan, master plan and system resource priority/continuity policy.
- Reviewed for single focus owner, no focus stealing by hover, overlay restoration, invalid-target fallback, app crash isolation, and distinction between visual attention and lifecycle/authority.
- Documentation-only; no pytest/compile/runtime/VM/Guest/namespace/mount/L5/GPU/display/audio/input hardware tests.
- `git diff --check` and Markdown relative-link validation are run after synchronization.
- No commit/push; preserve all pre-existing worktree changes.

## 5. Next

**唯一下一切片：W4.10a-C — Component Contracts.** Build the per-component typed input/output/state/lifecycle/error/fallback/capability matrix against A1 ownership and this B focus model. Do not begin WindowManager or UI runtime until W4.10a is fully accepted.
