# W4.15-A0 — Compositor / Display Backend Static Scope Review

**日期：** 2026-12-08  
**工作包：** W4.15-A0  
**結果：** STATIC REVIEW COMPLETE — ACCEPTED AS REVIEW EVIDENCE  
**實作授權：** NONE  
**排序權威：** `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`

## 1. 審查目的與邊界

盤點目前 Scene、SoftwareRasterizer、PresentationSupervisor、ShellComposition、DisplayMapping 與 legacy DisplayBroker／Wine display bridge 的實際程式邊界，判斷從 bounded in-process software reference 走向完整 compositor／display backend 尚缺哪些明確契約。

本階段只讀程式與文件。沒有修改 Runtime 或 tests，沒有執行測試，沒有呼叫 X11/XWD、subprocess、DisplayBroker、DRM/KMS、GPU、顯示裝置或實體硬體。

## 2. 已檢視來源

### 文件
- `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md`
- `docs/PRESENTATION_PIPELINE_INTEGRATION_CONTRACT.md`
- `docs/SHELL_COMPOSITION_ARCHITECTURE.md`
- `docs/DISPLAY_MAPPING_PROVIDER_ARCHITECTURE.md`
- `docs/DISPLAY_MAPPING_PROVIDER_SCOPE.md`
- `docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md`
- `plans/MAINSPACE_MASTER_EXECUTION_PLAN.md`

### Runtime
- `runtime/scene.py`
- `runtime/rasterizer.py`
- `runtime/presentation_supervisor.py`
- `runtime/shell_composition.py`
- `runtime/display_mapping.py`
- `runtime/display.py`
- `runtime/winedisplay.py`
- `runtime/presentation.py`

### 現有測試檔案（只確認檔案與測試名稱，未執行）
- `tests/test_scene.py`
- `tests/test_scene_clipping.py`
- `tests/test_rasterizer.py`
- `tests/test_presentation.py`
- `tests/test_presentation_supervisor.py`
- `tests/test_shell_composition.py`
- `tests/test_display_mapping.py`
- `tests/test_display.py`
- `tests/test_display_frame.py`
- `tests/test_winedisplay.py`

## 3. 已確認的現有能力

1. **SceneGraph → DrawCommand：** `runtime/scene.py` 提供 bounded semantic SceneGraph，包含 parent/child、visibility、opacity、z-order、clip propagation、asset reference 與 semantic/text metadata，`compile()` 產生穩定的 `SceneFrame`。它是場景編譯器，不是全域桌面 compositor。
2. **CPU rasterization：** `runtime/rasterizer.py` 的 `SoftwareRasterizer.render_scene()` 接收 SceneFrame，提供 bounded CPU/in-memory 幾何、prepared image 與 glyph-mask rasterization；working surface 為 linear-sRGB／linear-premultiplied RGBA8。它不輸出到實體顯示器，也不是 GPU backend。
3. **Asset preparation：** `PresentationAssetPreparer` 與 async asset coordinator 提供 exact AssetRef/manifest resolution、generation-scoped leases、bounded decode/preparation 與 explicit fallback。它不直接提交 supervisor 或顯示輸出。
4. **PresentationSupervisor：** `runtime/presentation_supervisor.py` 管理每 App candidate frame、資產 lease、last-known-good、pending/coalescing、stall/failure fallback 與 policy 降級。這是 in-process 狀態／生命週期 owner，沒有 scanout 或 display backend。
5. **Shell composition：** `runtime/shell_composition.py` 驗證 WindowManager 完整候選、exact DisplayMapping、Shell policy/focus scope、revision/generation/replay，並原子發布 in-memory composition snapshot。文件明確指出它不產生 SceneFrame、不做 rasterization、不發布 accessibility tree，也不管理 PresentationSupervisor 的 LKG。
6. **DisplayMapping：** `runtime/display_mapping.py` 管理邏輯顯示空間、rational scale、rotation、safe insets、availability 與 generation/revision；不枚舉實體螢幕、不推斷 DPI、不進行實體輸出轉換。
7. **Legacy DisplayBroker：** `runtime/display.py` 管理簡單 Surface/frame bytes、focus、job recycle 與合成統計。其 `composite()` 回傳 surface metadata，並不實際合成像素；frame timing 與 input-to-photon 是軟體記錄欄位。direct-scanout 只更新記憶體中的 surface ID，不能視為硬體 scanout。
8. **Wine/X11 bridge：** `runtime/winedisplay.py` 提供 XWD parse、Guest window discovery/capture 與 DisplayBroker submission 路徑。這是 legacy／相容橋接，不是 Mainspace canonical compositor，也不作為本階段執行測試的入口。

## 4. 主要整合缺口

| ID | 缺口 | 影響 | 分類 |
|---|---|---|---|
| C-01 | ShellCompositionSnapshot 尚未轉成 canonical system/app SceneFrame 的 compositor owner | Window／Shell 幾何與實際呈現仍是不同 owner 的資料，缺少一個明確、可驗證的整合點 | CONFIRMED GAP |
| C-02 | PresentationSupervisor 的 LKG／資產 lease promotion 尚未與 raster output buffer 的生命週期原子交接 | 目前 LKG 是 SceneFrame／prepared asset state，不是已完成 raster output／scanout 的 frame | CONFIRMED GAP |
| C-03 | DisplayMapping logical space 到 raster target／output transform 的完整契約未完成 | logical viewport、raster dimensions、scale、rotation、safe area 需要明確分軸，不能靠隱含 DPI 或尺寸猜測 | CONFIRMED GAP |
| C-04 | 無 frame target／buffer ownership、buffer queue、presentation receipt／completion、fence 與 release contract | 無法定義 raster output 何時可被消費、何時可重用、何時真正呈現 | CONFIRMED GAP |
| C-05 | 無 compositor-level system shell／overlay／multi-window z-order／occlusion composition 的完整 owner | ShellComposition 目前是 WindowManager projection snapshot；SystemRail／Tray／Recovery surface geometry 與 canonical numeric z-order 尚未納入 | CONFIRMED GAP |
| C-06 | Rasterizer output 尚未形成可交換的 backend-neutral RenderTarget／OutputFrame contract | CPU reference 可 render，但無一致的 backend submission、format negotiation、capability 或 failure model | CONFIRMED GAP |
| C-07 | 色彩輸出階段未定義 | Rasterizer working space 是 linear-sRGB；target output encoding／transfer／gamut／HDR policy 尚未形成完整輸出契約 | CONFIRMED GAP |
| C-08 | 輸出故障與裝置生命週期尚未接入 Presentation recovery | Display unavailable、target generation rotation、backend loss、recreate、fallback 與 LKG 的完整跨 owner 行為未驗證 | CONFIRMED GAP |
| C-09 | Legacy DisplayBroker API 容易被誤認為 compositor／scanout 已完成 | 文件與 API 命名／歷史註解可能使 metadata-only composite、simulated direct-scanout 被過度解讀 | DOCUMENTATION / MATURITY RISK |
| C-10 | Wine X11/XWD capture 路徑與 canonical Mainspace Scene／Shell composition 分離 | Guest 畫面可被抓取成 bitmap，但不等於 Guest semantic integration，也不應反向成為 Mainspace compositor authority | CONFIRMED BOUNDARY |

## 5. 重要 owner 邊界

- WindowManager owns window lifecycle／geometry／workspace membership。
- DisplayMappingProvider owns logical mapping identity／generation／viewport／safe insets。
- ShellCompositionCoordinator owns committed WindowManager projection snapshot and accepted focus scope。
- InteractionSceneOwner owns bounded synthetic hit testing／interaction scene snapshot; it is not the pixel renderer.
- SceneGraph compiles scene data to draw commands.
- AssetAsyncCoordinator／PresentationAssetPreparer own bounded asset jobs and prepared resource leases.
- PresentationSupervisor owns candidate/active frame state, last-known-good and frame asset lease handoff.
- SoftwareRasterizer owns CPU reference pixel generation.
- A future compositor integration owner must orchestrate these contracts without absorbing or duplicating their canonical state ownership.
- Display backend owns output target/buffer submission and completion; it must not become authority for WindowManager／Shell／Scene semantics.

Do not collapse these into one universal display state object or one global revision counter. Each owner keeps its own identity/generation/revision domain; cross-owner transactions bind exact snapshots and explicit commit/failure receipts.

## 6. 風險與未決事項（階段收尾分類）

### 已確認缺陷／缺口
- C-01–C-08 are missing integration contracts, not claims that existing bounded software models are defective.
- C-09 is a maturity/documentation risk requiring precise distinction between simulated and physical behavior.
- C-10 is an intentional owner boundary that must be preserved.

### 未驗證假設
- CPU raster output can be handed to a future backend without changing SceneGraph semantics; requires an explicit output buffer contract and conformance tests.
- A single compositor owner can coordinate Shell, app SceneFrames and PresentationSupervisor without violating per-owner transaction boundaries; requires a static transaction design.
- Multi-display presentation can preserve one exact DisplayMapping generation across render bounds, hit bounds and accessibility bounds; Shell composition already enforces part of this, but end-to-end presentation has not been proven.

### 覆蓋缺口
- No end-to-end test currently demonstrates WindowManager → ShellComposition → canonical Scene composition → asset-ready frame → raster output → backend submission/receipt → LKG release.
- No tests establish output-buffer reuse safety, backend loss/recovery, output color transform or real frame pacing.
- No production display/driver/hardware evidence.

### 接受的限制
- W4.15-A0 is static review only. No runtime or test behavior is changed.
- CPU rasterizer, in-process supervisors and logical mapping provider remain accepted within their existing bounded software scopes.
- DRM/KMS/GPU/Wayland/X11 display probing, monitor enumeration, EDID/DPI, modesetting, physical scanout, driver/firmware, kernel, VM/Guest and hardware are explicitly excluded.

## 7. 建議後續切片（不代表已授權實作）

**W4.15-A1 — Backend-neutral Compositor Integration Contract (static design only)**

先定義：
1. compositor owner／input snapshot matrix；
2. exact ShellCompositionSnapshot + DisplayMappingSnapshot + App/System SceneFrame binding；
3. candidate frame lifecycle：prepare → rasterize → validate → publish → completion → retire；
4. output target／buffer ownership、bounded queue、generation、fence／receipt、failure and retry；
5. LKG 對象從 semantic frame 到 raster output 的轉換與回退規則；
6. output color transform／format negotiation 的責任歸屬；
7. per-owner revision 不變、cross-owner exact binding 與原子提交邊界；
8. 精確 Runtime／test file allowlist 及純記憶體 acceptance matrix。

A1 不應先做真實 display backend。A1 完成後，再決定是否存在可授權的純記憶體 compositor integration slice；只有獨立後續審查才可討論任何平台 backend。

## 8. A1 建議驗收條件

- 每個 input snapshot 有明確 owner、identity、generation、revision 與 availability。
- 一個候選 frame 不得混用不同 DisplayMapping generation。
- pending／stale／backpressured／failed candidate 不得覆蓋 active LKG。
- buffer 不得在 backend completion／release 前重用或釋放。
- Backend loss／target invalidation 不得偽裝成 successful presentation。
- raster working color space 與 output color space／alpha semantics 不得混淆。
- Shell/system-owned surface 與 App surface 的 owner／z-order／occlusion 規則可驗證。
- 所有 queue、buffer、surface、receipt、history 與工作量有明確上限。
- 測試限於明確 allowlist 的純資料／記憶體模型；不執行 tests/l5、未篩選全套測試或任何硬體操作。

## 9. 結論

W4.15 的關鍵不是立刻接 GPU，而是先把已存在的 Scene、Shell composition、asset preparation、PresentationSupervisor、CPU rasterizer 與 logical DisplayMapping 接成一條可追溯、可取消、可回退且有明確 buffer／completion ownership 的軟體呈現鏈。

W4.15-A0 靜態審查完成。建議下一步為 W4.15-A1 靜態整合契約設計；**A1 尚未開始，亦未授權任何 Runtime／test 修改。**
