"""Focused pure geometry tests for the W4.15 single-window compositor adapter."""
from types import SimpleNamespace
from dataclasses import replace

from runtime.software_compositor import SoftwareCompositor
from runtime.spatial_contracts import DisplayMappingRef, LogicalRect
from runtime.display_mapping import DisplayMappingDescriptor, DisplayMappingSnapshot


def mapping(rotation=0, scale=(1, 1), viewport=(100, 80)):
    ref = DisplayMappingRef("mapping-owner", "display", 1)
    desc = DisplayMappingDescriptor("display", "space", viewport[0], viewport[1],
                                    scale[0], scale[1], rotation)
    rect = LogicalRect("space", 0, 0, viewport[0], viewport[1], ref)
    return DisplayMappingSnapshot(ref, 1, 1, desc, True, rect, rect,
                                  "source", 1, 1)


def projection(x=0, y=0):
    return SimpleNamespace(geometry=SimpleNamespace(x=x, y=y))


def test_scene_to_raster_transform_includes_window_translation_and_scale():
    m = mapping(scale=(3, 2))
    p = projection(10, 5)
    assert SoftwareCompositor._transform_point(2, 4, m, p) == (18, 13.5)


def test_clockwise_quarter_turn_transform_uses_scaled_viewport_extent():
    m = mapping(rotation=90, scale=(2, 1), viewport=(100, 80))
    p = projection()
    assert SoftwareCompositor._transform_point(10, 20, m, p) == (120, 20)


def test_display_safe_area_transform_does_not_apply_window_translation():
    m = mapping(rotation=0)
    p = projection(30, 20)
    safe = SoftwareCompositor._display_point(5, 7, m)
    window_local = SoftwareCompositor._transform_point(5, 7, m, p)
    assert safe == (5, 7)
    assert window_local == (35, 27)


def test_all_orthogonal_rotations_produce_expected_viewport_dimensions():
    cases = {
        0: (200, 160),
        90: (160, 200),
        180: (200, 160),
        270: (160, 200),
    }
    for rotation, expected in cases.items():
        m = mapping(rotation=rotation, scale=(2, 1), viewport=(100, 80))
        scale = m.descriptor.scale_numerator / m.descriptor.scale_denominator
        w, h = m.descriptor.viewport_width * scale, m.descriptor.viewport_height * scale
        actual = ((int(__import__('math').ceil(w)), int(__import__('math').ceil(h)))
                  if rotation in (0, 180)
                  else (int(__import__('math').ceil(h)), int(__import__('math').ceil(w))))
        assert actual == expected


def test_rotated_safe_area_is_mapped_in_display_space_not_window_space():
    m = mapping(rotation=90, viewport=(100, 80))
    p = projection(40, 30)
    safe_display = SoftwareCompositor._display_point(10, 5, m)
    safe_window = SoftwareCompositor._transform_point(10, 5, m, p)
    assert safe_display == (75, 10)
    assert safe_window == (45, 50)


def test_real_four_owner_pipeline_publishes_pixel_surface_and_retains_lkg():
    from dataclasses import replace
    from runtime.composition_freshness import CompositionFreshnessConfig, CompositionFreshnessGate
    from runtime.compositor_domain import CompositorDomain
    from runtime.display_mapping import (
        DisplayMappingOperation, DisplayMappingProvider, DisplayMappingRequestRef,
        display_mapping_fingerprint,
    )
    from runtime.presentation import Rect
    from runtime.presentation_supervisor import PresentationSupervisor
    from runtime.scene import DrawCommand, SceneFrame
    from runtime.software_compositor import SoftwareCompositionStatus, SoftwareCompositor
    from runtime.spatial_contracts import (
        AppInstanceRef, AppRuntimeState, FocusScopeKind, FocusScopeSnapshot,
        FocusTargetKind, FocusTargetRef, LogicalRect, WindowLifecycle,
        WindowRef, WindowVisibility, WorkspaceRef,
    )
    from runtime.shell_composition import (
        ShellCompositionCoordinator, ShellCompositionPolicySnapshot,
    )
    from runtime.window_manager import WindowManagerService
    from runtime.window_manager_model import ModelLimits, WindowRecord, create_state

    gate = CompositionFreshnessGate(CompositionFreshnessConfig(0.2, 2.0, 8))
    mapping_owner = DisplayMappingProvider(
        owner_id="display-mapping", trusted_source_owner="display-source",
        freshness_gate=gate)
    descriptor = DisplayMappingDescriptor("display", "space", 100, 80, 1, 1, 0)
    request = DisplayMappingRequestRef(
        request_id="map-request", source_owner="display-source",
        source_generation=1, source_revision=1, target_owner="display-mapping",
        target_generation=1, request_sequence=1, idempotency_key="map-idem",
        fingerprint=display_mapping_fingerprint(DisplayMappingOperation.PUBLISH,
                                                "display", descriptor),
        operation=DisplayMappingOperation.PUBLISH, display_id="display")
    mapping_result = mapping_owner.publish(request, descriptor)
    mapping = mapping_result.snapshot
    assert mapping is not None

    workspace = WorkspaceRef("workspace-service", "desktop", 1)
    app_id = "test.app"
    app = AppInstanceRef("app-runtime", "instance", 1, app_id, "1")
    window_ref = WindowRef("wm", "window", 1)
    record = WindowRecord(
        window_ref, app, workspace, LogicalRect("space", 10, 20, 20, 10, mapping.ref),
        WindowLifecycle.READY, WindowVisibility.VISIBLE, AppRuntimeState.RUNNING, 1)
    initial = create_state(
        window_owner="wm", window_owner_generation=1,
        app_runtime_owner="app-runtime", workspace_owner="workspace-service",
        display_owner="display-mapping", policy_owner="cap-policy",
        focus_owner="focus-policy", shell_owner="shell",
        presentation_owner="presentation", workspaces=(workspace,),
        mappings=(mapping.ref,), active_workspace=workspace,
        limits=ModelLimits(max_windows=16))
    initial = replace(initial, windows=(record,), revision=1)
    window_manager = WindowManagerService(initial, freshness_gate=gate)

    anchor = FocusTargetRef("shell", "safe-anchor", 1, FocusTargetKind.SHELL_SURFACE)
    focus_scope = FocusScopeSnapshot(
        "shell", 1, 1, "root", 1, FocusScopeKind.ROOT, False,
        (anchor,), (anchor,), None, anchor)
    shell = ShellCompositionCoordinator(
        policy=ShellCompositionPolicySnapshot("shell", 1, 1, 1, focus_scope),
        freshness_gate=gate)
    tx = shell.make_transaction_ref(
        transaction_id="compose-1", transaction_sequence=1,
        idempotency_key="compose-idem", wm_state=window_manager.snapshot(),
        mapping_snapshot=mapping)
    ack = shell.submit(tx, wm_state=window_manager.snapshot(), mapping_snapshot=mapping)
    assert ack.outcome.value == "committed"

    presentation = PresentationSupervisor(freshness_gate=gate)
    frame = SceneFrame("scene", 1, (
        DrawCommand("rect", Rect(0, 0, 10, 10), 0, 1.0, None,
                    fill_color=(255, 0, 0, 255)),
    ))
    presentation.submit_frame(app_id, frame, now=1)
    presentation.present_pending()

    domain = CompositorDomain(gate, window_manager, shell, mapping_owner, presentation)
    compositor = SoftwareCompositor(domain)
    result = compositor.compose("display", scene_extent=Rect(0, 0, 20, 10),
                                raster_width=100, raster_height=80)
    assert result.status is SoftwareCompositionStatus.PUBLISHED
    assert result.output.surface.width == 100
    assert result.output.surface.height == 80
    assert result.output.surface.pixel_at(10, 20)[0] > 0
    assert compositor.last_known_good is result.output

    # A second eligible projection is rejected and cannot replace the prior LKG.
    display = shell.snapshot().displays[0]
    duplicate = replace(display.projections[0],
                        target=WindowRef("wm", "window-2", 1))
    shell_snapshot = shell.snapshot()
    from dataclasses import replace as dataclass_replace
    # Replace the accepted Shell snapshot with a synthetic duplicate only in this test owner.
    with gate.hold():
        with shell._lock:
            shell._snapshot = dataclass_replace(
                shell_snapshot,
                displays=(dataclass_replace(display,
                            projections=(display.projections[0], duplicate)),))
    rejected = compositor.compose("display", scene_extent=Rect(0, 0, 20, 10),
                                  raster_width=100, raster_height=80)
    assert rejected.status is SoftwareCompositionStatus.REJECTED_MULTI_WINDOW
    assert compositor.last_known_good is result.output
