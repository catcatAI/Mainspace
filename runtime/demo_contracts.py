"""Neutral immutable contracts for the first local Mainspace Demo.

This module is data-only: it imports no Graph owner, UI, filesystem, storage,
cloud, process, or application implementation module.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, fields
from enum import Enum
import hashlib
import json
import re
import unicodedata


DEMO_APP_DESCRIPTOR_SCHEMA = "mainspace.demo-app/2"
DEMO_WORKSPACE_REF_SCHEMA = "mainspace.demo-workspace-ref/1"
DEMO_CHECKPOINT_SCHEMA = "mainspace.demo-checkpoint/2"

MAX_IDENTIFIER_BYTES = 256
MAX_PATH_COMPONENT_BYTES = 255
MAX_WORKSPACE_PATH_BYTES = 4096
MAX_WORKSPACE_PATH_COMPONENTS = 64
MAX_CAPABILITIES_PER_APP = 8
MAX_CHECKPOINT_APP_STATES = 8
MAX_CHECKPOINT_APP_PAYLOAD_BYTES = 1 * 1024 * 1024
MAX_CHECKPOINT_TOTAL_PAYLOAD_BYTES = 4 * 1024 * 1024
UINT64_MAX = (1 << 64) - 1
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_TOKEN_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")


class DemoContractError(ValueError):
    """Invalid or out-of-profile Demo contract value."""


class DemoFactoryKey(str, Enum):
    """Closed set of reviewed, statically imported first-party factories."""

    ENGINEERING_CALCULATOR_V1 = "engineering-calculator-v1"
    TEXT_EDITOR_V1 = "text-editor-v1"
    FILE_MANAGER_V1 = "file-manager-v1"


class DemoAppCapability(str, Enum):
    WORKSPACE_LIST = "workspace.list"
    WORKSPACE_READ = "workspace.read"
    WORKSPACE_CREATE = "workspace.create"
    WORKSPACE_WRITE = "workspace.write"
    WORKSPACE_RENAME = "workspace.rename"
    WORKSPACE_DELETE = "workspace.delete"
    CHECKPOINT_READ = "checkpoint.read"
    CHECKPOINT_WRITE = "checkpoint.write"


def _identifier(value: object, label: str, *, max_bytes: int = MAX_IDENTIFIER_BYTES) -> None:
    if not isinstance(value, str) or not value or value != value.strip():
        raise DemoContractError(f"{label} must be a non-empty normalized string")
    if value != unicodedata.normalize("NFC", value):
        raise DemoContractError(f"{label} must be NFC-normalized")
    try:
        encoded = value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise DemoContractError(f"{label} must be valid UTF-8") from exc
    if len(encoded) > max_bytes:
        raise DemoContractError(f"{label} exceeds {max_bytes} UTF-8 bytes")
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value):
        raise DemoContractError(f"{label} contains a control character")


def _token(value: object, label: str) -> None:
    _identifier(value, label, max_bytes=128)
    if not _TOKEN_RE.fullmatch(value):
        raise DemoContractError(f"{label} must be a lowercase token")


def _uint(value: object, label: str, *, positive: bool = False) -> None:
    minimum = 1 if positive else 0
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= UINT64_MAX:
        qualifier = "positive" if positive else "non-negative"
        raise DemoContractError(f"{label} must be a {qualifier} uint64")


def _sha256(value: object, label: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise DemoContractError(f"{label} must be a lowercase SHA-256 digest")


def _canonical(value: object) -> object:
    if isinstance(value, Enum):
        return value.value
    if hasattr(value, "__dataclass_fields__"):
        return {item.name: _canonical(getattr(value, item.name)) for item in fields(value)}
    if isinstance(value, tuple):
        return [_canonical(item) for item in value]
    if isinstance(value, bytes):
        return {"$bytes_b64": base64.b64encode(value).decode("ascii")}
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    raise DemoContractError(f"unsupported canonical value type: {type(value).__name__}")


def canonical_bytes(value: object) -> bytes:
    try:
        return json.dumps(
            _canonical(value), ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        if isinstance(exc, DemoContractError):
            raise
        raise DemoContractError("value cannot be canonically encoded") from exc


def canonical_sha256(value: object) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


@dataclass(frozen=True, slots=True)
class DemoAppDescriptor:
    schema_version: str
    application_id: str
    version: str
    catalog_hash: str
    root_node_id: str
    entry_node_id: str
    plan_hash: str
    artifact_digest: str
    entry_interface: str
    factory_key: DemoFactoryKey
    capabilities: tuple[DemoAppCapability, ...]
    workspace_namespace: str
    data_schema_version: str
    title_key: str
    icon_key: str
    category: str

    def __post_init__(self) -> None:
        if self.schema_version != DEMO_APP_DESCRIPTOR_SCHEMA:
            raise DemoContractError("unsupported Demo application descriptor schema")
        for name in ("application_id", "version", "root_node_id", "entry_node_id", "entry_interface",
                     "data_schema_version", "title_key", "icon_key", "category"):
            _identifier(getattr(self, name), name)
        _token(self.workspace_namespace, "workspace_namespace")
        for name in ("catalog_hash", "plan_hash", "artifact_digest"):
            _sha256(getattr(self, name), name)
        if not isinstance(self.factory_key, DemoFactoryKey):
            raise DemoContractError("factory_key must be a closed DemoFactoryKey")
        if not isinstance(self.capabilities, tuple):
            raise DemoContractError("capabilities must be an immutable tuple")
        if len(self.capabilities) > MAX_CAPABILITIES_PER_APP:
            raise DemoContractError("too many application capabilities")
        if any(not isinstance(item, DemoAppCapability) for item in self.capabilities):
            raise DemoContractError("capabilities contain an unknown value")
        values = tuple(item.value for item in self.capabilities)
        if values != tuple(sorted(set(values))):
            raise DemoContractError("capabilities must be sorted and unique")

    @property
    def descriptor_fingerprint(self) -> str:
        return canonical_sha256(self)


@dataclass(frozen=True, slots=True)
class DemoWorkspaceRef:
    schema_version: str
    owner_id: str
    namespace_id: str
    generation: int

    def __post_init__(self) -> None:
        if self.schema_version != DEMO_WORKSPACE_REF_SCHEMA:
            raise DemoContractError("unsupported Demo workspace reference schema")
        _identifier(self.owner_id, "workspace owner_id")
        _token(self.namespace_id, "workspace namespace_id")
        _uint(self.generation, "workspace generation", positive=True)


@dataclass(frozen=True, slots=True)
class DemoWorkspacePath:
    workspace: DemoWorkspaceRef
    components: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.workspace, DemoWorkspaceRef):
            raise DemoContractError("workspace path requires a DemoWorkspaceRef")
        if not isinstance(self.components, tuple):
            raise DemoContractError("workspace path components must be an immutable tuple")
        if len(self.components) > MAX_WORKSPACE_PATH_COMPONENTS:
            raise DemoContractError("workspace path has too many components")
        total = 0
        for component in self.components:
            _identifier(component, "workspace path component",
                        max_bytes=MAX_PATH_COMPONENT_BYTES)
            if component in {".", ".."} or "/" in component or "\\" in component:
                raise DemoContractError("workspace path component is not a single safe name")
            total += len(component.encode("utf-8")) + 1
        if total > MAX_WORKSPACE_PATH_BYTES:
            raise DemoContractError("workspace path exceeds byte limit")

    @property
    def is_root(self) -> bool:
        return not self.components


@dataclass(frozen=True, slots=True)
class DemoAppCheckpoint:
    application_id: str
    application_version: str
    data_schema_version: str
    payload: bytes
    payload_sha256: str

    def __post_init__(self) -> None:
        _identifier(self.application_id, "checkpoint application_id")
        _identifier(self.application_version, "checkpoint application_version")
        _identifier(self.data_schema_version, "checkpoint data_schema_version")
        if not isinstance(self.payload, bytes):
            raise DemoContractError("checkpoint payload must be immutable bytes")
        if len(self.payload) > MAX_CHECKPOINT_APP_PAYLOAD_BYTES:
            raise DemoContractError("per-application checkpoint payload exceeds byte limit")
        _sha256(self.payload_sha256, "checkpoint payload_sha256")
        if hashlib.sha256(self.payload).hexdigest() != self.payload_sha256:
            raise DemoContractError("checkpoint payload digest mismatch")


@dataclass(frozen=True, slots=True)
class DemoCheckpointEnvelope:
    schema_version: str
    owner_id: str
    owner_generation: int
    generation: int
    created_at_unix_ns: int
    workspace_revision: int
    workspace_manifest_sha256: str
    app_states: tuple[DemoAppCheckpoint, ...]
    previous_generation: int | None = None

    def __post_init__(self) -> None:
        if self.schema_version != DEMO_CHECKPOINT_SCHEMA:
            raise DemoContractError("unsupported Demo checkpoint schema")
        _identifier(self.owner_id, "checkpoint owner_id")
        _uint(self.owner_generation, "checkpoint owner_generation", positive=True)
        _uint(self.generation, "checkpoint generation", positive=True)
        _uint(self.created_at_unix_ns, "checkpoint created_at_unix_ns", positive=True)
        _uint(self.workspace_revision, "checkpoint workspace_revision")
        _sha256(self.workspace_manifest_sha256, "workspace_manifest_sha256")
        if int(self.workspace_manifest_sha256[:16], 16) != self.workspace_revision:
            raise DemoContractError("workspace_revision does not match manifest digest prefix")
        if self.previous_generation is not None:
            _uint(self.previous_generation, "previous_generation", positive=True)
            if self.previous_generation >= self.generation:
                raise DemoContractError("previous_generation must be older than generation")
        if not isinstance(self.app_states, tuple):
            raise DemoContractError("app_states must be an immutable tuple")
        if len(self.app_states) > MAX_CHECKPOINT_APP_STATES:
            raise DemoContractError("too many application checkpoint states")
        if any(not isinstance(item, DemoAppCheckpoint) for item in self.app_states):
            raise DemoContractError("app_states contain an invalid checkpoint")
        ids = tuple(item.application_id for item in self.app_states)
        if ids != tuple(sorted(set(ids))):
            raise DemoContractError("app_states must be sorted by unique application_id")
        total = sum(len(item.payload) for item in self.app_states)
        if total > MAX_CHECKPOINT_TOTAL_PAYLOAD_BYTES:
            raise DemoContractError("total checkpoint payload exceeds byte limit")

    @property
    def total_payload_bytes(self) -> int:
        return sum(len(item.payload) for item in self.app_states)

    @property
    def fingerprint(self) -> str:
        return canonical_sha256(self)


__all__ = [
    "DEMO_APP_DESCRIPTOR_SCHEMA", "DEMO_WORKSPACE_REF_SCHEMA",
    "DEMO_CHECKPOINT_SCHEMA", "MAX_IDENTIFIER_BYTES",
    "MAX_PATH_COMPONENT_BYTES", "MAX_WORKSPACE_PATH_BYTES",
    "MAX_WORKSPACE_PATH_COMPONENTS", "MAX_CAPABILITIES_PER_APP",
    "MAX_CHECKPOINT_APP_STATES", "MAX_CHECKPOINT_APP_PAYLOAD_BYTES",
    "MAX_CHECKPOINT_TOTAL_PAYLOAD_BYTES", "DemoContractError",
    "DemoFactoryKey", "DemoAppCapability", "DemoAppDescriptor",
    "DemoWorkspaceRef", "DemoWorkspacePath", "DemoAppCheckpoint",
    "DemoCheckpointEnvelope", "canonical_bytes", "canonical_sha256",
]
