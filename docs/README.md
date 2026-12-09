# 架構規格（Architecture Specifications）

> **參考資料統一入口：** [MAINSPACE_REFERENCE_CATALOG.md](MAINSPACE_REFERENCE_CATALOG.md) 集中列出外部 AI 專案、產品／平台、Mainspace 內部交互與應用設計基線、可參考項目、取捨與研究狀態。新增參考來源先登錄該目錄；不要在多份 MD 重複維護參考清單。

本目錄保存已選定或正在收斂的子系統架構、邊界與設計契約。規格描述「系統應如何工作」，不代表所有內容都已實作。

- `SPATIAL_ACCESSIBILITY_AND_PRIVACY_CONTRACT.md` — W4.10a-E semantic tree/navigation parity、privacy classification、consent stages、redaction 與 revocation contract。
- `SPATIAL_DESKTOP_CROSS_CONTRACT_GATE_REVIEW.md` — W4.10a A1–I normalized owner matrix、cross-contract traceability、gate findings、maturity 與 W4.11 release decision（BLOCKED）。
- `SPATIAL_VISIBILITY_AND_MOTION_POLICY.md` — W4.10a-D visibility/opacity/contrast、attention、motion、Reduced Motion/Transparency、pinning 與 resource-pressure degradation policy。

## 參考來源總目錄

- [MAINSPACE_REFERENCE_CATALOG.md](MAINSPACE_REFERENCE_CATALOG.md) — 外部 AI 專案、IDE/Office/Creative Agent 產品基線，以及 Graph Text、Spatial Desktop、Conversation Timeline、InteractionScene、Presentation、Drawing 等 Mainspace 內部交互／應用設計參考。

## 子系統規格

- [GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md](GRAPH_NATIVE_APPLICATION_ARCHITECTURE.md) — Graph-native Application、typed relations、ExecutionPlan、CAS catalog、lazy loading、Registry、Runtime lease 與 Supervisor。
- [GRAPH_TEXT_ARCHITECTURE.md](GRAPH_TEXT_ARCHITECTURE.md) — AI 原生 Graph Text、bounded read/write、來源／版本追溯，以及人類 Reading/Outline/Graph/Compare/Provenance 閱讀與編輯介面。
- [THEME_DESIGN_TOKEN_CONTRACT.md](THEME_DESIGN_TOKEN_CONTRACT.md) — Theme manifest、semantic token identity/type/role、bounded values、fallback、asset provenance 與 authority boundaries（W4.10-A1 SPECIFIED；A0–A5 schema/adapters/CPU preview ACCEPTED）。
- [PRESENTATION_SYSTEM_ARCHITECTURE.md](PRESENTATION_SYSTEM_ARCHITECTURE.md) — Display、Window、Workspace、Scene Graph、Compositor、Art/Asset、Theme、Animation、Audio、Input、Accessibility 與 Presentation Supervisor。
- [OWNER_MUTATION_GATE_PROTOCOL.md](OWNER_MUTATION_GATE_PROTOCOL.md) — W4.15-A3.12.41 Gate Protocol v2 caller-facing typing、mandatory admission/context lifetime 與原子 close quiescence；Graph/Frame integration remains gated。
- [MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md](MAINSPACE_SPATIAL_DESKTOP_EXPERIENCE.md) — 空間式 OS 桌面與互動語意。
- [SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md](SPATIAL_COMPOSITION_COORDINATE_AND_OWNERSHIP_CONTRACT.md) — W4.10a-A1 SystemRail/SystemTray、通知 ownership、logical coordinate、responsive profile 與 component owner 契約。
- [SPATIAL_STATE_AND_FOCUS_CONTRACT.md](SPATIAL_STATE_AND_FOCUS_CONTRACT.md) — W4.10a-B 正交 workspace/overlay/focus/attention/lifecycle state、focus arbitration/restoration 與失效回退語意契約。
- [SPATIAL_CONVERSATION_TIMELINE_CONTRACT.md](SPATIAL_CONVERSATION_TIMELINE_CONTRACT.md) — W4.10a-H Timeline/Composer canonical ownership、時間序列、fade/virtualization、IME、privacy/accessibility/continuity 語意契約。
- [SPATIAL_START_NAVIGATOR_CONTRACT.md](SPATIAL_START_NAVIGATOR_CONTRACT.md) — W4.10a-I Spatial Start X 雙軸／四分支、軸景深、wheel、activation/focus、Start Folder/SystemTray 與多模態導航語意契約。
- [SPATIAL_COMPONENT_CONTRACTS.md](SPATIAL_COMPONENT_CONTRACTS.md) — W4.10a-C 組件 canonical owner、輸入輸出、lifecycle、error/fallback、capability 與依賴方向契約。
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

- SPATIAL_DESKTOP_TEST_AND_ACCEPTANCE_MODEL.md — W4.10a-G A–F traceability、invariants、fault injection、test maturity、upstream regression allowlist 與安全界線。

- `SPATIAL_CANONICAL_OWNER_MATRIX.md` — W4.10a canonical state-domain owner matrix, surface/source-state separation, input routing authority and atomic composition-generation transaction.

- `WINDOW_MANAGER_ARCHITECTURE_CONTRACT.md` — W4.11-A canonical WindowManager ownership, orthogonal state, logical geometry, focus integration, restoration, failure behavior and G1/G2 acceptance oracles.
- `WINDOW_MANAGER_G2_REPLAY_MODEL.md` — W4.11-C fake-owner topology, deterministic ordering, acknowledgement, rollback and G2 evidence boundaries.
- `WINDOW_MANAGER_RUNTIME_RELEASE_GATE.md` — W4.11-D0 static source findings, canonical owner topology, capability IDs, runtime allowlist and release blockers.
- `WINDOW_MANAGER_D2_RUNTIME_SCOPE.md` — W4.11-D2A exact bounded in-process runtime API, serialization and implementation/test allowlist.
- `WINDOW_MANAGER_OWNER_INTEGRATION_READINESS.md` — W4.11-D2C canonical owner readiness matrix, missing service implementations and integration dependency order.
- `SPATIAL_OWNER_CONTRACT_EXTRACTION_SCOPE.md` — W4.11-D3A0 shared identity/projection type extraction, import direction, compatibility and exact D3A1 allowlist.
- `SPATIAL_OWNER_CONTRACTS.md` — W4.11-D3A1 neutral `spatial/1` immutable identity/projection values and canonical owner boundaries.
- `WORKSPACE_SERVICE_SCOPE.md` — W4.11-D3B0 canonical Workspace ownership, bounded create/select/reorder scope and close/delete exclusion.

- WORKSPACE_SERVICE_ARCHITECTURE.md — W4.11-D3B1 bounded canonical Workspace owner, immutable snapshot, capability decisions and selection acknowledgements.

- DISPLAY_MAPPING_PROVIDER_SCOPE.md — W4.11-D3C0 logical DisplayMapping owner, generation/safe-inset contract and D3C1 exact software-only allowlist.

- DISPLAY_MAPPING_PROVIDER_ARCHITECTURE.md — W4.11-D3C1 canonical logical mapping owner, immutable snapshots, safe-area geometry and generation/replay semantics.

- CAPABILITY_POLICY_OWNER_SCOPE.md — W4.11-D3D0 canonical PolicyModule authority, exact grant semantics, generation fencing and D3D1 allowlist.

- CAPABILITY_POLICY_OWNER_ARCHITECTURE.md — W4.11-D3D1 canonical PolicyModule grant authority, typed consumer adapter and generation/revocation semantics.

- FOCUS_POLICY_OWNER_SCOPE.md — W4.11-D3E0 FocusPolicy owner boundary, WindowRef-only target gap, Shell focus targets and D3E0A prerequisite.

- FOCUS_TARGET_CONTRACT_EXTENSION_SCOPE.md — W4.11-D3E0A FocusTarget/FocusScope shared contract extension scope, additive neutral types and D3E0B allowlist.

- FOCUS_POLICY_ARCHITECTURE.md — W4.11-D3E1 global keyboard-focus owner, target eligibility, scope arbitration, restoration, bounded replay and integration boundaries.

- SHELL_COMPOSITION_COORDINATOR_SCOPE.md — W4.11-D3F0 static source findings, canonical Shell composition owner boundary, transaction/ack gap and D3F0A/D3F0B/D3F1 sequencing.
- SHELL_COMPOSITION_TRANSACTION_CONTRACT_SCOPE.md — W4.11-D3F0A transaction/ack schema, full-snapshot derivation, single-display freshness, replay, atomicity and D3F0B exact allowlist.
- SPATIAL_OWNER_CONTRACTS.md — neutral immutable owner contracts, including the additive shell-composition/1 transaction and acknowledgement values.
- SHELL_COMPOSITION_ARCHITECTURE.md — W4.11-D3F1 bounded in-process Shell Composition owner, complete per-display candidate derivation, fingerprint/replay/atomic promotion and explicit integration boundaries.
- APP_LIFECYCLE_WINDOW_ADAPTER_SCOPE.md — W4.11-D3G0 static source findings, lifecycle-only Supervisor export, AppInstanceRef generation/revision fencing and exact D3G1 allowlist.

- APP_LIFECYCLE_WINDOW_ADAPTER_ARCHITECTURE.md — W4.11-D3G1 bounded Supervisor lifecycle export, generation/revision event protocol, replay/reset behavior and caller-driven WindowManager boundary.

- `CROSS_OWNER_INTEGRATION_SCOPE.md` — W4.11-D3H0 accepted static owner inventory, independent revision/lock domains, caller sequencing, failure/reset semantics and exact D3H1 integration-harness allowlist.

- `SPATIAL_CROSS_OWNER_INTEGRATION_ARCHITECTURE.md` — W4.11-D3H1 synchronous single-caller harness topology, real-owner propagation, replay/failure recovery and explicit non-goals.
- `WINDOW_MANAGER_INTEGRATED_ACCEPTANCE_READINESS.md` — W4.11-E0 source/test inventory, maturity boundaries, privacy/accessibility blockers and exact E1 regression allowlist.
- `ACCESSIBILITY_RUNTIME_SCOPE.md` — W4.12-A0 accepted static owner map, semantic-tree/privacy boundaries and exact A1 documentation allowlist.
- `ACCESSIBILITY_SEMANTIC_TREE_CONTRACT.md` — W4.12-A1 semantic-tree/1 identity, immutable snapshot, cursor/action/event, privacy-filtered publication and quota contract.

- `ACCESSIBILITY_SEMANTIC_TREE_MODEL.md` — W4.12-A2 immutable in-memory semantic tree model, validation/replay semantics, quotas and explicit privacy/navigation/action non-goals.

- `ACCESSIBILITY_TREE_OWNER_SCOPE.md` — W4.12-A3.0 source-owner API audit, privacy publication gate, A3.1 exact allowlist and acceptance matrix.

- `ACCESSIBILITY_TREE_OWNER_ARCHITECTURE.md` — W4.12-A3.1 bounded in-process semantic tree owner, typed provider registry, privacy gate, freshness and atomic promotion.
- `ACCESSIBILITY_NAVIGATION_CURSOR_SCOPE.md` — W4.12-A4.0 cursor/focus/input/action/audio owner boundaries and exact A4.1 allowlist.
- `ACCESSIBILITY_NAVIGATION_ARCHITECTURE.md` — W4.12-A4.1 bounded in-process cursor owner, deterministic traversal, snapshot rebase, replay and authority boundaries.
- `ACCESSIBILITY_ASSISTIVE_ACTION_SCOPE.md` — W4.12-A5.0 target-owner action API inventory, revalidation boundaries and exact A5.1 allowlist.
- `ACCESSIBILITY_ASSISTIVE_ACTION_ARCHITECTURE.md` — W4.12-A5.1/A5.3 bounded action bridge, exact WindowRef resolver and in-process WindowManager ACTIVATE adapter.
- `ACCESSIBILITY_WINDOW_ACTIVATION_ADAPTER_SCOPE.md` — W4.12-A5.2 exact WindowRef resolver source, WindowManager/Policy adapter feasibility and A5.3 allowlist.
- `ACCESSIBILITY_ASSISTIVE_OUTPUT_SCOPE.md` — W4.12-A6.0 AnnouncementIntent/Theme/Audio/Privacy API boundary and A6.1 exact allowlist.
- `ACCESSIBILITY_ANNOUNCEMENT_ARCHITECTURE.md` — W4.12-A6.1 bounded STATIC_PUBLIC AnnouncementIntent queue and read/ack contract.
- `ACCESSIBILITY_INTEGRATION_ACCEPTANCE_SCOPE.md` — W4.12-A7.0 test-only multi-owner integration boundary, 13 scenarios and A7.1 allowlist.
- `ACCESSIBILITY_INTEGRATION_ACCEPTANCE_ARCHITECTURE.md` — W4.12-A7.1 deterministic in-process multi-owner acceptance, test topology, evidence and explicit non-goals.
- `ACCESSIBILITY_READINESS_AND_GAPS.md` — W4.12-A7.2 final maturity decision, traceability, residual gates G1–G10 and post-W4.12 dependency recommendations.
- `INPUT_ROUTER_SCOPE.md` — W4.13-A0 static owner/source review, legacy conflicts, frozen routing precedence, input/1 requirements and A1–A4 gates.
- `INPUT_EVENT_CONTRACT.md` — W4.13-A1 immutable normalized input/1 event/device/stream/receipt contract, payload bounds, privacy and hardware-research handoff.
- `INPUT_ROUTER_A2_OWNER_SCOPE.md` — W4.13-A2 exact pure-owner responsibilities, route/capture boundary, lifecycle/replay/queue rules and implementation allowlist.
- `INPUT_ROUTER_OWNER_ARCHITECTURE.md` — W4.13-A2.1 bounded pure in-memory InputRouter owner, generation/replay/stream/capture/queue semantics and explicit non-goals.
- `INPUT_HARDWARE_RESEARCH_R1.md` — versioned upstream Linux input/HID/evdev/libinput/Bluetooth/XKB/IME research, dependency map, modality gaps and W4.13-A3.0 gate.
- `INPUT_ROUTER_A3_ADAPTER_SCOPE.md` — static owner-adapter scope review, cross-owner snapshot gaps, hit-test/provider-auth blockers and modality readiness.
- `INPUT_ROUTER_A3_1_SHARED_CONTRACT_SCOPE.md` — W4.13-A3.1 input/2 provenance, resync, seat, generic hit-test and provider-auth contract decisions; implemented by A3.1.1, next A3.2.0 adapter scope gate.
- `INPUT_ROUTER_OWNER_ARCHITECTURE.md` — W4.13-A2.1 bounded Input/1 Router reference plus A2.1.1 additive, lossless Input/2 stream-cancellation control; Input/1 ABI remains unchanged.
- `INPUT_ROUTER_A3_2_ADAPTER_SCOPE.md` — A3.2.0 accepted static/API adapter review; freezes input-router-projection/1 sidecar and staged projection → seat owner → interaction scene owner → synthetic adapters.
- `SEAT_INPUT_STATE_OWNER_SCOPE.md` — W4.13-A3.2.2.0 accepted scope plus A3.2.2.1 implementation outcome: bounded seat state owner, baseline/resync/fence semantics, touch-generation limitation and explicit non-goals.
- `SEAT_INPUT_STATE_FENCE_DELIVERY.md` — W4.13-A3.2.2.2 accepted fence delivery/acknowledgement: monotonic read high-water, contiguous emitted-fact prefix ack, safe reclamation and post-shutdown draining.
- `SEAT_INPUT_STATE_GENERATION_HIGHWATER.md` — W4.13-A3.2.2.3 accepted non-evictable provider/device/stream generation high-water; exact ProviderRef/DeviceRef keys, 128/256 identity caps, trust-class generation binding and fail-closed backpressure.
- `TARGET_OWNER_GENERATION_PROJECTION.md` — W4.13-A3.2.1.1 accepted generation-domain correction: spatial target-object generation remains in the v2 sidecar; legacy A2.1 owner_generation/source_revision come from the exact target-owner stamp.
- `INTERACTION_SCENE_OWNER_SCOPE.md` — W4.13-A3.2.3.0 accepted static scope/API: trusted surface catalog, semantic z-order/occlusion, separate spatial modal policy, DisplayLogical-only first wave, capture/contact bindings and target-generation correction dependency.
- `INTERACTION_SCENE_OWNER_ARCHITECTURE.md` — W4.13-A3.2.3.1 accepted bounded in-process owner: exact scene publication, hit testing, target-owner stamps, pointer/touch bindings, mapping retirement and acknowledged fences; 41 focused tests.
- `INTERACTION_SCENE_ADAPTER_TRANSACTION_SCOPE.md` — W4.13-A3.2.3.2 static scope and A3.2.3.3 implemented pointer/touch prepare, preview and exact commit seam; 45 focused tests, 270 selected regressions.
- `INPUT_ADAPTER_IMPLEMENTATION_SCOPE.md` — W4.13-A3.2.4.0 readiness review and A3.2.4.1 synthetic adapter coordinator implementation; exact retained state receipt, Router-first scene commit and deferred cancellation acknowledgement.
- `INPUT_PIPELINE_INTEGRATION_SCOPE.md` — W4.13-A3.3.0 accepted test-only integration boundary, 14-case acceptance matrix and A3.3.1 single-file allowlist.
- `APP_COMPATIBILITY_VALIDATION_PLAN.md` — W3/W4/W6/W7/W8 staged application compatibility validation: Mainspace native, Linux/Win32 adaptation, syscall translation, DBT, Wine-like, VM guest and hardware paths; specified, not yet executed.
- `STATE_CONTRACT_EXTRACTION_SCOPE.md` — proposed read-only inventory of cross-domain owner/identity/generation/revision/sequence/fence/provenance semantics; static review only, not scheduled or authorized.
- `PRODUCT_COMPETITIVENESS_AND_ECOSYSTEM_SURVIVAL_MODEL.md` — 比較應用內 AI Agent（IDE／Office／創意工具）、外部 AI + VM 與 Mainspace 原生路徑；整理領域語意、跨應用增量價值、生存／生態假設及可證偽指標；策略模型，非已驗證市場結論。
- `COMPOSITOR_INTEGRATION_CONTRACT.md` — W4.15-A1–A2.4 compositor 契約；A2.3 收斂為單視窗 CPU 座標／Raster 切片，A2.4 定義跨 Owner freshness gate 提案，A2.6 bounded single-window CPU reference 已接受，A3.0/A3.1 記錄多視窗與 system surface disposition；backend completion/recovery 與硬體仍 deferred。
- `COMPOSITOR_CROSS_OWNER_FRESHNESS_PROTOCOL.md` — W4.15-A2.4–A2.5 shared gate 協定、四個 Owner mutation inventory、FIFO lease、Presentation reservation/callback 邊界與實作驗收矩陣；A2.6 已接受 bounded in-process CPU single-window implementation。
- `COMPOSITOR_CROSS_DOMAIN_BINDING_CONTRACT.md` — W4.15-A3.1–A3.7 cross-domain source identity、Shell visual catalog/order、system surfaces、asset/glyph lifetime 與 CompositionBundle revision vector；§§12–19 為 A3.3 normative closure，§12.2 補 A3.7 frame-source capability。
- `COMPOSITOR_SHORT_GATE_TRANSACTION_CONTRACT.md` — W4.15-A3.12.1 short-gate compositor transaction contract design：capture/reserve、Gate 外計算、final revalidate/publish。
- `FRAME_PUBLICATION_AUTHORITY_CONTRACT.md` — W4.15-A3.7 AppInstance-issued frame source capability、per-instance frame_source_revision、immutable envelope 與單向依賴設計。
- `DEPENDENCY_CYCLE_MINIMAL_CUT_POLICY.md` — 通用依賴循環根因分析、最小 cycle core／cut、六維依賴驗證與階段收尾規則。
- `AI_PERSONAL_PAIRING_AND_CONTEXT_CONTINUITY_CONTRACT.md` — W5.0 個人使用的一對一 Personal AI 配對、跨對話 canonical context、模型切換、代理委派與多用戶隔離基礎契約。
- `PERSISTENT_SYSTEM_INSTANCE_AND_VIRTUALIZED_RESIDENCY.md` — 系統實例邏輯持續存在、頁面／資源虛擬化駐留、記憶體回收、checkpoint 與恢復；架構提案。
- `SYSTEM_AUTOSAVE_AND_CHECKPOINT_POLICY.md` — 系統週期自動保存：一般模式預設 30 分鐘、可調 10–60 分鐘；專家模式依驗證過的平台 Profile 設定。
- `DEMO_READINESS_AND_PROJECT_PLAN_AUDIT_2026-12-08.md` — Runnable Common-Application Demo 的成熟度、阻礙、依賴順序與驗收定義。
- `SHELL_CRITICAL_SURFACE_AUTHORITY_CONTRACT.md` — Shell critical/recovery/security surfaces 的 canonical authority、required manifest、trusted failsafe 與 LKG invalidation。
- `COMPOSITOR_AGGREGATE_RESOURCE_PROFILE_AND_MEASUREMENT_PLAN.md` — Compositor 同時存活 allocation/lease 盤點、量測程序與平台 Profile；不猜 aggregate cap。
- `PRE_DEMO_STANDING_AUTHORIZATION_POLICY.md` — Demo 前常規工作持續授權範圍與仍需獨立核准的操作。
- `W4_15_SHORT_GATE_DEPENDENCY_CUT_AND_E0_PROBE_DESIGN.md` — Short-Gate compositor 的無循環前置順序、E0 measurement-only Probe 與 target Profile 設計。
- `SHELL_VISUAL_CATALOG_AND_CRITICAL_MANIFEST_API_CONTRACT.md` — Shell 唯一視覺目錄權威、critical manifest/failsafe 同快照投影、InteractionScene input-only 邊界。
- `W4_15_SHELL_VISUAL_CONTRACT_AND_ASSEMBLY_LIFECYCLE_DESIGN.md` — 中性視覺契約、單一 assembly/lifecycle owner、exact Gate injection、Shell 原子發布與 InteractionScene 投影。
- `VISUAL_SURFACE_RUNTIME_CONTRACT_SCHEMA.md` — Neutral visual runtime 型別 schema、candidate/committed snapshot 分離、canonical fingerprint 與 profile-bound limits。
- `GRAPH_APPLICATION_LIFECYCLE_GATE_PHASE_CONTRACT.md` — W4.15-A3.12.17 Graph AppInstance lifecycle phases, mandatory revocation, callback/wait exclusion and FramePublicationAuthority ordering.
- `APP_INSTANCE_FRAME_SOURCE_CAPABILITY_AND_GATE_PROTOCOL.md` — W4.15-A3.12.19 capability identity/state/revision and FramePublicationAuthority consumer validation; A3.12.41 aligns Gate v2 context/close-quiescence semantics.
- `BOUNDED_INVOKE_COMPLETION_RECEIPT_AND_MANDATORY_DRAIN_PROTOCOL.md` — W4.15-A3.12.21 bounded per-instance INVOKE receipts, one coalesced mandatory drain service, exact-once accounting and STOP/close_all races.
- `GRAPH_LIFECYCLE_DRAIN_STOP_CLOSE_ALL_STATE_MACHINE.md` — A3.12.22 documentation-only reconciliation of STARTING cancellation, close ownership/completion, failure precedence, terminal receipts and close_all barrier.
- `GRAPH_LIFECYCLE_RECEIPT_OPERATION_TOKEN_AND_RESOURCE_CANCELLATION_SCHEMA.md` — W4.15-A3.12.24; neutral immutable schemas and bounded resource/cancellation contract; documentation-only, Runtime NOT READY.
- `GRAPH_LIFECYCLE_RESOURCE_PROFILE_AND_CALLBACK_TERMINATION_MEASUREMENT_PLAN.md` — W4.15-A3.12.25; source-grounded workload, callback cancellation/termination evidence and Gate v2 observability plan; no measurements or Runtime changes.
- `GRAPH_LIFECYCLE_CALLBACK_OBSERVATION_AND_GATE_MEASUREMENT_ADAPTER_CONTRACT.md` — W4.15-A3.12.27 non-authoritative bounded callback observation, public-only Gate adapter and isolated-target acceptance contract; design only.
- `GRAPH_CALLBACK_OBSERVATION_BOUNDED_BUFFER_AND_LOSS_ACCOUNTING_DESIGN.md` — W4.15-A3.12.29 fixed-capacity callback observation ring, non-waiting producers, independent atomic loss accounting and bounded host drain; implementation NOT READY.
- `GRAPH_CALLBACK_OBSERVATION_ATOMIC_LOSS_PRIMITIVE_AND_TARGET_COMPATIBILITY_REVIEW.md` — W4.15-A3.12.30 first-target atomic provider review; optional CPython native extension is preferred but not implemented.
- `GRAPH_OPTIONAL_NATIVE_PROBE_EXTENSION_BUILD_ABI_BOUNDARY.md` — W4.15-A3.12.31 optional native callback-observation provider packaging, CPython ABI, minimal API and reproducible-build boundary.
- `GRAPH_OPTIONAL_NATIVE_PROBE_API_BUILD_SURFACE_SOURCE_READINESS_REVIEW.md` — W4.15-A3.12.32 static review of the optional native probe API, actual Graph call sites and packaging/CI readiness.
- `GRAPH_PURE_PYTHON_OPTIONAL_NATIVE_PROBE_ADAPTER_AVAILABILITY_QUIESCENCE_CONTRACT.md` — W4.15-A3.12.33 pure-Python optional-provider enablement, availability, evidence and producer-quiescence contract.
- `GRAPH_PROBE_PRODUCER_ADMISSION_AND_LIFECYCLE_SHUTDOWN_SOURCE_READINESS_REVIEW.md` — W4.15-A3.12.34 source review of callback producer admission, Graph shutdown receipts and quiescence ordering.
- `GRAPH_LIFECYCLE_CALLBACK_TERMINAL_QUIESCENCE_PROOF_SCHEMA.md` — W4.15-A3.12.35 統一 Graph callback terminal receipts、close_all quiescence 與 Probe observer/ring/native provider finalization proof；docs-only，Runtime/Probe NOT READY。
- `GRAPH_CALLBACK_TERMINAL_PROOF_SOURCE_API_CONSISTENCY_REVIEW.md` — W4.15-A3.12.36 對照 Graph/Gate/Probe 實際來源，確認兩個 close race、缺失 receipts/canonical identity/Gate Protocol v2 與精確後續 allowlist；static review。
- `GRAPH_NEUTRAL_LIFECYCLE_SCHEMA_SOURCE_CONTRACT_RECONCILIATION.md` — W4.15-A3.12.37 統一 token/receipt/identity/uint64/resource-profile 規則，補上 factory 後 metadata 驗證失敗的 close 缺口；documentation-only。
- `GRAPH_LIFECYCLE_RESOURCE_PROFILE_AND_CALLBACK_TERMINATION_PREREQUISITES.md` — W4.15-A3.12.38 隔離量測目標、callback 終止、factory rollback 與資源交接前置條件；documentation-only。
- `OWNER_MUTATION_GATE_PROTOCOL_V2_SOURCE_API_READINESS_REVIEW.md` — W4.15-A3.12.39 Protocol v2 型別缺漏、mandatory waiter 與 close quiescence 來源審查；static review。
- `OWNER_MUTATION_GATE_MANDATORY_WAITER_AND_CLOSE_QUIESCENCE_CONTRACT.md` — W4.15-A3.12.40 mandatory admission/context lifetime、close 線性化與確定性測試契約。
- `OWNER_MUTATION_GATE_V2_GRAPH_INTEGRATION_READINESS_REVIEW.md` — W4.15-A3.12.42 獨立確認 Gate v2 已可供未來消費者使用；Graph lifecycle 整合仍受 callback、receipt、資源 Profile 與 E0 target 阻擋。
- `DISPOSABLE_E0_TARGET_AVAILABILITY_AND_CONTROL_PLANE_READINESS_REVIEW.md` — W4.15-A3.12.43 靜態盤點 E0 target、CI、cgroup 配額與 teardown 控制；結論 NOT READY。
- `DISPOSABLE_E0_TARGET_PROVISIONING_PROPOSAL_AND_AUTHORIZATION_PACKAGE.md` — W4.15-A3.12.44 比較 GitHub runner、CodeBuild、EC2；條件式建議台北區 EC2 disposable VM，實際 provisioning/no-op 仍須另行明確批准。
- `LOCAL_RUNNABLE_DEMO_SCOPE_AND_EXECUTION_REBASELINE.md` — 首個 Demo 改為本機、離線、bundled trusted NATIVE apps；雲端/E0 不再阻塞 Demo。
- `LOCAL_DEMO_APPLICATION_AND_WORKSPACE_CONTRACT.md` — W7.10-D1 首批 bundled app、capability、workspace confinement、localhost serialization 與 checkpoint 契約。
- `LOCAL_DEMO_COMPOSITION_ROOT_AND_HTTP_ADAPTER_DESIGN.md` — D2 composition root、CAS/Registry pin handoff、serialized localhost HTTP adapter 與啟停順序。
- `LOCAL_DEMO_BUNDLED_APPLICATION_REGISTRATION_AND_CAPABILITY_DESIGN.md` — D3 first-party Calculator/Editor/File Manager Graph registration, CAS/Registry, factory/context and capability design.
- `LOCAL_ACCOUNT_AUTHENTICATION_AND_PROVIDER_CREDENTIAL_ARCHITECTURE.md` — D6 local account/authentication, profile/pair ownership, OS SecretStore and Settings UI; D6.3 live vault acceptance remains a Demo release blocker; D6.4 bounded UI slice accepted.
- `LOCAL_ACCOUNT_RECOVERY_AND_LEGACY_IMPORT_CONTRACT.md` — D6.5.0 offline account recovery and copy-only legacy workspace import contract.
- `MAINSPACE_DEMO_RELEASE_DEFINITION.md` — Demo A/B/C release scope, cross-cutting gates, current blockers and evidence maturity rules; definition only, no release accepted.
- `MAINSPACE_DEMO_A_ACCEPTANCE_RUNBOOK.md` — clean-state manual Demo A acceptance sequence, expected outcomes, evidence bundle and recovery release gate; prepared, not executed.
- `D6_5_1_INSTALLATION_INSTANCE_LOCK_DECISION.md` — D6.5.1 single-server-per-canonical-state-root lock design, cross-platform mechanism, lifecycle and acceptance matrix; implemented and Linux-verified (bounded acceptance 2026-12-09), Windows/macOS execution pending.
