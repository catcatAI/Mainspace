# Mainspace Presentation System — 視覺、互動、音訊與美術架構

## 1. 定位

Presentation System 是 Mainspace 作業系統的正式一級子系統，不是 Unified AI 的附屬 GUI，也不是最後才補上的裝飾層。

作業系統除了計算、狀態、程序與安全，還需要把狀態轉成使用者可感知、可操作、可理解的經驗。視覺、聲音、動畫、輸入、語意與無障礙共同構成 OS 的感官與表達層。

Unified AI 是 Presentation System 的使用者之一；它可以提出畫面、語音、表情或提示請求，但不能越過 OS 的顯示／音訊政策直接控制硬體。

## 2. 子系統分層

| Layer | 節點／服務 | 職責 | 不應承擔 |
|---|---|---|---|
| Presentation API | PresentationRequest / Scene | App/AI 提交語意化呈現意圖 | 直接碰 DRM、GPU、音效卡 |
| Window & Workspace | WindowManager / Workspace service / OS FocusPolicy | 視窗幾何與生命週期、工作區 identity/selection、視窗層級；FocusPolicy owns actual keyboard focus | 神經推理 |
| Scene & Compositor | SceneGraph / Compositor | 場景樹、裁切、變換、透明度、合成與幀節奏 | App 自行取得顯示裝置 |
| Rendering Backend | CPU reference / GPU backend | 光柵化、向量、材質、色彩管理、輸出 | 決定使用者權限 |
| Asset & Art | AssetCatalog / AssetPipeline | 圖示、字型、材質、貼圖、插畫、角色、動態資產、授權與版本 | 把任意檔案當可信可執行程式 |
| Theme & Design System | ThemeTokens / DesignTokens | 色彩、字體、間距、圓角、陰影、動態規則、聲音語彙 | 將品牌風格寫死在 compositor |
| Animation | Timeline / AnimationSpec | 狀態轉場、角色動作、動態回饋、時間軸 | 無上限背景迴圈 |
| Audio | AudioScene / AudioMixer / AudioPolicy | 混音、音量、ducking、空間音訊、語音、提示音、輸出路由 | App 直接打開實體音訊裝置 |
| Input & Interaction | InputRouter / Gesture / Focus | 鍵鼠、觸控、手寫、語音輸入、手勢、焦點與快捷操作 | 未授權監聽全域輸入 |
| Accessibility | SemanticTree / Assistive Adapter | 螢幕閱讀器、字幕、對比、減少動態、替代操作 | 事後才把語意補到像素上 |
| Session & Policy | PresentationSupervisor | 裝置能力、使用者偏好、權限、資源預算、故障隔離 | 讓單一 App 壟斷顯示／音訊 |

## 3. 核心設計原則

1. **語意先於像素**：App 提交 Scene/Widget/Semantic Tree；渲染器負責呈現，不把 UI 當一張不可理解的 bitmap。
2. **內容與風格分離**：Scene 描述內容；Theme 描述風格；Asset 描述素材；Renderer 描述如何畫出來。
3. **圖形與 AI 解耦**：AI 只能透過 Presentation API 提交意圖，OS 仍保留權限、焦點、音量與隱私控制。
4. **聲音是一等輸出**：音效、音樂、語音、空間音訊共用 Audio Scene 與政策；不能把聲音只當播放器附件。
5. **美術資產有生命週期**：圖示、插畫、角色、動畫、字型與材質都是可版本化 Asset Node，具有 hash、格式、尺寸、色彩空間、授權與來源資訊。
6. **無障礙不是外掛**：每個互動元素都需有語意角色、名稱、狀態與操作；字幕、對比、減少動態等是 OS 層政策。
7. **硬體後端可替換**：先有 CPU reference backend 和 mock audio sink；GPU/DRM/實體音訊後端另行審核，不在目前主機實驗。
8. **資源預算明確**：幀率、動畫、貼圖快取、音訊 voices、取樣率、延遲與記憶體都由 Supervisor 限制。
9. **失敗可降級**：GPU 不可用時可切 CPU/軟體路徑；音訊不可用時提供視覺字幕／提示；高動態不可用時提供靜態替代。
10. **可觀測但不偷聽**：只收集必要的效能與錯誤指標；麥克風、攝影機與全域輸入需明確權限及可見狀態。

## 4. OS 體驗範圍

### 視覺與視窗

- 桌面、工作區、多視窗、分割視窗、浮動層、通知、快速設定、系統狀態列。
- 2D UI、向量圖形、圖表、影像、影片、3D 場景與即時渲染。
- DPI/縮放、色彩管理、HDR 能力描述、方向、刷新率與多顯示器拓樸。
- 視窗動畫、焦點轉移、拖曳、吸附、工作區切換與畫面轉場。
- 觸控、手寫、鍵鼠、手把、語音及輔助輸入。

### 美術與設計語言

- Design System：色彩、排版、圖示、元件、材質、動態、聲音規範。
- Art Direction：整體視覺語言、角色／吉祥物、環境插畫、空間氛圍、桌面主題。
- Asset Pipeline：向量、點陣、字型、材質、模型、動畫、音效與音樂資產。
- Asset provenance：創作者、授權、版本、hash、生成／編輯來源、替代文字與使用範圍。
- Art Direction 必須先定義 OS 整體視覺語言與元件語彙，再延伸至圖示、字體、材質、插畫、角色／吉祥物、桌面環境與主題；不可把單張概念圖直接當作完整 Art Direction。
- UI 美術須與互動狀態綁定：default/hover/focus/pressed/disabled/loading/error/selected、系統警告與資源降級狀態均需有一致視覺語意；狀態不可只靠顏色表達。
- 空間式桌面包含 Conversation Timeline 的時間標記軌與 viewport fade boundary，以及 Spatial Start 的 X 字符雙斜軸、四分支指標命中、作用軸前景浮起／另一軸景深下沉、交叉中心中性狀態。景深是互動焦點的視覺表達，不是第三條 Z 軸。
- Motion Direction 必須定義轉場節奏、景深層級、easing、取消／中斷／Reduced Motion 替代；動畫不得改變命中幾何或邏輯座標。
- Sound Direction 須區分系統提示、操作回饋、環境氛圍、角色／語音與媒體；聲音不可成為唯一狀態訊號，也不可蓋過 OS critical alert。
- 使用者可選主題、動態桌布、桌面空間、角色外觀與聲音包；不可把個人化偏好硬編碼成系統核心。

### 音訊與語音

- 系統提示音、UI 互動音、環境音、音樂、媒體播放、通訊、TTS、語音互動。
- Audio focus、priority、ducking、mix groups、spatial position、音量上限與靜音政策。
- 裝置熱插拔、輸出路由、延遲／同步、取樣率與聲道格式協商。
- 字幕、語音轉文字、音訊描述、視覺替代回饋。
- 麥克風輸入與語音辨識必須有獨立權限、狀態指示及明確資料保留政策。

### 動態與互動

- Animation timeline、transition graph、gesture recognizer、drag/drop、focus navigation。
- 使用者可設定減少動態、關閉視差、降低閃爍、降低音效、單聲道輸出。
- 動畫與聲音事件需能跟隨場景狀態取消、暫停、恢復與回收。

## 5. Graph-native 資料模型

建議 NodeKind：

- PRESENTATION_APP：桌面／shell／控制中心等應用。
- WINDOW / WORKSPACE / SCENE：視窗、工作區與場景狀態。
- WIDGET / SEMANTIC_NODE：可互動元件與無障礙語意。
- THEME / DESIGN_TOKEN：主題與設計系統。
- ART_ASSET / FONT / MATERIAL / MODEL：美術與視覺資產。
- ANIMATION / TIMELINE：動態與轉場。
- AUDIO_ASSET / AUDIO_SCENE / AUDIO_POLICY：聲音資產、混音場景與政策。
- INPUT_PROFILE / GESTURE_MAP：輸入映射與手勢設定。
- RENDERER / AUDIO_BACKEND：可替換執行後端。
- ACCESSIBILITY_PROFILE：無障礙偏好與呈現政策。

Typed relations：

- contains / renders / styles / references / animates / emits / spatializes
- receives_input / exposes_semantics / substitutes_for / localized_as
- requires_capability / uses_backend / version_of / authored_by / licensed_under

每個資產以 CAS hash 保存，Scene/Theme/Audio Scene 只引用 immutable asset identity。可用版本切換主題或整套桌面體驗；舊執行個體仍 pin 原版資產。

### Asset manifest / CAS / license provenance

P5 軟體參考已新增 runtime/assets.py：

- AssetManifest schema version 1：asset identity/version、SHA-256、MIME type、byte length、尺寸/時長/色彩空間、locale/variant/alt text、bounded metadata。
- Manifest 使用 canonical UTF-8 JSON bytes，可放入 CAS；parser 嚴格檢查 schema version、欄位集合、重複 JSON key 與 64 KiB 上限。
- LicenseProvenance 保存 license ID/name/status、creator、source URI、attribution、attribution requirement 與 review record。預設 Loader 只接受 APPROVED；這是 Mainspace 內部審查狀態，不自動構成法律判斷。
- AssetManifest.to_graph_node() 產生 descriptive ART_ASSET node，將完整 manifest JSON 保存在 graph metadata，payload SHA-256 留在 node content_hash；from_graph_node() 會驗證 identity/hash 一致。
- AssetLoader 透過 injected bounded blob-reader 載入 raw CAS blob，先檢查 license、media type、單資產/總記憶體/資產數上限，再驗證長度與 SHA-256；回傳的 LoadedAsset 可轉成現有 AssetRef。
- CASStore.get_blob_bounded() 只讀 raw blob，先檢查 regular-file/size，再最多讀取 max_bytes+1，以避免不受控完整讀取。Chunk-manifest streaming 尚未實作；大型資產需先受 16 MiB 預設單資產上限或未來 bounded streaming adapter 管理。
- Loader 是單一 owner 的記憶體快取模型，尚未提供跨執行緒鎖、解碼器、GPU upload、音訊播放或顯示後端。


## 6. 和現有 Mainspace 元件的關係

目前已有純軟體顯示骨架：

- runtime/display.py：Surface、DisplayBroker、幀預算、合成狀態、輸入到光子延遲紀錄。
- runtime/inputrouting.py：焦點、grab、事件佇列、surface 回收。
- runtime/winedisplay.py：XWD 解析與客體視窗橋接；包含 subprocess/X11 路徑，不能在硬體保護邊界下當成無副作用 API 執行。
- tests/test_display*.py、tests/test_inputrouting.py、tests/test_winedisplay.py：現有軟體測試。
- `runtime/graph/model.py` 與 `runtime/graph_store.py` 可保存 presentation 專用 NodeKind 與描述性 Relation；它們不會自動進入 executable dependency closure。

目前缺口：

- DisplayBroker 的 composite() 是狀態摘要，不是真正像素合成器。
- 尚無完整 Window/Workspace/Scene Graph、裁切、變換、色彩管理、多螢幕拓樸。
- Surface frame bytes 沒有完整記憶體預算與資產生命週期契約。
- InputRouter 尚未定義完整鍵盤／觸控／手寫／語音語意模型。
- 尚無 Audio Engine / Audio Scene / Audio Policy 實作。
- Art Asset manifest/CAS raw-blob loader/license provenance 已有純軟體參考；尚無 streaming chunk loader、解碼器、Design System、字型 shaping、圖示／角色資產完整管線。
- Art Direction / UI visual language / component-state art / motion direction / sound identity 尚未形成完整可執行的專項製作計畫；細節與交付 gate 登錄於 `plans/MAINSPACE_PRESENTATION_ART_PIPELINE_PLAN.md`（W4.17）。
- 無障礙語意樹與 UI 元件契約尚未落地。

## 7. 第一階段實作順序

P0 — Contracts（目前允許）
- [ ] 定義 AssetRef、WindowSpec、SceneNode、ThemeTokens、SemanticNode、AnimationSpec、AudioCue、AudioPolicy。
- [ ] 驗證 hash、尺寸、色彩、時間、音量、層級與語意資料。
- [ ] 純資料測試，不開顯示或音訊裝置。

P1 — Software Reference
- [ ] CPU-only scene graph 與 bounded software compositor。
- [ ] Mock AudioSink、AudioMixer policy simulation，不連接真實裝置。
- [ ] Design token renderer、AssetCatalog CAS adapter。
- [ ] Accessibility tree serialization 與 keyboard-only navigation tests。

P2 — Desktop Experience
- [ ] Shell、WindowManager、Workspace、通知、快速設定。
- [ ] 角色／吉祥物／動態桌布／主題系統與聲音語彙。
- [ ] TTS/STT provider adapters；麥克風權限與資料生命週期先定義。

P3 — Device Backends（獨立風險審查）
- [ ] DRM/KMS、GPU/Vulkan/OpenGL、Wayland 等顯示後端。
- [ ] ALSA/PipeWire 等音訊後端。
- [ ] 多顯示器、HDR、硬體加速、音訊裝置熱插拔。
- [ ] 只在專用 VM/硬體與明確批准後執行；不在日常主機試驗。

## 8. 第一階段驗收

- 所有資產引用都可 hash 驗證，無法載入時可選 fallback。
- Window/Scene/Theme/Audio Policy 有穩定 schema 與版本。
- UI 語意樹可獨立於像素輸出被檢查。
- Reduced Motion / high contrast / captions / mute 等政策可測試。
- 音訊混音政策以 Mock Sink 驗證，不需音訊裝置。
- 資源限制明確：最大 scene nodes、asset bytes、animation duration、voices、queue length。
- OS shell、AI assistant 與一般 App 使用同一套 Presentation API，不各自私有一套顯示／音訊管理。
- 本階段不以「能在實體螢幕出畫面」作為驗收，避免越過 A 級硬體保護邊界。

## 9. 本輪結論

Mainspace 現有 DisplayBroker/InputRouter 是可用的軟體骨架，但不能把它們誤認成完整桌面系統。下一步先建立跨視覺、音訊、美術、動畫、無障礙的 typed contract，再以 CPU compositor 與 Mock AudioSink 逐步驗證。


## 10. Graph Runtime vocabulary

`runtime/graph/model.py` now has dedicated NodeKind values for PRESENTATION_APP,
WINDOW, WORKSPACE, SCENE, WIDGET, SEMANTIC_NODE, THEME, DESIGN_TOKEN,
ART_ASSET, FONT, MATERIAL, MODEL_ASSET, ANIMATION, TIMELINE, AUDIO_ASSET,
AUDIO_SCENE, AUDIO_POLICY, INPUT_PROFILE, GESTURE_MAP, RENDERER,
AUDIO_BACKEND and ACCESSIBILITY_PROFILE.

Presentation relations include CONTAINS, RENDERS, STYLES, REFERENCES,
ANIMATES, EMITS, SPATIALIZES, RECEIVES_INPUT, EXPOSES_SEMANTICS,
SUBSTITUTES_FOR, LOCALIZED_AS, REQUIRES_CAPABILITY, USES_BACKEND,
AUTHORED_BY and LICENSED_UNDER. These are descriptive graph relations, not
implicit executable dependencies; they do not enter the resolver's hard
REQUIRES/USES/CALLS/LOADS closure. CAS metadata resolution was aligned with the
same filter so descriptive edges cannot accidentally pull theme/audio/render
nodes into an execution plan. This avoids accidentally starting an audio
backend or renderer merely because a scene references it.

## 11. P1 software reference — initial implementation

- `runtime/scene.py` adds a bounded semantic SceneGraph and deterministic
  DrawCommand list. It supports parent-relative geometry, inherited visibility
  and opacity, stable insertion order, content-hash asset accounting, node and
  depth limits. It does not rasterize pixels or call a display backend.
- `runtime/audio.py` adds AudioMixer + MockAudioSink. It simulates mute,
  master gain, bounded voices, priority preemption, speech ducking and release.
  It does not open ALSA/PipeWire/PulseAudio or any physical device.
- Scene and audio policy tests are deterministic software-only tests. They do
  not validate visual fidelity, acoustic quality, latency or hardware behavior.
- Remaining P1 work: actual CPU rasterizer, clipping/transforms, text shaping,
  color management, asset CAS loader, semantic tree export/navigation, audio
  stream format/timing model and robust device-independent lifecycle API.


## 12. OS 優先級與顯示自持（新增架構約束）

Mainspace 的服務級資源優先順序為：**OS critical path > Presentation continuity > ordinary applications**。這不是讓所有 OS 背景工作無條件壓過顯示；OS 工作必須分級，只有排程、記憶體安全前進、IPC/control plane、安全與必要故障處理等 critical path 可使用緊急保留資源。非關鍵 OS 維護工作不得無限期餓死顯示。

Presentation 優先級低於 OS，但必須具有不可任意剝奪的最低自持能力：保留最後有效畫面／Scene state、系統自有 fallback surface、compositor/input recovery 的最低 CPU/記憶體/佇列預算；應用停止送幀時不能連帶清空整個桌面。壓力下依序限制一般應用、背景工作、動畫／模糊／高解析資產等可選效果，最後才降低顯示刷新率或品質；不可讓單一 App 控制 compositor critical path。

具體服務分類、壓力狀態機、優先權反轉防護、驗收條件與 Linux 短暫黑屏的診斷界線，見 `docs/SYSTEM_RESOURCE_PRIORITY_AND_PRESENTATION_CONTINUITY.md`。此要求目前是架構規格，尚無 OS scheduler/compositor/device integration；last-known-good state 的軟體契約也不代表實體顯示鏈路在 GPU reset/modeset 時一定不黑屏。


## 13. P1–P3 resource continuity software models

- `runtime/resource_priority.py` provides a deterministic pressure-state arbiter. It consumes explicitly supplied synthetic metrics, applies entry/exit hysteresis, and emits advisory service-class budgets. It does not read host metrics or alter OS scheduling.
- `runtime/presentation_supervisor.py` retains each application's last-known-good SceneFrame, owns system shell/fallback descriptors, bounds pending submissions, and freezes ordinary app frame updates under STATIC policy. It is a state model, not a pixel compositor.
- `runtime/frame_scheduler.py` schedules synthetic work by OS-critical → presentation-control → app priority, deadline and stable tie-breakers. It classifies expired, missed and deferred work, coalesces pending app frames by generation, and models priority inheritance for bounded lock critical sections.
- Focused regression across P1/P2/P3: 42 passed. These tests do not validate a real scheduler, mutex implementation, compositor, display driver, GPU or monitor.
- Next: P4 injected metrics-provider and dry-run decision stream, initially using synthetic/replay samples only.


## 14. P6a — CPU-only geometry rasterizer

- runtime/rasterizer.py adds a bounded in-memory RGBA8 premultiplied surface and solid-color rectangle rasterizer.
- Supports stable z-order, source alpha/opacity compositing, per-command clip rectangles, affine translation/scale/rotation through inverse mapping, and pixel-center coverage.
- SceneNode/DrawCommand now optionally carry solid fill colors; render_scene() connects SceneFrame to the rasterizer.
- Explicit limits cover surface width/height/pixels/output bytes/peak working bytes, command count and estimated pixel operations; peak memory accounts for the mutable render buffer plus immutable output copy. Work is preflighted before output buffer allocation.
- Asset-backed SceneFrame commands fail explicitly until a decoder exists; the rasterizer never silently substitutes or pretends to render image bytes.
- No antialiasing, text shaping, font rasterization, image decoding, gradients, shadows, color management, HDR, display/GPU backend or physical output.
- Focused Presentation/Graph/P1–P6a regression: 157 passed. This proves deterministic Python pixel-buffer behavior only, not visual quality or hardware display continuity.

## 15. Spatial Desktop — persistent workspace shell (SPECIFIED)

docs/MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md defines a Mainspace OS spatial desktop based on the user's sketch: workspace canvas, conversation history/input, contextual fading, minimizable application work nodes, Start/workspace entry and persistent system state.

The design is decomposed into WorkspaceCanvas, SystemRail, ContextDock, ConversationHistory, ConversationComposer, ApplicationSurface, AppCapsule, FocusAttentionController, WorkspaceNavigator, AccessibilityInputAdapter, Spatial Start and Theme/Art/Motion/Sound. These are logical components and ownership boundaries, not yet separate packages or processes.

Conversation Timeline uses a vertical chronological history, a semantic Timeline Rail and a viewport-only fade boundary; the composer remains a separate stable input surface. Spatial Start uses the two diagonal strokes of an X as two application navigation axes. Each axis has upper/lower pointer hit branches; hovering any branch raises its entire axis and recesses the other. The crossing center and pointer positions outside both hit regions are neutral/equal-depth states. The wheel scrolls along the pointer-selected axis. The four arms are hit regions for two axes, not four axes; depth is a focus cue, not a third Z axis. Hit geometry and logical application positions remain stable during the visual depth transition.

Normative boundaries:
- OS-owned SystemRail/SystemOverlay cannot be covered or impersonated by ordinary apps.
- Focus/opacity is presentation state only; it never changes process priority, trust or capability.
- Minimize/hide/suspend/terminate are distinct lifecycle states.
- History and Composer are separate surfaces; AI context access requires explicit policy.
- Conversation Timeline fade changes viewport presentation only; it never deletes/reorders history or hides focus/selection/editing state.
- Spatial Start pointer hit regions choose the active X-stroke axis; crossing center is neutral, hit geometry is stable, and the non-active axis remains visible and available.
- Reduced motion, high contrast, reduced transparency, semantic navigation and keyboard access are first-class.
- Under pressure, degrade decorative motion/blur/high-resolution assets before system state, input recovery or last-known-good presentation.
- Generated concept art is not a production wallpaper, asset, pixel spec or implementation shortcut.

W4.10a defines this cross-component shell contract after W4.9 P6b and W4.10 Theme tokens, before W4.11 WindowManager implementation. Conversation Timeline and Spatial Start interaction visuals are inputs to W4.17 Art Direction/Motion work, not generated assets. See plans/MAINSPACE_SPATIAL_DESKTOP_PLAN.md and plans/MAINSPACE_PRESENTATION_ART_PIPELINE_PLAN.md. No complete desktop shell or device backend is claimed.


## P6b — Scene clipping, asset decode, async loading, text and color

P6b extends the P6a CPU reference path in separately bounded slices. The source audit is recorded at `research/PRESENTATION_P6B_BOUNDARY_AUDIT_2026-12-06.md`; the execution order is `plans/MAINSPACE_PRESENTATION_P6B_PLAN.md`.

Current verified boundaries: SceneGraph propagates absolute position, visibility and opacity but not inherited clipping; the low-level RasterCommand already supports clipping, while SceneGraph→RasterCommand conversion does not pass a clip. AssetLoader remains synchronous raw-CAS loading with license/hash/encoded-byte checks and no decoder. Asset-backed scene commands fail explicitly in the software rasterizer. Text labels remain semantic metadata, not shaped glyphs. Manifest color-space metadata is not yet transformed by the rasterizer.

P6b.1 is implemented: `SceneNode.clip_children=False` opt-in clipping is propagated through nested scene ancestors, empty intersections prune descendants, and `DrawCommand.clip` is forwarded to the existing CPU rasterizer clip path. Default overflow behavior and positional constructor compatibility remain unchanged. The P6b.1 selected presentation regression suite passed 79 tests.

P6b.1 acceptance: **79 selected pure/in-memory tests passed**. P6b.2 is implemented in `runtime/asset_decode.py`: an injected `AssetDecoder` protocol, immutable request/result, and encoded/decoded dimensions/pixels/bytes/frames/metadata budgets. `AssetDecodeService` rechecks license, media allowlist, byte length, SHA-256 and manifest dimension/color-space claims before accepting output. Only fake decoders are used; PNG/JPEG/WebP are the initial allowed media identifiers, SVG is excluded, and no native codec is present. Decoder output remains unpremultiplied RGBA8; color conversion is deferred. The selected asset/decode suite passed 27 tests.

P6b.3.1 is implemented in `runtime/asset_async.py::AssetAsyncCoordinator`: bounded/coalesced asset jobs and consumer leases, scene-generation fencing with a bounded 1,024-slot registry, explicit `forget_scene()`, encoded/decoded reservations, deterministic cooperative worker start/step/cancel, per-tick byte/step limits, rotating fairness, zero-budget no-op, decoder output validation and explicit pending/failed/cancelled/stale fallbacks. Admission is preflighted before job/lease publication; failure does not consume a new scene slot. Final lease release retires work and releases retained pixels; failure cancels a running worker and releases reservations. `AssetPumpReport.completed_jobs` reports only new completions in that pump. Fake-worker/fake-decoder focused async tests passed 27; expanded selected Presentation/resource-budget tests passed 185. A separate focused asset/decode/loader run passed 74 and a nine-file Presentation/resource-priority run passed 159. The coordinator does not itself alter SceneGraph or PresentationSupervisor; preserving the OS last-known-good frame remains the rendering caller's responsibility. P6b.4 is accepted in `runtime/text_shaping.py` and specified in `docs/TEXT_SHAPING_CONTRACT.md`: logical TextRun, font-manifest/license checked fallback chain, source-clustered GlyphRuns, ShapedText multi-run partition, language/script/direction/features, and bounded input/glyph/run/output/work/font metadata. The 31-test focused suite and 216-test expanded P6b/Presentation/resource-budget suite passed. The shaper is injected/fake only; `TextShapeService.shape()` is synchronous and must be scheduled off the frame-critical path in P6b.6. P6b.5 is next: color management interface; P6b.6 bounded integration. No physical display, GPU, native codec, production font engine, ICC profile, kernel or hardware integration is claimed.


P6b.4 text shaping contract is implemented in `runtime/text_shaping.py`. `TextRun` preserves logical source text/hash and explicit script/language/direction/features; `FontFaceRef` binds to a license-checked font `AssetManifest`; the injected `TextShaper` returns `ShapedText` containing one or more font-selected `GlyphRun` segments. Segments partition the complete source string in logical order, while glyphs within each segment may use provider-defined visual order for RTL. Cluster coordinates are Unicode scalar half-open ranges. Input/output budgets cover UTF-8 bytes, scalar/glyph/run counts, fallback fonts, font bytes/metadata, output accounting and reported work units. The fake-shaper focused suite passed 31; expanded P6b/Presentation/resource-budget suite passed 216. This is not a font parser, bidi paragraph engine, grapheme segmenter, rasterizer or native shaping backend. P6b.5 is next: validated color-space identifiers, alpha/premultiplication semantics and deterministic CPU reference transforms; P6b.6 remains bounded integration.


P6b.5 adds `runtime/color_management.py` with explicit sRGB/linear-sRGB/Display-P3/linear-Display-P3 identifiers, immutable RGBA8 `ColorBuffer`, straight versus linear-light-premultiplied alpha semantics, an injected `ColorTransformer` contract, bounded `ColorTransformService` and deterministic D65 CPU reference. Conversion order is transfer decode → linear unpremultiply → XYZ primaries conversion → destination gamut clip → linear premultiply → transfer encode; alpha is preserved. The focused color suite passed 22 tests; the expanded P6b/Presentation/resource-budget suite passed 238. Existing `SoftwareRasterizer` was not changed: its byte-domain `_premultiply()`/`_blend()` path is not linear-light compositing. P6b.6 must migrate PixelSurface color-space/alpha metadata and blend behavior together. No ICC/HDR/display/GPU/kernel/hardware integration is claimed.


P6b.6.1 adds exact `AssetRef`→`AssetManifest` resolution and `PresentationAssetPreparer`. `AssetRef.version` is optional for legacy callers; absent versions resolve only when `(asset_id, content_hash)` uniquely identifies one manifest. Frame preparation owns per-node async leases, fences scene generations and converts READY unpremultiplied decoded pixels into linear-sRGB/linear-premultiplied working buffers. Unknown color spaces and failures become explicit bounds/clip/opacity/z/alt-text-preserving fallbacks; STALE is never publishable. The focused pipeline suite passed 18 tests; the expanded P6b/Presentation/resource-budget matrix passed 256. This layer does not submit to PresentationSupervisor or rasterize images; pending frames must remain out of the presented slot. P6b.6.2 is next: linear-sRGB PixelSurface and image blit/blend migration.


P6b.6.1 adds exact `AssetRef`→`AssetManifest` resolution and `PresentationAssetPreparer`: per-node async leases, generation fencing, bounded cooperative pumping, and conversion of READY decoded RGBA8 into linear-sRGB/linear-premultiplied working buffers. Frame admission is capped at 256 assets and 16 MiB prepared RGBA by default. Coordinator capacity backpressure is explicit and does not advance scene generation or stale the last admitted frame; same-asset generation swaps attach the new lease before retiring old leases. Duplicate frame node IDs are rejected. PENDING, STALE and BACKPRESSURED frames are not publishable. P6b.6.2 next migrates PixelSurface metadata, image blit and linear-light blending; supervisor last-known-good/resource lease handoff remains P6b.6.4.


## Linear working surface (P6b.6.2)

The CPU reference `PixelSurface` stores quantized RGBA8 in linear-sRGB with linear-premultiplied alpha. Solid fill/background inputs are interpreted as straight-alpha sRGB and transfer-decoded before compositing. Prepared image buffers must already declare linear-sRGB and linear-premultiplied alpha; the rasterizer does not guess or re-decode them. Source-over blending occurs in linear light. The surface is not display-ready sRGB: a future output stage must transform it to the target display space. This bounded 8-bit CPU model is not HDR/floating-point rendering and does not imply a real compositor or display backend.


## Text and semantic scene handoff (P6b.6.3)

Scene compilation preserves each node's immutable semantic node and optional validated shaped-text result plus text style metadata. A trusted injected `GlyphMaskProvider` produces bounded single-channel coverage masks keyed by exact font asset ID/version/hash and glyph ID. The CPU rasterizer consumes prepared masks, applying scene clipping, opacity and z-order, and composites in linear-sRGB premultiplied space. Provider output is validated after return; this interface is not a sandbox and does not bound allocations made internally by an untrusted provider. Native font parsing/rasterization, OS text services and full accessibility traversal remain out of scope.


## Frame/resource lease handoff (P6b.6.4)

The in-process PresentationSupervisor can coordinate an optional PresentationAssetPreparer. Candidate frames receive isolated generation-scoped asset lease identities so their admission does not fence the currently visible frame. Pending/backpressured/stale candidates cannot replace last-known-good. Only fully READY candidates can commit; READY_WITH_FALLBACK is rejected while preserving last-known-good and recording fallback diagnostics. Promotion publishes the replacement frame and its immutable prepared-resource view before releasing the old active lease set. Coalesced candidates, STATIC policy, app stall/failure and explicit close release only the candidate resources they own; active resources remain pinned until replacement or close. Asset fallback diagnostics remain attached to app presentation state. This is a lifecycle/ownership model only: it does not render or scan out pixels, provide GPU fences, or guarantee physical monitor continuity.


## Bounded P6b integration acceptance (P6b.6.5)

The CPU/in-memory integration matrix exercised 1,200 sequential frame generations, 1,000 candidate coalesces, running-candidate cancellation, cross-application shared AssetKey ownership, partial-admission rollback and handoff of the active immutable prepared-asset mapping into `SoftwareRasterizer.render_scene()`. The selected 12-file regression matrix passed 239 tests. Logical steady-state accounting remained one active lease/job/scene slot after commit and returned to zero on application close. This is coordinator accounting under deterministic fake workers, not process RSS/native allocator or concurrent execution evidence. No native codec/font, GPU/display/driver/kernel/VM/hardware integration is claimed. W4.9 P6b CPU/in-memory reference work is closed; Theme/Design System work is sequenced separately under W4.10.


## W4.10 Theme / Design Token schema and resolver (2026-12-06)

`docs/THEME_DESIGN_TOKEN_CONTRACT.md` specifies the first Theme manifest/token contract: immutable theme/token identity and versions, semantic roles, bounded typed values, explicit color-space/alpha semantics, logical-pixel typography/geometry, exact AssetManifest references, fallback policy and authority boundaries.

A2 adds `runtime/theme.py` as a pure-data/in-memory implementation: bounded canonical JSON parsing, strict schema/value validation, required-feature/runtime-contract checks, fallback type/role/cycle/depth validation, and immutable `ResolvedThemeSnapshot`. Its selected suite is `tests/test_theme.py` (31 passed). It does not load CAS assets, integrate a native font engine, adapt SceneNode/DrawCommand, install/switch themes, or render a preview. Color/Typography/Geometry adapters remain W4.10-A3; motion/state semantics remain A4; CPU preview and last-known-good theme replacement remain A5.

The separate W4.10b proposal defines ordinary-user, expert and engineer entry layers with matching documentation entrypoints. These layers alter progressive disclosure and information density only; they do not grant capabilities or change trust, permissions, focus, process/resource priority or system recovery ownership.


W4.10-A3 adds `runtime/theme_adapters.py`: semantic color tokens project through `ColorTransformService` to the existing sRGB/straight RGBA8 `SceneNode` contract; typography tokens resolve exact font identities through an injected provider and create the existing `TextRun`; geometry tokens remain `logical_px` and adapt to `Rect` without device-scale inference. The explicit selected regression suite (Theme resolver/adapters, color, text shaping, SceneGraph/clipping) passed 117 tests. Legacy constructors remain unchanged. See `records/W4_10_A3_THEME_TOKEN_ADAPTERS_ACCEPTANCE_2026-12-06.md`.


W4.10-A4 adds deterministic, bounded Theme motion/state semantics. `ThemeMotionAdapter` resolves normal motion or explicit Reduced Motion (`instant`, `static`, bounded `fade`) into a data-only plan; it does not schedule animation. `state-v1` covers focus, selected, pressed, disabled, loading, warning, error, recovery and OS-owned-critical. Each state carries a localization/accessibility label key, non-color cue(s), severity and announce policy. `ThemeStateAdapter` describes presentation semantics only; it cannot establish actual focus, trust or OS ownership. The selected seven-file regression matrix passed 144 tests. See `records/W4_10_A4_MOTION_AND_STATE_SEMANTICS_ACCEPTANCE_2026-12-06.md`.


W4.10-A5 adds `runtime/theme_preview.py`, a bounded CPU/in-memory preview harness. It resolves Theme color/state/motion adapters into a fixed SceneGraph and uses the existing SoftwareRasterizer for deterministic light/dark/high-contrast fixtures. Reduced Motion must not change preview geometry/pixels. Existing PresentationSupervisor tests cover immutable theme-version frame promotion and stale/backpressure/LKG behavior. A ten-file explicit regression matrix passed 209 tests. Fake font-provider/shaper tests cover exact identity and advance overflow metrics only; no actual glyph rasterization, wrapping, native font/assets, UI accessibility, WindowManager, GPU/display or hardware is included. See `records/W4_10_A5_CPU_THEME_PREVIEW_ACCEPTANCE_2026-12-06.md`.
