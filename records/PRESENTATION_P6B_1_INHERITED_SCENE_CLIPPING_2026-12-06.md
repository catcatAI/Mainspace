# W4.9-P6b.1 — Inherited scene clipping (record rebuilt 2026-12-09)

- Cited slice date: 2026-12-06
- **This record is rebuilt, not recovered.** `PROJECT_STATUS.md` cited `records/PRESENTATION_P6B_1_INHERITED_SCENE_CLIPPING_2026-12-06.md` as the evidence for W4.9-P6b.1, but `git log --all --name-status` shows that file was never added to the repository. The original run cannot be recovered. This file holds (a) the behaviour the code has today and (b) a fresh run on the current working tree. It is not a copy of the 2026-12-06 evidence.
- Status: **bounded, CPU-only, software tests only.**

## 1. Behaviour claimed for this slice

- `SceneNode.clip_children` is `False` by default and must be a real boolean.
- `SceneGraph.compile()` accumulates ancestor clip intersections along the DFS; an empty intersection prunes the descendants.
- A node's own commands are clipped by ancestors only, never by its own `clip_children`.
- `DrawCommand.clip` reaches `RasterCommand.clip`, so the rasterizer limits pixels with the inherited clip.
- The legacy overflow default and the positional constructor prefix are unchanged.
- No transform propagation is added by this slice.

## 2. Source that carries the behaviour today

- `runtime/scene.py` — `clip_children` validation, inherited clip accumulation, `DrawCommand.clip`.
- `runtime/rasterizer.py` — per-command clip application.
- `docs/PRESENTATION_SYSTEM_ARCHITECTURE.md` — clip contract.

## 3. Evidence — run on 2026-12-09 over the current tree

```
PYTHONPATH=. python3 -m pytest -q tests/test_scene.py tests/test_scene_clipping.py tests/test_rasterizer.py tests/test_glyph_masks.py
53 passed in 0.13s

same four files plus tests/test_assets.py tests/test_color_management.py
94 passed in 0.18s
```

Covered by these tests: default overflow, inherited absolute bounds, nested intersection, empty-intersection pruning, branch scope, composition with visibility/opacity, boolean validation, inherited clip reaching the rasterizer and surface-edge intersection.

## 4. Limits — do not overstate

- PROJECT_STATUS previously reported "79 passed" for this slice. That number cannot be reproduced because the file set of that run was never written down. **79 is not evidence here**; only the runs above are.
- CPU-only software rendering. No display, GPU, driver or hardware test.
- The scanline fill and clip behaviour are proven on small in-memory surfaces only.
