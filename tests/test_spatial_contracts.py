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
    }
    for path in Path("runtime").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        definitions = [node.name for node in tree.body if isinstance(node, ast.ClassDef) and node.name in names]
        if path.name == "spatial_contracts.py":
            assert set(definitions) == names
            assert len(definitions) == len(names)
        else:
            assert not definitions, f"duplicate shared type definitions in {path}: {definitions}"
