"""Pure in-memory tests for neutral spatial owner contracts and compatibility exports."""
from dataclasses import FrozenInstanceError

import pytest

import runtime.spatial_contracts as shared
import runtime.window_manager_model as wm_model
import runtime.window_manager as wm_runtime
import runtime.window_manager_replay as wm_replay


def test_spatial_contract_version_is_explicit():
    assert shared.SPATIAL_CONTRACT_VERSION == "spatial/1"


def test_window_manager_model_reexports_shared_identity_types_by_identity():
    names = (
        "AppDefinitionRef", "AppInstanceRef", "AppRuntimeState", "WindowRef",
        "WindowLifecycle", "WindowVisibility", "WorkspaceRef", "DisplayMappingRef",
        "LogicalRect", "FocusRequest", "FocusOutcomeKind", "FocusOutcome",
        "WorkspaceSelectionRequest", "PresentationOutcomeKind", "PresentationOutcome",
    )
    for name in names:
        assert getattr(wm_model, name) is getattr(shared, name)


def test_window_manager_model_error_is_compatibility_alias():
    assert wm_model.ModelError is shared.SpatialContractError
    with pytest.raises(wm_model.ModelError):
        shared.WindowRef("", "bad", 1)


def test_window_manager_runtime_reexports_shared_projection_types_by_identity():
    assert wm_runtime.WindowProjection is shared.WindowProjection
    assert wm_runtime.WindowProjectionAck is shared.WindowProjectionAck
    assert wm_runtime.WindowProjectionOutcome is shared.WindowProjectionOutcome


def test_fake_shell_replay_values_are_shared_projection_ack_aliases():
    assert wm_replay.ShellProjection is shared.WindowProjectionAck
    assert wm_replay.ShellCompositionOutcomeKind is shared.WindowProjectionOutcome


def test_positional_identity_constructor_compatibility_is_preserved():
    app_def = shared.AppDefinitionRef("registry", "app.demo", "1.2", "hash-v1")
    app = shared.AppInstanceRef("supervisor", "instance-1", 3, "app.demo", "1.2")
    window = shared.WindowRef("window-manager", "window-1", 2)
    workspace = shared.WorkspaceRef("workspace-service", "workspace-1", 4)
    mapping = shared.DisplayMappingRef("display-provider", "display-1", 5)
    rect = shared.LogicalRect("logical-space", 10, 20, 400, 300, mapping)
    assert (app_def.application_id, app.application_version) == ("app.demo", "1.2")
    assert (window.generation, workspace.generation, mapping.generation) == (2, 4, 5)
    assert rect.mapping is mapping


def test_positional_focus_and_presentation_outcome_constructor_compatibility():
    window = shared.WindowRef("window-manager", "window-focus", 1)
    focus = shared.FocusOutcome("focus-policy", 7, window, 12,
                                shared.FocusOutcomeKind.GRANTED, "accepted")
    presentation = shared.PresentationOutcome(
        "presentation-supervisor", window, 12,
        shared.PresentationOutcomeKind.PENDING, "waiting",
    )
    assert focus.focus_generation == 7 and focus.source_revision == 12
    assert presentation.source_revision == 12


def test_projection_values_are_frozen_and_preserve_field_order():
    app = shared.AppInstanceRef("supervisor", "instance-projection", 1, "app", "1")
    window = shared.WindowRef("window-manager", "window-projection", 1)
    workspace = shared.WorkspaceRef("workspace-service", "workspace-projection", 1)
    mapping = shared.DisplayMappingRef("display-provider", "display-projection", 1)
    geometry = shared.LogicalRect("logical-space", 0, 0, 100, 100, mapping)
    projection = shared.WindowProjection(
        "shell-composition", "window-manager", 1, window, 9, app, workspace,
        geometry, shared.WindowLifecycle.READY, shared.WindowVisibility.VISIBLE,
        shared.AppRuntimeState.RUNNING, True,
    )
    ack = shared.WindowProjectionAck(
        "shell-composition", window, 9,
        shared.WindowProjectionOutcome.ACCEPTED, "accepted",
    )
    assert projection.target is window and projection.source_revision == 9
    assert ack.target is window and ack.source_revision == 9
    with pytest.raises(FrozenInstanceError):
        projection.source_revision = 10
    with pytest.raises(FrozenInstanceError):
        ack.reason = "mutated"


def test_enum_values_are_stable_for_cross_owner_exchange():
    assert shared.WindowLifecycle.READY.value == "ready"
    assert shared.WindowVisibility.MINIMIZED.value == "minimized"
    assert shared.FocusOutcomeKind.PREEMPTED.value == "preempted"
    assert shared.PresentationOutcomeKind.UNAVAILABLE.value == "unavailable"
    assert shared.WindowProjectionOutcome.ACCEPTED.value == "accepted"
    assert shared.AppRuntimeState.RUNNING.value == "running"



def test_projection_validation_preserves_legacy_string_length_behavior():
    app = shared.AppInstanceRef("supervisor", "instance-long-owner", 1, "app", "1")
    window = shared.WindowRef("window-manager", "window-long-owner", 1)
    workspace = shared.WorkspaceRef("workspace-service", "workspace-long-owner", 1)
    mapping = shared.DisplayMappingRef("display-provider", "display-long-owner", 1)
    geometry = shared.LogicalRect("logical-space", 0, 0, 10, 10, mapping)
    long_owner = "o" * 300
    projection = shared.WindowProjection(
        long_owner, long_owner, 1, window, 1, app, workspace, geometry,
        shared.WindowLifecycle.READY, shared.WindowVisibility.VISIBLE,
        shared.AppRuntimeState.RUNNING, True,
    )
    ack = shared.WindowProjectionAck(
        long_owner, window, 1, shared.WindowProjectionOutcome.ACCEPTED, long_owner,
    )
    assert projection.shell_owner == long_owner
    assert ack.reason == long_owner


def test_shared_module_imports_only_standard_library_contract_dependencies():
    import ast
    from pathlib import Path

    tree = ast.parse(Path(shared.__file__).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported <= {"dataclasses", "enum", "math", "__future__"}


def test_extracted_shared_type_definitions_exist_only_in_neutral_module():
    import ast
    from pathlib import Path

    names = {
        "AppDefinitionRef", "AppInstanceRef", "AppRuntimeState", "WindowRef",
        "WindowLifecycle", "WindowVisibility", "WorkspaceRef", "DisplayMappingRef",
        "LogicalRect", "FocusRequest", "FocusOutcomeKind", "FocusOutcome",
        "WorkspaceSelectionRequest", "PresentationOutcomeKind", "PresentationOutcome",
        "WindowProjectionOutcome", "WindowProjection", "WindowProjectionAck",
        "FocusTargetKind", "FocusTargetRef", "FocusScopeKind", "FocusScopeSnapshot",
        "FocusTransitionIntent", "FocusTransitionRequest", "FocusTransitionOutcome",
        "FocusRestorationToken", "ShellCompositionOutcome", "ShellCompositionTransactionRef",
        "ShellCompositionAck",
    }
    for path in Path("runtime").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        definitions = [node.name for node in tree.body if isinstance(node, ast.ClassDef) and node.name in names]
        if path.name == "spatial_contracts.py":
            assert set(definitions) == names
            assert len(definitions) == len(names)
        else:
            assert not definitions, f"duplicate shared type definitions in {path}: {definitions}"


def _focus_scope(*, kind=shared.FocusScopeKind.ROOT, blocks=False,
                 preempt=None, allowed=(), shell_targets=None, revision=0):
    shell_owner = "os-shell"
    safe = shared.FocusTargetRef(
        shell_owner, "system-rail", 1, shared.FocusTargetKind.SHELL_SURFACE,
    )
    targets = tuple(shell_targets or (safe,))
    return shared.FocusScopeSnapshot(
        shell_owner, 1, revision, "scope-root", 1, kind, blocks,
        targets, tuple(allowed), preempt, safe,
    )


def test_focus_target_ref_adapts_window_ref_without_identity_loss():
    window = shared.WindowRef("window-manager", "window-1", 4)
    target = shared.FocusTargetRef.from_window_ref(window)
    assert target == shared.FocusTargetRef(
        "window-manager", "window-1", 4, shared.FocusTargetKind.WINDOW,
    )
    assert target.to_window_ref() == window


def test_shell_focus_target_never_coerces_to_window_ref():
    shell = shared.FocusTargetRef(
        "os-shell", "system-tray", 2, shared.FocusTargetKind.SHELL_SURFACE,
    )
    with pytest.raises(shared.SpatialContractError):
        shell.to_window_ref()


def test_focus_target_ref_requires_typed_kind_and_positive_generation():
    with pytest.raises(shared.SpatialContractError):
        shared.FocusTargetRef("owner", "target", 1, "window")
    with pytest.raises(shared.SpatialContractError):
        shared.FocusTargetRef("owner", "target", True, shared.FocusTargetKind.WINDOW)


def test_root_focus_scope_has_shell_safe_anchor_and_is_immutable():
    scope = _focus_scope()
    assert scope.safe_anchor.target_id == "system-rail"
    assert scope.kind == shared.FocusScopeKind.ROOT
    with pytest.raises(FrozenInstanceError):
        scope.revision = 2


def test_focus_scope_requires_shell_owned_targets_and_safe_anchor():
    foreign = shared.FocusTargetRef(
        "foreign-shell", "tray", 1, shared.FocusTargetKind.SHELL_SURFACE,
    )
    with pytest.raises(shared.SpatialContractError):
        _focus_scope(shell_targets=(foreign,))
    with pytest.raises(shared.SpatialContractError):
        shared.FocusScopeSnapshot(
            "os-shell", 1, 0, "scope", 1, shared.FocusScopeKind.ROOT,
            False, (), (), None,
            shared.FocusTargetRef("os-shell", "missing", 1, shared.FocusTargetKind.SHELL_SURFACE),
        )


def test_focus_scope_rejects_duplicate_targets():
    rail = shared.FocusTargetRef("os-shell", "rail", 1, shared.FocusTargetKind.SHELL_SURFACE)
    with pytest.raises(shared.SpatialContractError):
        _focus_scope(shell_targets=(rail, rail))




def test_focus_scope_rejects_allowed_shell_target_outside_snapshot():
    rail = shared.FocusTargetRef("os-shell", "system-rail", 1, shared.FocusTargetKind.SHELL_SURFACE)
    missing = shared.FocusTargetRef("os-shell", "missing-tray", 1, shared.FocusTargetKind.SHELL_SURFACE)
    with pytest.raises(shared.SpatialContractError):
        _focus_scope(allowed=(missing,), shell_targets=(rail,))


def test_blocking_focus_scope_requires_preemption_target_in_allowed_set():
    tray = shared.FocusTargetRef("os-shell", "system-tray", 1, shared.FocusTargetKind.SHELL_SURFACE)
    with pytest.raises(shared.SpatialContractError):
        _focus_scope(kind=shared.FocusScopeKind.OS_MODAL, blocks=True)
    with pytest.raises(shared.SpatialContractError):
        _focus_scope(kind=shared.FocusScopeKind.OS_MODAL, blocks=True,
                     preempt=tray, allowed=())


def test_valid_os_modal_focus_scope_binds_preempt_target():
    rail = shared.FocusTargetRef("os-shell", "system-rail", 1, shared.FocusTargetKind.SHELL_SURFACE)
    tray = shared.FocusTargetRef("os-shell", "system-tray", 1, shared.FocusTargetKind.SHELL_SURFACE)
    scope = _focus_scope(kind=shared.FocusScopeKind.OS_MODAL, blocks=True,
                         preempt=tray, allowed=(tray,), shell_targets=(rail, tray))
    assert scope.preempt_target == tray
    assert scope.allowed_targets == (tray,)


def test_root_focus_scope_cannot_block_or_preempt():
    rail = shared.FocusTargetRef("os-shell", "system-rail", 1, shared.FocusTargetKind.SHELL_SURFACE)
    with pytest.raises(shared.SpatialContractError):
        _focus_scope(blocks=True, preempt=rail, allowed=(rail,))


def test_focus_transition_request_binds_requester_target_and_scope():
    target = shared.FocusTargetRef.from_window_ref(
        shared.WindowRef("window-manager", "window-1", 1),
    )
    request = shared.FocusTransitionRequest(
        "focus-request-1", "window-manager", 2, 12, target,
        shared.FocusTransitionIntent.EXPLICIT, "user activated window",
        "focus-idem-1", "focus-fingerprint-1", "os-shell", 1, 4,
    )
    assert request.target == target
    assert request.requester_generation == 2
    assert request.scope_revision == 4
    with pytest.raises(FrozenInstanceError):
        request.reason = "mutated"


def test_focus_transition_request_rejects_invalid_intent_and_revision():
    target = shared.FocusTargetRef.from_window_ref(
        shared.WindowRef("window-manager", "window-1", 1),
    )
    with pytest.raises(shared.SpatialContractError):
        shared.FocusTransitionRequest(
            "request", "requester", 1, 0, target, "explicit", "reason",
            "idem", "fingerprint", "os-shell", 1, 0,
        )
    with pytest.raises(shared.SpatialContractError):
        shared.FocusTransitionRequest(
            "request", "requester", 1, -1, target, shared.FocusTransitionIntent.EXPLICIT,
            "reason", "idem", "fingerprint", "os-shell", 1, 0,
        )


def test_focus_transition_outcome_preserves_generic_target_and_window_projection():
    window = shared.WindowRef("window-manager", "window-1", 1)
    target = shared.FocusTargetRef.from_window_ref(window)
    outcome = shared.FocusTransitionOutcome(
        "focus-policy", 3, "request-1", "fingerprint-1", "window-manager", 2,
        target, 12, "os-shell", 1, 4, shared.FocusOutcomeKind.GRANTED, "granted",
    )
    projected = outcome.to_window_outcome()
    assert projected == shared.FocusOutcome(
        "focus-policy", 3, window, 12, shared.FocusOutcomeKind.GRANTED, "granted",
    )


def test_shell_focus_transition_outcome_cannot_project_to_window_manager():
    target = shared.FocusTargetRef(
        "os-shell", "system-tray", 1, shared.FocusTargetKind.SHELL_SURFACE,
    )
    outcome = shared.FocusTransitionOutcome(
        "focus-policy", 3, "request-1", "fingerprint-1", "os-shell", 1,
        target, 12, "os-shell", 1, 4, shared.FocusOutcomeKind.GRANTED, "granted",
    )
    with pytest.raises(shared.SpatialContractError):
        outcome.to_window_outcome()


def test_focus_restoration_token_binds_target_workspace_and_scope():
    target = shared.FocusTargetRef.from_window_ref(
        shared.WindowRef("window-manager", "window-1", 3),
    )
    workspace = shared.WorkspaceRef("workspace-service", "workspace-1", 2)
    token = shared.FocusRestorationToken(
        "restore-token-1", "focus-policy", 5, target, workspace,
        "os-shell", "tray-scope", 2, 18,
    )
    assert token.previous_target == target
    assert token.previous_workspace == workspace
    with pytest.raises(FrozenInstanceError):
        token.scope_generation = 3


def test_shell_restoration_target_cannot_claim_app_workspace():
    target = shared.FocusTargetRef(
        "os-shell", "safe-anchor", 1, shared.FocusTargetKind.SHELL_SURFACE,
    )
    workspace = shared.WorkspaceRef("workspace-service", "workspace-1", 1)
    with pytest.raises(shared.SpatialContractError):
        shared.FocusRestorationToken(
            "token", "focus-policy", 1, target, workspace,
            "os-shell", "root", 1, 0,
        )


def test_new_focus_contract_values_are_defined_only_in_neutral_module():
    import ast
    from pathlib import Path

    names = {
        "FocusTargetKind", "FocusTargetRef", "FocusScopeKind", "FocusScopeSnapshot",
        "FocusTransitionIntent", "FocusTransitionRequest", "FocusTransitionOutcome",
        "FocusRestorationToken", "ShellCompositionOutcome", "ShellCompositionTransactionRef",
        "ShellCompositionAck",
    }
    for path in Path("runtime").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        definitions = [node.name for node in tree.body if isinstance(node, ast.ClassDef) and node.name in names]
        if path.name == "spatial_contracts.py":
            assert set(definitions) == names
            assert len(definitions) == len(names)
        else:
            assert not definitions, f"duplicate focus contract definitions in {path}: {definitions}"



def _shell_transaction(**overrides):
    values = dict(
        contract_version=shared.SHELL_COMPOSITION_CONTRACT_VERSION,
        transaction_id="shell-tx-1", transaction_sequence=1,
        idempotency_key="shell-idem-1", fingerprint="a" * 64,
        shell_owner="os-shell", shell_owner_generation=1,
        window_owner="window-manager", window_owner_generation=2,
        source_revision=0,
        display_mapping=shared.DisplayMappingRef("display-provider", "display-1", 3),
        display_mapping_owner_generation=4, display_mapping_revision=5,
        active_workspace=shared.WorkspaceRef("workspace-service", "workspace-1", 6),
        surface_catalog_revision=7, composition_policy_revision=8,
    )
    values.update(overrides)
    return shared.ShellCompositionTransactionRef(**values)


def test_shell_composition_contract_is_additive_and_versioned():
    assert shared.SHELL_COMPOSITION_CONTRACT_VERSION == "shell-composition/1"
    assert shared.SPATIAL_CONTRACT_VERSION == "spatial/1"
    for name in ("SHELL_COMPOSITION_CONTRACT_VERSION", "ShellCompositionOutcome",
                 "ShellCompositionTransactionRef", "ShellCompositionAck"):
        assert name in shared.__all__
        assert getattr(shared, name) is not None


def test_shell_composition_transaction_preserves_frozen_field_order_and_optional_workspace():
    from dataclasses import FrozenInstanceError, fields
    tx = _shell_transaction(active_workspace=None)
    assert [item.name for item in fields(tx)] == [
        "contract_version", "transaction_id", "transaction_sequence", "idempotency_key",
        "fingerprint", "shell_owner", "shell_owner_generation", "window_owner",
        "window_owner_generation", "source_revision", "display_mapping",
        "display_mapping_owner_generation", "display_mapping_revision", "active_workspace",
        "surface_catalog_revision", "composition_policy_revision",
    ]
    assert tx.source_revision == 0 and tx.active_workspace is None
    with pytest.raises(FrozenInstanceError):
        tx.transaction_sequence = 2


@pytest.mark.parametrize("field,value", [
    ("contract_version", "spatial/1"), ("transaction_id", ""),
    ("idempotency_key", " "), ("shell_owner", ""), ("window_owner", ""),
    ("fingerprint", "A" * 64), ("fingerprint", "a" * 63),
    ("fingerprint", "g" * 64), ("display_mapping", "display-1"),
    ("active_workspace", "workspace-1"),
])
def test_shell_composition_transaction_rejects_invalid_identity_and_types(field, value):
    with pytest.raises(shared.SpatialContractError):
        _shell_transaction(**{field: value})


@pytest.mark.parametrize("field", [
    "transaction_sequence", "shell_owner_generation", "window_owner_generation",
    "display_mapping_owner_generation", "display_mapping_revision",
    "surface_catalog_revision", "composition_policy_revision",
])
def test_shell_composition_transaction_rejects_non_positive_and_bool_generations(field):
    for value in (0, -1, True):
        with pytest.raises(shared.SpatialContractError):
            _shell_transaction(**{field: value})


def test_shell_composition_transaction_rejects_invalid_source_revision():
    for value in (-1, True, 1.5):
        with pytest.raises(shared.SpatialContractError):
            _shell_transaction(source_revision=value)


def test_shell_composition_ack_validates_receipt_and_revision_invariants():
    tx = _shell_transaction()
    committed = shared.ShellCompositionAck(tx, 1, shared.ShellCompositionOutcome.COMMITTED, "promoted")
    duplicate = shared.ShellCompositionAck(tx, 1, shared.ShellCompositionOutcome.DUPLICATE, "replayed")
    rejected = shared.ShellCompositionAck(tx, 0, shared.ShellCompositionOutcome.REJECTED, "invalid")
    assert committed.transaction is tx and duplicate.composition_revision == 1
    assert rejected.composition_revision == 0
    for outcome in (shared.ShellCompositionOutcome.COMMITTED, shared.ShellCompositionOutcome.DUPLICATE):
        with pytest.raises(shared.SpatialContractError):
            shared.ShellCompositionAck(tx, 0, outcome, "invalid revision")
    for revision in (-1, True, 1.5):
        with pytest.raises(shared.SpatialContractError):
            shared.ShellCompositionAck(tx, revision, shared.ShellCompositionOutcome.STALE, "stale")
    with pytest.raises(shared.SpatialContractError):
        shared.ShellCompositionAck(tx, 0, "rejected", "bad enum")
    with pytest.raises(shared.SpatialContractError):
        shared.ShellCompositionAck("not-a-transaction", 1, shared.ShellCompositionOutcome.COMMITTED, "bad ref")
    with pytest.raises(FrozenInstanceError):
        committed.reason = "mutated"


def test_shell_composition_outcome_values_are_stable():
    assert [item.value for item in shared.ShellCompositionOutcome] == [
        "committed", "duplicate", "rejected", "stale", "unavailable", "backpressure",
    ]


def test_generic_interaction_target_and_hit_test_results_are_typed_and_fail_closed():
    from runtime.spatial_contracts import (
        DisplayMappingRef, HitTestOutcome, HitTestResult, InteractionSceneSnapshot,
        InteractionTargetKind, InteractionTargetRef, ShellCompositionTransactionRef,
    )
    mapping = DisplayMappingRef("display", "d0", 1)
    tx = ShellCompositionTransactionRef(
        "shell-composition/1", "tx-hit", 1, "idem-hit", "b" * 64,
        "shell", 2, "wm", 3, 8, mapping, 4, 5, None, 6, 7,
    )
    scene = InteractionSceneSnapshot("scene", 1, 4, 2, tx, mapping)
    target = InteractionTargetRef("composer", "region-1", 1, InteractionTargetKind.COMPOSER_REGION)
    hit = HitTestResult(scene, HitTestOutcome.HIT, target, mapping,
                        "display_logical", 10, 20, "pointer", "topmost eligible target")
    assert hit.target is target
    miss = HitTestResult(scene, HitTestOutcome.NO_TARGET, None, mapping,
                         "display_logical", 10, 20, "pointer", "outside input region")
    assert miss.target is None
    with pytest.raises(shared.SpatialContractError):
        HitTestResult(scene, HitTestOutcome.STALE, target, mapping,
                      "display_logical", 10, 20, "pointer", "stale scene")
