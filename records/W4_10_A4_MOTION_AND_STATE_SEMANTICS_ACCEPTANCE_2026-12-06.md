# W4.10-A4 Motion and State Semantics Acceptance

**Date:** 2026-12-06  
**Status:** ACCEPTED — bounded pure-data / in-memory semantics only  
**Implementation:** `runtime/theme.py`, `runtime/theme_adapters.py`  
**Tests:** `tests/test_theme_adapters.py`

## Delivered

### Motion semantics

- Theme motion tokens already carried bounded `duration_ms`, a closed easing ID, and a required deterministic Reduced Motion alternative. A4 adds the explicit `ThemeMotionAdapter` and immutable `ThemeMotionPlan`.
- Normal preference resolves to `animate` with the declared duration/easing.
- Reduced Motion resolves deterministically to `instant` or `static` (zero duration), or `fade` with its independently bounded duration (maximum 1,000 ms).
- Reduced Motion is an explicit boolean input; no host setting, display, clock, timer, animation loop or scheduler is read.
- The adapter returns a decision only. It does not execute animation, interpolate values, alter geometry/hit regions, affect focus, or change OS/application/resource priority.
- Unbounded/repeating/background motion remains prohibited at Theme-token level.

### State semantics

- Added bounded `state-v1` semantic tokens for: `focus`, `selected`, `pressed`, `disabled`, `loading`, `warning`, `error`, `recovery`, and `os-owned-critical`.
- Each state requires a localization/accessibility `label_key`, one or more explicit non-color visual cues (`text-label`, `icon`, `outline`, `underline`, `shape`, `pattern`, `badge`), a closed severity, and an explicit announce flag.
- Unknown states, mismatched semantic roles, empty/color-only cue sets, severity mismatch and non-announceable critical states fail validation.
- Warning/error/recovery/OS-owned-critical retain required severity and announceability. State tokens cannot use `omit` fallback.
- `ThemeStateAdapter` returns immutable descriptive semantics only. It does not assign focus, assert trust, grant capability, change input routing or establish OS ownership. `os-owned-critical` is a visual/semantic marker, not an authority claim.
- Localization remains key-based; translated text is not embedded in Theme.

## Verification

```bash
python3 -m py_compile runtime/theme.py runtime/theme_adapters.py tests/test_theme.py tests/test_theme_adapters.py
pytest -q tests/test_theme.py tests/test_theme_adapters.py tests/test_color_management.py tests/test_text_shaping.py tests/test_scene.py tests/test_scene_clipping.py tests/test_presentation.py
git diff --check
```

Result: **144 passed in 0.19s** across the explicit selected files after the final defensive constructor checks. No broad pytest discovery was used.

## Limitations / non-claims

- Pure Python/data and CPU/in-memory tests only. No animation runtime, timer, event loop, input, focus manager, accessibility tree, localization engine, window manager or desktop UI.
- No screen reader, native accessibility API, GPU, physical display, kernel, VM or hardware test.
- Visual cue names and label keys are semantic metadata; this does not prove rendered contrast, actual icon availability, localization quality, WCAG conformance or assistive technology behavior.
- `os-owned-critical` does not establish actual OS ownership or trust; authoritative state must come from the OS policy/control plane.

**Conclusion:** W4.10-A4 is ACCEPTED within the explicit schema/adapter boundary. Next is W4.10-A5 CPU preview and bounded acceptance. No commit/push.
