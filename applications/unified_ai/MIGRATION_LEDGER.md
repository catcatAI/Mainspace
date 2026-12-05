# Unified AI Mainspace — Migration Ledger

本帳本只記錄已檢視的來源單位與決策。未記錄項目一律視為 UNREVIEWED。

| Source unit | Source path | Status | Mainspace destination | Decision / evidence |
|---|---|---|---|---|
| Repository architecture | README.md, AGENTS.md, apps/backend/pyproject.toml | OBSERVED | Mainspace application graph | 不搬原版 monorepo、規範或依賴樹 |
| Unified engine research | docs/03-technical-architecture/UNIFIED_AI_ENGINE.md | OBSERVED | neural/learning specifications | 保留實驗結論；區分統計、參數、記錄 |
| Neural learning causal results | docs/06-project-management/plans/ANGELA_NEURAL_LEARNING_CAUSAL_DIAGNOSIS_PLAN_2026-12-05.md | OBSERVED | learning validation contract | L2 in-session 成立；L3 weights-only 未成立；泛化未測 |
| StateMatrix4D | apps/backend/src/core/engine/state_matrix.py | OBSERVED (partial static) | state container contract | 七軸狀態、TemporalState/history、callbacks、JSON import/export、process singleton |
| DigitalLifeIntegrator | apps/backend/src/core/life/digital_life_integrator.py | OBSERVED (partial static) | lifecycle/event/state services | 背景 asyncio tasks、子系統初始化與 shutdown、checkpoint 寫入、process-wide event bus |
| ED3N relation SNN | apps/backend/src/ai/ed3n/snn/snn_core.py | OBSERVED (partial static) | neural/LIF + topology nodes | forward reset 暫態狀態；關係拓樸保留；依賴 classifier/batch/sparse/modulator |
| GARDEN TensorSNN | apps/backend/src/ai/garden/snn_core.py | OBSERVED (partial static) | neural kernel + weight-store nodes | Torch/NumPy、RAM/device probing、subprocess import probe、Hebbian update、checkpoint sidecar |
| Token SNN | apps/backend/src/ai/ed3n/token_snn.py | OBSERVED (partial static) | sequence-model node | 獨立 token/sequence 模型；weights_only checkpoint load |
| HAM memory | apps/backend/src/ai/memory/ | UNREVIEWED | memory record nodes | 不匯入舊使用者記憶或資料庫 |
| Model routing | README.md / backend configuration | OBSERVED (surface only) | model capability adapters | 只重建 provider-neutral contract |
| Mainspace display/input | runtime/display.py, runtime/inputrouting.py, runtime/winedisplay.py | OBSERVED (static) | presentation/window/input services | 現有純軟體 surface/router；X11 bridge 有 subprocess 邊界；composite 不是像素渲染 |
| Mainspace audio/art | runtime/ (no Audio Engine / Asset Pipeline found in audited paths) | GAP IDENTIFIED | audio/art/theme graph nodes | 先建立 policy/contracts；不探測或開啟實體裝置 |
| Presentation contracts | runtime/presentation.py | REIMPLEMENTED (initial slice) | OS presentation contract nodes | 7 focused tests; no renderer or audio playback |
| Scene reference planner | runtime/scene.py | REIMPLEMENTED (software reference) | SCENE / WINDOW / ART_ASSET nodes | bounded SceneGraph -> DrawCommands; no pixel rasterization |
| Audio policy simulation | runtime/audio.py | REIMPLEMENTED (software reference) | AUDIO_SCENE / AUDIO_POLICY nodes | MockAudioSink; no real audio playback/device access |
| Mainspace state contract | applications/unified_ai/contracts.py | REIMPLEMENTED (initial slice) | State/Data contract nodes | 89 focused tests pass; scalar values only; no persistence or graph publication yet |

狀態定義見 plans/UNIFIED_AI_MAINSPACE_MIGRATION.md §4。OBSERVED (partial static) 不代表完整 code audit，也不代表可遷入。REIMPLEMENTED (initial slice) 不代表已達 VERIFIED。
