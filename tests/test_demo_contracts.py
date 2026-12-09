from dataclasses import FrozenInstanceError, replace
import hashlib

import pytest

from runtime.demo_contracts import (
    DEMO_APP_DESCRIPTOR_SCHEMA, DEMO_CHECKPOINT_SCHEMA,
    DEMO_WORKSPACE_REF_SCHEMA, MAX_CHECKPOINT_APP_PAYLOAD_BYTES,
    MAX_CHECKPOINT_TOTAL_PAYLOAD_BYTES, DemoAppCapability, DemoAppCheckpoint,
    DemoAppDescriptor, DemoCheckpointEnvelope, DemoContractError,
    DemoFactoryKey, DemoWorkspacePath, DemoWorkspaceRef, canonical_bytes,
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def workspace():
    return DemoWorkspaceRef(DEMO_WORKSPACE_REF_SCHEMA, "demo-runtime", "documents", 1)


def descriptor(*, capabilities=None, **changes):
    values = dict(
        schema_version=DEMO_APP_DESCRIPTOR_SCHEMA,
        application_id="org.mainspace.text-editor",
        version="1.0.0",
        catalog_hash=sha(b"catalog"),
        root_node_id="node:app-root",
        entry_node_id="node:entry-v1",
        plan_hash=sha(b"plan"),
        artifact_digest=sha(b"artifact"),
        entry_interface="mainspace.app-interface/1",
        factory_key=DemoFactoryKey.TEXT_EDITOR_V1,
        capabilities=(
            DemoAppCapability.WORKSPACE_CREATE,
            DemoAppCapability.WORKSPACE_READ,
            DemoAppCapability.WORKSPACE_WRITE,
        ) if capabilities is None else capabilities,
        workspace_namespace="text-editor",
        data_schema_version="document-data/1",
        title_key="app.text-editor.title",
        icon_key="app.text-editor.icon",
        category="productivity",
    )
    values.update(changes)
    return DemoAppDescriptor(**values)


def app_state(app_id="org.mainspace.text-editor", payload=b'{"text":"hello"}'):
    return DemoAppCheckpoint(
        app_id, "1.0.0", "document-data/1", payload, sha(payload)
    )


def checkpoint(*, states=None, **changes):
    values = dict(
        schema_version=DEMO_CHECKPOINT_SCHEMA,
        owner_id="demo-runtime",
        owner_generation=1,
        generation=2,
        created_at_unix_ns=123456789,
        workspace_revision=int(sha(b"workspace")[:16], 16),
        workspace_manifest_sha256=sha(b"workspace"),
        app_states=(app_state(),) if states is None else states,
        previous_generation=1,
    )
    values.update(changes)
    return DemoCheckpointEnvelope(**values)


def test_descriptor_is_frozen_typed_and_fingerprinted():
    item = descriptor()
    assert len(item.descriptor_fingerprint) == 64
    with pytest.raises(FrozenInstanceError):
        item.version = "2.0.0"


@pytest.mark.parametrize("field,value", [
    ("schema_version", "mainspace.demo-app/1"),
    ("application_id", ""),
    ("version", " "),
    ("entry_node_id", ""),
    ("catalog_hash", "A" * 64),
    ("plan_hash", "not-a-digest"),
    ("artifact_digest", "f" * 63),
    ("factory_key", "runtime.import:arbitrary"),
    ("capabilities", [DemoAppCapability.WORKSPACE_READ]),
    ("workspace_namespace", "../outside"),
])
def test_descriptor_rejects_invalid_identity_schema_and_dynamic_factory(field, value):
    with pytest.raises(DemoContractError):
        descriptor(**{field: value})


def test_descriptor_capabilities_must_be_sorted_unique_and_typed():
    with pytest.raises(DemoContractError):
        descriptor(capabilities=(DemoAppCapability.WORKSPACE_WRITE,
                                DemoAppCapability.WORKSPACE_READ))
    with pytest.raises(DemoContractError):
        descriptor(capabilities=(DemoAppCapability.WORKSPACE_READ,
                                DemoAppCapability.WORKSPACE_READ))
    with pytest.raises(DemoContractError):
        descriptor(capabilities=("workspace.read",))


def test_descriptor_fingerprint_changes_with_artifact_or_capability():
    first = descriptor()
    second = replace(first, artifact_digest=sha(b"new artifact"))
    third = replace(first, capabilities=(DemoAppCapability.WORKSPACE_READ,))
    assert first.descriptor_fingerprint != second.descriptor_fingerprint
    assert first.descriptor_fingerprint != third.descriptor_fingerprint


def test_factory_keys_are_a_closed_static_allowlist():
    assert set(DemoFactoryKey) == {
        DemoFactoryKey.ENGINEERING_CALCULATOR_V1,
        DemoFactoryKey.TEXT_EDITOR_V1,
        DemoFactoryKey.FILE_MANAGER_V1,
    }
    with pytest.raises(ValueError):
        DemoFactoryKey("some.module:factory")


def test_workspace_reference_and_path_are_immutable_and_relative():
    ref = workspace()
    path = DemoWorkspacePath(ref, ("notes", "draft.txt"))
    assert not path.is_root
    assert DemoWorkspacePath(ref, ()).is_root
    with pytest.raises(FrozenInstanceError):
        path.components = ()
    with pytest.raises(DemoContractError):
        DemoWorkspacePath(ref, ("..", "outside"))
    with pytest.raises(DemoContractError):
        DemoWorkspacePath(ref, ("/etc/passwd",))
    with pytest.raises(DemoContractError):
        DemoWorkspacePath(ref, ("a\\b",))
    with pytest.raises(DemoContractError):
        DemoWorkspacePath(ref, ("bad\x00name",))
    with pytest.raises(DemoContractError):
        DemoWorkspacePath(ref, ["not", "a", "tuple"])


def test_workspace_reference_rejects_invalid_owner_namespace_and_generation():
    with pytest.raises(DemoContractError):
        DemoWorkspaceRef(DEMO_WORKSPACE_REF_SCHEMA, "", "docs", 1)
    with pytest.raises(DemoContractError):
        DemoWorkspaceRef(DEMO_WORKSPACE_REF_SCHEMA, "owner", "../docs", 1)
    with pytest.raises(DemoContractError):
        DemoWorkspaceRef(DEMO_WORKSPACE_REF_SCHEMA, "owner", "docs", 0)
    with pytest.raises(DemoContractError):
        DemoWorkspaceRef("wrong/schema", "owner", "docs", 1)


def test_checkpoint_app_state_validates_immutable_payload_and_hash():
    payload = b'{"text":"hello"}'
    state = app_state(payload=payload)
    assert state.payload_sha256 == sha(payload)
    with pytest.raises(DemoContractError):
        DemoAppCheckpoint("app", "1", "schema", bytearray(payload), sha(payload))
    with pytest.raises(DemoContractError):
        DemoAppCheckpoint("app", "1", "schema", payload, sha(b"wrong"))
    with pytest.raises(DemoContractError):
        DemoAppCheckpoint("app", "1", "schema", b"x" * (MAX_CHECKPOINT_APP_PAYLOAD_BYTES + 1),
                          sha(b"x" * (MAX_CHECKPOINT_APP_PAYLOAD_BYTES + 1)))


def test_checkpoint_envelope_is_canonical_immutable_and_keeps_previous_generation():
    item = checkpoint()
    assert item.total_payload_bytes == len(app_state().payload)
    assert len(item.fingerprint) == 64
    assert canonical_bytes(item) == canonical_bytes(item)
    with pytest.raises(FrozenInstanceError):
        item.generation = 3
    with pytest.raises(DemoContractError):
        checkpoint(previous_generation=2)
    with pytest.raises(DemoContractError):
        checkpoint(previous_generation=0)


def test_checkpoint_rejects_unknown_schema_invalid_counters_and_duplicate_apps():
    with pytest.raises(DemoContractError):
        checkpoint(schema_version="checkpoint/unknown")
    with pytest.raises(DemoContractError):
        checkpoint(owner_generation=True)
    with pytest.raises(DemoContractError):
        checkpoint(generation=0)
    with pytest.raises(DemoContractError):
        checkpoint(created_at_unix_ns=0)
    with pytest.raises(DemoContractError):
        checkpoint(states=(app_state(), app_state()))
    with pytest.raises(DemoContractError):
        checkpoint(workspace_revision=7)
    with pytest.raises(DemoContractError):
        checkpoint(workspace_manifest_sha256="f" * 64)


def test_checkpoint_app_states_must_be_sorted_and_total_payload_bounded():
    a = app_state("app.a", b"a")
    b = app_state("app.b", b"b")
    with pytest.raises(DemoContractError):
        checkpoint(states=(b, a))
    payload = b"x" * MAX_CHECKPOINT_APP_PAYLOAD_BYTES
    states = tuple(app_state(f"app.{index}", payload) for index in range(4))
    extra = app_state("app.z-extra", b"x")
    with pytest.raises(DemoContractError):
        checkpoint(states=states + (extra,))


def test_canonical_bytes_rejects_mutable_or_executable_objects():
    class Arbitrary:
        pass

    with pytest.raises(DemoContractError):
        canonical_bytes(Arbitrary())
