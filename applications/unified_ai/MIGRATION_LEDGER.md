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


## 2026-12-14 分層記憶架構補充盤點（W5.1 / U0，partial static）

| Source unit | Source path | Status | Mainspace destination | Decision / evidence |
|---|---|---|---|---|
| Native CoreState | `apps/backend/src/ai/core/core_state.py` | OBSERVED (partial static) | NativeState artifact adapter | 有 schema/weights binding、checksum、NPZ、10 MB 上限；模型專屬，不作 canonical memory；跨程序鎖與完整呼叫鏈仍待查 |
| Canonical UState | `apps/backend/src/ai/core/ustate.py` | OBSERVED (static) | Identity/continuity state contract | 有 identity/duties/commitments/recall 與 provenance 欄位；mutable，需補嚴格 schema、revision/concurrency、durability 與 scope validation |
| UStateAdapter | `apps/backend/src/ai/core/state_adapter.py` | OBSERVED (static) | Optional NativeState adapter research | 固定 universe/slot 序列化；解碼依賴同一 universe，且 source/timestamp 等 provenance 不完整保存；不代表神經理解或跨模型功能連續 |
| QwenRMTStep | `apps/backend/src/ai/core/qwen_rmt_step.py` | OBSERVED (partial static) | Optional model-specific adapter | 可作 Qwen/RMT native adapter 研究來源；不作 canonical store；權重/模型生命週期與 session 隔離需獨立驗證 |
| Vector Memory Store | `apps/backend/src/ai/memory/vector_store.py` | OBSERVED (partial static) | Rebuildable derived retrieval index | 有 ChromaDB/NumPy backend；NumPy hashing embedding 不是語意 embedding；需驗證 index rebuild、version、更新/刪除與檢索品質 |
| Memory Context Manager | `apps/backend/src/ai/context/memory_context.py` | OBSERVED (partial static) | Temporary working-memory reference only | process-local object store；不可作持久 canonical memory |
| Context MemoryStorage | `apps/backend/src/ai/context/storage/memory.py` | OBSERVED (static) | Temporary cache reference only | in-memory LRU；容量滿時淘汰最舊項；不可作長期保存 |
| UnifiedMemoryCoordinator | `apps/backend/src/ai/lifecycle/unified_memory_coordinator.py` | OBSERVED (static) | Candidate orchestration pattern only | 薄協調 HAM/LU/CDM；不具 canonical ownership、provenance/consent authority；HAM 本體仍 UNREVIEWED |
| Layered Memory Architecture | `plans/UNIFIED_AI_LAYERED_MEMORY_ARCHITECTURE.md` | SPECIFIED (proposal) | W5.1 source-audit synthesis | 定義層級責任、資料種類、最小閉環與遷移順序；不代表 runtime 已實作 |

以上是限定檔案的靜態觀察，不代表全模組依賴、測試、呼叫者或執行行為已完整稽核。HAM、LU、CDM、其餘記憶子系統與完整模型調用鏈仍維持 UNREVIEWED / PARTIAL；不可因本表而宣稱 U0 完成。

| DSDC L3-A synthetic dataset (superseded) | scripts/dsdc/generate_l3_cases.py, research_data/dsdc_l3_cases.jsonl | SUPERSEDED | L3 capability test fixtures | Initial 300-case generation replaced by the 460-case / 46-group reviewed pilot bank; see template review record |
| DSDC L3-C simulator | `applications/unified_ai/dsdc_simulation.py`, `tests/test_dsdc_simulation.py` | REIMPLEMENTED (experimental) | Four-arm memory-container comparison harness | Reuses `trigger_contracts.admit/apply_decision`; injected tokenizer; model-free/read-only; not production memory or model evidence |

| DSDC L3-A revised pilot bank | research_data/dsdc_l3_cases.jsonl | AI REVIEWED (pilot only) | L3 capability test fixtures | 460 cases / 46 groups; AI static review pass; human review pending; synthetic evidence; not benchmark gold |
| DSDC L3-A template audit | plans/DSDC_L3_TEMPLATE_REVIEW_2026-12-14.md | REVIEWED (AI static) | Reproducibility / audit record | Lists all 46 template groups, findings, repairs, and remaining limitations |
| DSDC L3-A review recorder | scripts/dsdc/apply_l3_review_record.py | REIMPLEMENTED (review utility) | Reproducible review metadata | Checks 460 cases, 46 groups, four quadrants, and validator invariants before recording AI pass; keeps human review pending |
| DSDC L3-B metrics | applications/unified_ai/dsdc_metrics.py, tests/test_dsdc_metrics.py | REIMPLEMENTED (experimental) | Correctness / consistency metrics | Separates gold correctness from self-agreement; confidently-wrong label; NFKC + casefold; rejects empty gold |
