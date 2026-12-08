# W4.15-A1 — Backend-neutral Compositor Integration Contract Design

**Date:** 2026-12-08  
**Result:** SPECIFIED — STATIC CONTRACT DESIGN COMPLETE  
**Authorization:** documentation-only A1; no Runtime/test implementation  
**Global order authority:** plans/MAINSPACE_MASTER_EXECUTION_PLAN.md

## 1. Scope performed

- Read the W4.15-A0 review and current compositor-related owner contracts.
- Inspected public symbols in runtime/scene.py, runtime/rasterizer.py, runtime/presentation_supervisor.py, and runtime/display_mapping.py.
- Inspected existing focused test names in Scene, Rasterizer, PresentationSupervisor, ShellComposition and DisplayMapping suites; no tests were run.
- Added docs/COMPOSITOR_INTEGRATION_CONTRACT.md.
- Expanded docs/PRODUCT_COMPETITIVENESS_AND_ECOSYSTEM_SURVIVAL_MODEL.md with real application-native AI/agent baselines (IDE, office/collaboration, creative tools), a three-mode comparison and benchmark requirements.
- Updated docs index, master plan and PROJECT_STATUS.

## 2. Contract decisions specified

1. Existing owners retain canonical state; compositor is an orchestrator, not a universal state owner.
2. A transaction binds exact ShellCompositionSnapshot, DisplayMappingSnapshot, SceneFrame and prepared-asset lease identities.
3. A transaction cannot mix different DisplayMapping generations for one output target.
4. Pipeline stages are Capture → Bind → Admit → Prepare → Compose → Rasterize → Validate → Publish → Submit → Complete → Retire.
5. Semantic LKG, software raster Output LKG and backend-completion LKG are distinct.
6. Output buffers have explicit identity/generation, ownership, bounded extent, target binding and lifecycle; in-flight buffers cannot be reused.
7. Backend acceptance/completion is separate from software publication and does not imply physical display unless a real backend verifies it.
8. Logical coordinates, raster pixels, output orientation, color encoding and alpha semantics are separate explicit contract dimensions.
9. Backend loss rotates target generation and fences old frames; recovery requires a fresh target binding.
10. Admission is bounded and all-or-nothing; no silent truncation or eviction of active output resources.

## 3. Important unresolved design choices

A1 intentionally does not freeze final public symbol names, numeric caps, system-surface z-order, color transform implementation, buffer-pool ownership model, Accessibility binding revision, or direct Supervisor integration shape. These require A2 source review and an exact allowlist proposal.

## 4. Product competitiveness expansion

The strategy document now compares:
- application-native AI agents inside IDEs (repo context, multi-file edits, terminal/test/debug loops, parallel sessions, remote/cloud workspaces, approval and review);
- AI orchestration inside office/collaboration and creative applications;
- external AI + VM/remote desktop;
- Mainspace native AI/Agent target.

It explicitly states that professional application domain semantics must not be flattened into generic graph objects, and Mainspace must prove incremental cross-application value over existing in-app agents.

Current official capability references checked on 2026-12-08:
- VS Code AI/agents: https://code.visualstudio.com/docs/agents/overview
- VS Code Agents window: https://code.visualstudio.com/docs/agents/run/agents-window
- VS Code agent tools: https://code.visualstudio.com/docs/agents/concepts/tools
- GitHub Copilot in IDEs: https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-in-ides
- GitHub Copilot agent mode: https://docs.github.com/en/copilot/how-tos/copilot-in-your-ide/use-copilot-agents/use-agent-mode
- Google Workspace agentic capabilities (2026-09-09): https://workspace.google.com/blog/product-announcements/less-switching-more-flow-5-new-agentic-capabilities-across-google-workspace-apps
- Adobe Firefly Creative Agent announcement (2026-11-10): https://news.adobe.com/news/2026/11/adobe-firefly-expands
- Figma AI design tools resource: https://www.figma.com/resource-library/ai-design-tools/

Official announcements substantiate feature claims, not comparative task quality, reliability, cost or retention.

## 5. Validation and restrictions

- No Runtime or test files modified.
- No tests executed.
- No py_compile required (documentation-only).
- git diff --check run after edits.
- No hardware, device, display server, GPU, DRM/KMS, kernel, VM or Guest operations.
- No commit/push/history operation.

## 6. Next proposal

W4.15-A2 — compositor in-memory integration implementation-readiness static review. It should check the A1 contract against exact Runtime implementations, identify any contradictions or missing source bindings, determine whether a small pure in-memory slice is feasible, and produce an exact Runtime/test allowlist plus acceptance matrix. A2 must not implement the slice; separate authorization is required.
