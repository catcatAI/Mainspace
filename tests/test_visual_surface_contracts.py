from dataclasses import FrozenInstanceError, replace
import hashlib

import pytest

from runtime.accessibility_semantic_tree import SemanticSourceRef
from runtime.spatial_contracts import (
    AppInstanceRef, DisplayMappingRef, FocusScopeKind, FocusScopeSnapshot,
    FocusTargetKind, FocusTargetRef, InteractionTargetKind, InteractionTargetRef,
    LogicalRect, SHELL_COMPOSITION_CONTRACT_VERSION, ShellCompositionTransactionRef,
    WorkspaceRef, WindowRef,
)
from runtime.visual_surface_contracts import (
    ActiveCriticalSurface, AppFrameContentRef, DisplayMappingStamp,
    PreparedVisualCatalogCandidate, RequiredSurfaceEntry, RequiredSurfaceState,
    ShellCriticalSurfaceSnapshot, ShellFailsafeModelRef, ShellRequiredSurfaceManifest,
    ShellVisualPolicyValue, SystemVisualModelRef, VISUAL_BAND_REGISTRY_VERSION,
    VisualCatalogStatus, VisualBand, VisualBlendMode, VisualCatalogLimits, VisualCriticality,
    VisualFailureAction, VisualOwnerDomain, VisualSurfaceContractError,
    VisualSurfaceDescriptor, VisualSurfaceKind, VisualSurfaceRef,
    VisualSurfaceCatalogSnapshot, VisualVisibility, canonical_fingerprint,
)


def sha(value="x"):
    return hashlib.sha256(value.encode()).hexdigest()


def refs():
    shell = "os-shell"
    app = AppInstanceRef("app-runtime", "app-1", 1, "demo.app", "1")
    window = WindowRef("window-manager", "window-1", 1)
    mapping = DisplayMappingRef("display-mapping", "display-1", 1)
    scope_target = FocusTargetRef(shell, "safe-anchor", 1, FocusTargetKind.SHELL_SURFACE)
    focus = FocusScopeSnapshot(shell, 1, 1, "root", 1, FocusScopeKind.ROOT,
                               False, (scope_target,), (scope_target,), None, scope_target)
    tx = ShellCompositionTransactionRef(
        SHELL_COMPOSITION_CONTRACT_VERSION, "tx-1", 1, "idem-1", sha("tx"),
        shell, 1, "window-manager", 1, 1, mapping, 1, 1,
        WorkspaceRef("workspace", "desktop", 1), 1, 1,
    )
    return app, window, mapping, focus, tx


def limits(**changes):
    values = dict(
        profile_id="capacity", profile_version="1",
        max_descriptors=8, max_manifest_entries=8, max_parent_depth=4,
        max_clips_per_surface=4, max_total_clip_regions=16,
        max_canonical_fingerprint_input_bytes=65536, max_identifier_bytes=256,
    )
    values.update(changes)
    return VisualCatalogLimits(**values)


def policy():
    return ShellVisualPolicyValue(
        "desktop", "profile", "1", "manifest/1", VISUAL_BAND_REGISTRY_VERSION,
        "safe-area", "1", "accessibility", "1", "input", "1",
        "critical-failure", "1", "failsafe", "1", "capacity", "1",
    )


def app_descriptor():
    app, window, mapping, _, _ = refs()
    surface = VisualSurfaceRef(app.owner_id, app.generation, "app-window-1", 1)
    frame = AppFrameContentRef(app, 1, "frame-1", sha("frame"), 640, 480, "display-1-space")
    bounds = LogicalRect("display-1-space", 0, 0, 640, 480, mapping)
    return VisualSurfaceDescriptor(
        surface, VisualOwnerDomain.APP, app, window, VisualSurfaceKind.APP_WINDOW, 1,
        mapping, 1, 1, "display-1-space", bounds, None, (), VisualVisibility.VISIBLE,
        True, True, VisualBand.APP_CONTENT, 1, 65535, VisualBlendMode.SOURCE_OVER,
        frame, None, InteractionTargetRef(window.owner_id, window.window_id, window.generation, InteractionTargetKind.WINDOW),
        VisualCriticality.OPTIONAL, 1, VisualFailureAction.REJECT_CANDIDATE,
    )


def shell_descriptor():
    _, _, mapping, _, _ = refs()
    surface = VisualSurfaceRef("os-shell", 1, "system-rail", 1)
    model = SystemVisualModelRef("os-shell", 1, "rail-model", 1, sha("rail"),
                                 "shell-ui", 1, 4096, "semantic/1")
    bounds = LogicalRect("display-1-space", 0, 0, 1920, 64, mapping)
    semantic = SemanticSourceRef("os-shell", "system-rail", 1, 1, "rail")
    target = InteractionTargetRef("os-shell", "system-rail", 1, InteractionTargetKind.SHELL_SURFACE)
    return VisualSurfaceDescriptor(
        surface, VisualOwnerDomain.SHELL, None, None, VisualSurfaceKind.SYSTEM_CHROME, 1,
        mapping, 1, 1, "display-1-space", bounds, None, (), VisualVisibility.VISIBLE,
        True, True, VisualBand.SYSTEM_CHROME, 10, 65535, VisualBlendMode.SOURCE_OVER,
        model, semantic, target, VisualCriticality.ALWAYS_REQUIRED, 1,
        VisualFailureAction.SHELL_FAILSAFE,
    )


def candidate(descriptors=None, manifest=None, failsafe="default", limit=None, mapping_stamps=None):
    _, _, mapping, focus, tx = refs()
    descriptors = tuple(descriptors if descriptors is not None else (shell_descriptor(),))
    manifest = manifest or ShellRequiredSurfaceManifest(
        "desktop", "manifest/1", (
            RequiredSurfaceEntry("system-rail", shell_descriptor().ref,
                                 VisualSurfaceKind.SYSTEM_CHROME, RequiredSurfaceState.ALWAYS,
                                 True, True, True, VisualCriticality.ALWAYS_REQUIRED,
                                 VisualFailureAction.SHELL_FAILSAFE),
        ),
    )
    if failsafe == "default":
        trigger = next((d for d in descriptors if d.owner_domain is VisualOwnerDomain.SHELL and d.active
                        and d.failure_action is VisualFailureAction.SHELL_FAILSAFE), None)
        if trigger is not None:
            model = SystemVisualModelRef("os-shell", 1, "failsafe-model", 1, sha("failsafe-model"),
                                         "shell-ui", 1, 1024, "semantic/1")
            failsafe = ShellFailsafeModelRef(
                "os-shell", 1, trigger.ref, trigger.activation_revision, 1, 1,
                DisplayMappingStamp(mapping, 1, 1), model, trigger.semantic_source,
                trigger.interaction_target,
            )
        else:
            failsafe = None
    return PreparedVisualCatalogCandidate(
        "os-shell", 1, tx, policy(), 1, 1, focus,
        mapping_stamps if mapping_stamps is not None else (DisplayMappingStamp(mapping, 1, 1),),
        descriptors, manifest, failsafe, limit or limits(),
    )


def test_visual_surface_ref_and_content_refs_are_typed_and_bounded():
    app, *_ = refs()
    ref = VisualSurfaceRef("app-runtime", 1, "surface", 1)
    assert ref.owner_generation == 1
    with pytest.raises(VisualSurfaceContractError):
        VisualSurfaceRef("", 1, "surface", 1)
    with pytest.raises(VisualSurfaceContractError):
        VisualSurfaceRef("owner", 0, "surface", 1)
    with pytest.raises(VisualSurfaceContractError):
        AppFrameContentRef(app, 0, "frame", sha(), 1, 1, "space")


def test_policy_and_band_registry_are_fixed_and_typed():
    assert VISUAL_BAND_REGISTRY_VERSION == "visual-bands-v1"
    with pytest.raises(VisualSurfaceContractError):
        replace(policy(), band_registry_version="custom-ranks")


def test_app_descriptor_requires_exact_app_frame_and_cannot_claim_system_authority():
    descriptor = app_descriptor()
    assert descriptor.owner_domain is VisualOwnerDomain.APP
    with pytest.raises(VisualSurfaceContractError):
        replace(descriptor, content=shell_descriptor().content)
    with pytest.raises(VisualSurfaceContractError):
        replace(descriptor, criticality=VisualCriticality.ALWAYS_REQUIRED)
    with pytest.raises(VisualSurfaceContractError):
        replace(descriptor, band=VisualBand.SYSTEM_SECURITY)


def test_shell_descriptor_requires_exact_shell_model_and_matching_band():
    descriptor = shell_descriptor()
    assert descriptor.owner_domain is VisualOwnerDomain.SHELL
    with pytest.raises(VisualSurfaceContractError):
        replace(descriptor, band=VisualBand.SYSTEM_SECURITY)


def test_q16_opacity_and_clip_mapping_are_validated():
    descriptor = app_descriptor()
    with pytest.raises(VisualSurfaceContractError):
        replace(descriptor, opacity_q16=65536)
    mapping = DisplayMappingRef("display-mapping", "display-2", 1)
    bad_clip = LogicalRect("display-1-space", 0, 0, 10, 10, mapping)
    with pytest.raises(VisualSurfaceContractError):
        replace(descriptor, clips=(bad_clip,))


def test_manifest_requires_sorted_unique_entries_and_active_always_entries():
    descriptor = shell_descriptor()
    entry = RequiredSurfaceEntry(
        "rail", descriptor.ref, descriptor.kind, RequiredSurfaceState.ALWAYS, True,
        True, True, descriptor.criticality, descriptor.failure_action,
    )
    assert ShellRequiredSurfaceManifest("desktop", "1", (entry,))
    with pytest.raises(VisualSurfaceContractError):
        replace(entry, active=False)
    with pytest.raises(VisualSurfaceContractError):
        ShellRequiredSurfaceManifest("desktop", "1", (entry, entry))


def test_candidate_validates_required_surface_exactly_and_uses_explicit_limits():
    item = candidate()
    assert len(item.candidate_fingerprint) == 64
    with pytest.raises(VisualSurfaceContractError):
        candidate(limit=limits(max_descriptors=0))
    with pytest.raises(VisualSurfaceContractError):
        candidate(limit=limits(max_descriptors=0 + 0))  # explicit invalid bound


def test_candidate_rejects_missing_required_or_unavailable_surface():
    desc = shell_descriptor()
    entry = RequiredSurfaceEntry(
        "rail", desc.ref, desc.kind, RequiredSurfaceState.ALWAYS, True, True, True,
        desc.criticality, desc.failure_action,
    )
    manifest = ShellRequiredSurfaceManifest("desktop", "manifest/1", (entry,))
    with pytest.raises(VisualSurfaceContractError):
        candidate(descriptors=(), manifest=manifest)
    with pytest.raises(VisualSurfaceContractError):
        candidate(descriptors=(replace(desc, visibility=VisualVisibility.HIDDEN),), manifest=manifest)


def test_candidate_rejects_duplicate_refs_and_noncanonical_order():
    desc = shell_descriptor()
    with pytest.raises(VisualSurfaceContractError):
        candidate(descriptors=(desc, desc))
    app_desc = app_descriptor()
    shell_desc = shell_descriptor()
    with pytest.raises(VisualSurfaceContractError):
        candidate(descriptors=(shell_desc, app_desc))


def test_candidate_rejects_parent_cycles_and_missing_parent():
    parent = shell_descriptor()
    child_ref = VisualSurfaceRef("os-shell", 1, "child", 1)
    child_model = SystemVisualModelRef("os-shell", 1, "child-model", 1, sha("child"),
                                       "shell-ui", 1, 128, "semantic/1")
    child = replace(parent, ref=child_ref, content=child_model, parent=parent.ref,
                    stack_sequence=11, bounds=LogicalRect("display-1-space", 1, 1, 10, 10, parent.bounds.mapping),
                    criticality=VisualCriticality.OPTIONAL,
                    failure_action=VisualFailureAction.REJECT_CANDIDATE)
    valid = candidate(descriptors=(parent, child), manifest=ShellRequiredSurfaceManifest(
        "desktop", "manifest/1", (
            RequiredSurfaceEntry("rail", parent.ref, parent.kind, RequiredSurfaceState.ALWAYS,
                                 True, True, True, parent.criticality, parent.failure_action),
        ),
    ))
    assert len(valid.descriptors) == 2
    cycle_a = replace(parent, parent=child_ref)
    cycle_b = replace(child, parent=parent.ref)
    with pytest.raises(VisualSurfaceContractError):
        candidate(descriptors=tuple(sorted((cycle_a, cycle_b), key=lambda d: d.stack_sequence)),
                  manifest=ShellRequiredSurfaceManifest("desktop", "manifest/1", (
                      RequiredSurfaceEntry("rail", cycle_a.ref, cycle_a.kind, RequiredSurfaceState.ALWAYS,
                                           True, True, True, cycle_a.criticality, cycle_a.failure_action),
                  )))


def test_candidate_requires_exact_mapping_stamp_and_each_explicit_cap():
    with pytest.raises(VisualSurfaceContractError):
        candidate(mapping_stamps=())
    with pytest.raises(VisualSurfaceContractError):
        candidate(limit=limits(max_descriptors=1, max_manifest_entries=1,
                               max_total_clip_regions=1, max_clips_per_surface=1,
                               max_parent_depth=1, max_canonical_fingerprint_input_bytes=8))
    with pytest.raises(VisualSurfaceContractError):
        candidate(limit=limits(max_identifier_bytes=4))
    with pytest.raises(VisualSurfaceContractError):
        limits(max_parent_depth=0)


def test_failsafe_is_bound_to_shell_owner_activation_revision_and_mapping():
    _, _, mapping, _, _ = refs()
    trigger = shell_descriptor()
    model = SystemVisualModelRef("os-shell", 1, "failsafe", 1, sha("failsafe"),
                                 "shell-ui", 1, 1024, "semantic/1")
    failsafe = ShellFailsafeModelRef(
        "os-shell", 1, trigger.ref, 1, 1, 1, DisplayMappingStamp(mapping, 1, 1), model,
        trigger.semantic_source, trigger.interaction_target,
    )
    assert failsafe.trigger_surface == trigger.ref
    with pytest.raises(VisualSurfaceContractError):
        replace(failsafe, shell_owner_generation=2)


def test_committed_catalog_and_critical_projection_do_not_form_fingerprint_cycle():
    prepared = candidate()
    committed = VisualSurfaceCatalogSnapshot(prepared, 1)
    critical = ShellCriticalSurfaceSnapshot.from_catalog(committed)
    assert critical.parent_catalog_fingerprint == committed.fingerprint
    assert critical.composition_revision == committed.composition_revision
    assert critical.active_surfaces == (ActiveCriticalSurface(shell_descriptor().ref, 1),)
    with pytest.raises(FrozenInstanceError):
        committed.composition_revision = 2


def test_fingerprint_is_deterministic_and_sensitive_to_typed_field_changes():
    desc = shell_descriptor()
    assert canonical_fingerprint(desc) == canonical_fingerprint(desc)
    assert canonical_fingerprint(desc) != canonical_fingerprint(replace(desc, opacity_q16=1))


def test_candidate_rejects_transaction_or_focus_scope_owner_mismatch():
    item = candidate()
    with pytest.raises(VisualSurfaceContractError):
        replace(item, shell_owner_generation=2)
    _, _, _, focus, _ = refs()
    other_anchor = FocusTargetRef("other-shell", "safe-anchor", 1, FocusTargetKind.SHELL_SURFACE)
    other_scope = replace(focus, revision=2, owner_id="other-shell",
                          shell_targets=(other_anchor,), allowed_targets=(other_anchor,),
                          safe_anchor=other_anchor)
    with pytest.raises(VisualSurfaceContractError):
        replace(item, focus_scope=other_scope)


def test_candidate_requires_immutable_tuples():
    item = candidate()
    with pytest.raises(VisualSurfaceContractError):
        replace(item, descriptors=list(item.descriptors))
    with pytest.raises(VisualSurfaceContractError):
        replace(item, mapping_stamps=list(item.mapping_stamps))


def test_app_frame_revision_extent_and_kind_band_are_exact():
    desc = app_descriptor()
    with pytest.raises(VisualSurfaceContractError):
        replace(desc, source_owner_revision=2)
    with pytest.raises(VisualSurfaceContractError):
        replace(desc, bounds=LogicalRect("display-1-space", 0, 0, 320, 240, desc.display_mapping))
    with pytest.raises(VisualSurfaceContractError):
        replace(desc, kind=VisualSurfaceKind.APP_POPUP)


def test_shell_owner_generation_and_active_critical_manifest_are_exact():
    desc = shell_descriptor()
    wrong_owner = replace(desc, ref=VisualSurfaceRef("other-shell", 1, "rail", 1),
                          content=SystemVisualModelRef("other-shell", 1, "rail", 1, sha("rail"),
                                                       "shell-ui", 1, 4096, "semantic/1"),
                          semantic_source=SemanticSourceRef("other-shell", "rail", 1, 1, "rail"),
                          interaction_target=InteractionTargetRef("other-shell", "rail", 1, InteractionTargetKind.SHELL_SURFACE))
    with pytest.raises(VisualSurfaceContractError):
        candidate(descriptors=(wrong_owner,))
    inactive = replace(desc, active=False, composition_eligible=False)
    with pytest.raises(VisualSurfaceContractError):
        candidate(descriptors=(inactive,))


def test_critical_projection_rejects_missing_active_critical_entry():
    catalog = VisualSurfaceCatalogSnapshot(candidate(), 1)
    with pytest.raises(VisualSurfaceContractError):
        ShellCriticalSurfaceSnapshot(
            "os-shell", 1, 1, 1, catalog.fingerprint, catalog.manifest, (),
            catalog.failsafe, VisualCatalogStatus.VALID, "bad projection",
        )


def test_stack_sequence_is_unique_across_bands_and_depth_is_bounded():
    app_desc = app_descriptor()
    shell_desc = replace(shell_descriptor(), stack_sequence=app_desc.stack_sequence)
    manifest = ShellRequiredSurfaceManifest("desktop", "manifest/1", (
        RequiredSurfaceEntry("rail", shell_desc.ref, shell_desc.kind, RequiredSurfaceState.ALWAYS,
                             True, True, True, shell_desc.criticality, shell_desc.failure_action),
    ))
    with pytest.raises(VisualSurfaceContractError):
        candidate(descriptors=(app_desc, shell_desc), manifest=manifest)

    root = shell_descriptor()
    child_ref = VisualSurfaceRef("os-shell", 1, "child-depth", 1)
    child_model = SystemVisualModelRef("os-shell", 1, "child-depth-model", 1, sha("depth"),
                                       "shell-ui", 1, 128, "semantic/1")
    child = replace(root, ref=child_ref, content=child_model, parent=root.ref, stack_sequence=11,
                    bounds=LogicalRect("display-1-space", 1, 1, 10, 10, root.bounds.mapping),
                    criticality=VisualCriticality.OPTIONAL, failure_action=VisualFailureAction.REJECT_CANDIDATE)
    manifest = ShellRequiredSurfaceManifest("desktop", "manifest/1", (
        RequiredSurfaceEntry("rail", root.ref, root.kind, RequiredSurfaceState.ALWAYS,
                             True, True, True, root.criticality, root.failure_action),
    ))
    with pytest.raises(VisualSurfaceContractError):
        candidate(descriptors=(root, child), manifest=manifest, limit=limits(max_parent_depth=1))


def test_active_shell_failsafe_surface_requires_exact_failsafe_binding():
    with pytest.raises(VisualSurfaceContractError):
        candidate(failsafe=None)


def test_app_frame_coordinate_space_is_exact():
    desc = app_descriptor()
    with pytest.raises(VisualSurfaceContractError):
        replace(desc, content=replace(desc.content, coordinate_space_id="other-space"))


def test_candidate_fingerprint_is_verified_and_capacity_profile_is_exact():
    item = candidate()
    with pytest.raises(VisualSurfaceContractError):
        replace(item, candidate_fingerprint=sha("not-the-candidate"))
    mismatched_limits = limits(profile_id="other-profile")
    with pytest.raises(VisualSurfaceContractError):
        candidate(limit=mismatched_limits)


def test_descriptor_manifest_clip_and_identifier_capacities_are_enforced():
    desc = shell_descriptor()
    clip = LogicalRect("display-1-space", 0, 0, 10, 10, desc.display_mapping)
    clipped = replace(desc, clips=(clip, clip))
    with pytest.raises(VisualSurfaceContractError):
        candidate(descriptors=(clipped,), limit=limits(max_clips_per_surface=1))
    optional = replace(
        desc,
        ref=VisualSurfaceRef("os-shell", 1, "optional-status", 1),
        content=SystemVisualModelRef("os-shell", 1, "optional-status-model", 1, sha("optional"),
                                     "shell-ui", 1, 512, "semantic/1"),
        stack_sequence=11,
        criticality=VisualCriticality.OPTIONAL,
        failure_action=VisualFailureAction.REJECT_CANDIDATE,
    )
    manifest = ShellRequiredSurfaceManifest("desktop", "manifest/1", (
        RequiredSurfaceEntry("rail", desc.ref, desc.kind, RequiredSurfaceState.ALWAYS,
                             True, True, True, desc.criticality, desc.failure_action),
        RequiredSurfaceEntry("status", optional.ref, optional.kind, RequiredSurfaceState.WHEN_ACTIVE,
                             True, False, False, optional.criticality, optional.failure_action),
    ))
    with pytest.raises(VisualSurfaceContractError):
        candidate(descriptors=(desc, optional), manifest=manifest, limit=limits(max_manifest_entries=1))
    with pytest.raises(VisualSurfaceContractError):
        candidate(descriptors=(desc, optional), manifest=manifest, limit=limits(max_descriptors=1))
    with pytest.raises(VisualSurfaceContractError):
        candidate(limit=limits(max_identifier_bytes=4))


def test_mapping_stamp_revision_and_missing_parent_are_rejected():
    desc = shell_descriptor()
    mapping = refs()[2]
    with pytest.raises(VisualSurfaceContractError):
        candidate(mapping_stamps=(DisplayMappingStamp(mapping, 1, 2),))
    orphan = replace(desc, parent=VisualSurfaceRef("os-shell", 1, "missing", 1))
    with pytest.raises(VisualSurfaceContractError):
        candidate(descriptors=(orphan,))


def test_negative_zero_geometry_is_rejected():
    desc = shell_descriptor()
    negative_zero_bounds = LogicalRect("display-1-space", -0.0, 0, 1920, 64, desc.display_mapping)
    with pytest.raises(VisualSurfaceContractError):
        replace(desc, bounds=negative_zero_bounds)


def test_manifest_when_active_can_be_inactive_without_requiring_surface():
    desc = shell_descriptor()
    optional = replace(desc, criticality=VisualCriticality.OPTIONAL,
                       failure_action=VisualFailureAction.REJECT_CANDIDATE,
                       active=False, composition_eligible=False)
    manifest = ShellRequiredSurfaceManifest("desktop", "manifest/1", (
        RequiredSurfaceEntry("rail", optional.ref, optional.kind, RequiredSurfaceState.WHEN_ACTIVE,
                             False, False, False, optional.criticality, optional.failure_action),
    ))
    item = candidate(descriptors=(optional,), manifest=manifest, failsafe=None)
    assert item.manifest.entries[0].active is False
