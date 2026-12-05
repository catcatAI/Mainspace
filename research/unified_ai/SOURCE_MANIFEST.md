# Unified AI Source Manifest

## Frozen observation point

- Repository: `catcatAI/Unified-AI-Project`
- Local path: intentionally omitted; use the repository identity and frozen commit below
- Branch observed: `main`
- Commit observed: `400b515b80480f5c1f44507a1d8311dd9f737b05`
- Working tree at observation: clean
- Observation date: 2026-12-05
- Method: directory listing, git metadata, and scoped static source inspection only
- Execution: none; no original AI process, model inference, hardware probe, or data migration was run

## Initial observed source units (partial)

| Unit | Source path | Status |
|---|---|---|
| StateMatrix4D | `apps/backend/src/core/engine/state_matrix.py` | Partial static observation; full dependency audit pending |
| DigitalLifeIntegrator | `apps/backend/src/core/life/digital_life_integrator.py` | Partial static observation; lifecycle edges pending |
| ED3N relation SNN | `apps/backend/src/ai/ed3n/snn/snn_core.py` | Partial static observation; transitive dependencies pending |
| GARDEN TensorSNN | `apps/backend/src/ai/garden/snn_core.py` | Partial static observation; hardware/device side effects pending |
| Token SNN | `apps/backend/src/ai/ed3n/token_snn.py` | Partial static observation; caller map pending |
| HAM memory | `apps/backend/src/ai/memory/` | UNREVIEWED |
| Model routing | backend config and provider adapters | Surface only; implementation audit pending |

This manifest is a point-in-time reference, not proof that the repository remains unchanged. Re-check commit and working tree before each later audit batch. Never treat unlisted files as reviewed.
