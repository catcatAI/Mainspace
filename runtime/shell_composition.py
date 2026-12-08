"""Bounded in-memory OS Shell composition owner (W4.11-D3F1).

Consumes immutable WindowManager and DisplayMapping snapshots. It derives a
complete single-display projection candidate and atomically promotes Shell-
owned state. It performs no I/O, rendering, routing or hardware operations.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from threading import RLock
from runtime.composition_freshness import freshness_serialized

from runtime.display_mapping import DisplayMappingSnapshot
from runtime.spatial_contracts import (
    AppInstanceRef, AppRuntimeState, DisplayMappingRef, FocusScopeSnapshot,
    LogicalRect, SHELL_COMPOSITION_CONTRACT_VERSION, ShellCompositionAck,
    ShellCompositionOutcome, ShellCompositionTransactionRef, SpatialContractError,
    WindowLifecycle, WindowProjection, WindowRef, WindowVisibility, WorkspaceRef,
)
from runtime.window_manager_model import WindowManagerState, WindowRecord


class ShellCompositionError(SpatialContractError):
    """Invalid Shell owner policy, source snapshot or coordinator input."""


def _required(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.strip() or len(value.encode("utf-8")) > 256:
        raise ShellCompositionError(f"{name} must be a non-empty string within 256 bytes")


def _positive(value: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ShellCompositionError(f"{name} must be a positive integer")


@dataclass(frozen=True, slots=True)
class ShellCompositionLimits:
    max_windows_per_display: int = 64
    max_displays: int = 16
    max_receipts: int = 256

    def __post_init__(self) -> None:
        for name, value in (("max_windows_per_display", self.max_windows_per_display),
                            ("max_displays", self.max_displays),
                            ("max_receipts", self.max_receipts)):
            _positive(value, name)
        if self.max_windows_per_display > 64 or self.max_displays > 16 or self.max_receipts > 256:
            raise ShellCompositionError("limits exceed the frozen Shell composition capacity")


@dataclass(frozen=True, slots=True)
class ShellCompositionPolicySnapshot:
    """Trusted in-process Shell policy/catalog binding for one owner generation."""
    owner_id: str
    owner_generation: int
    surface_catalog_revision: int
    composition_policy_revision: int
    focus_scope: FocusScopeSnapshot

    def __post_init__(self) -> None:
        _required(self.owner_id, "Shell owner")
        _positive(self.owner_generation, "Shell owner generation")
        _positive(self.surface_catalog_revision, "surface catalog revision")
        _positive(self.composition_policy_revision, "composition policy revision")
        if not isinstance(self.focus_scope, FocusScopeSnapshot):
            raise ShellCompositionError("focus_scope must be a trusted FocusScopeSnapshot")
        if (self.focus_scope.owner_id != self.owner_id
                or self.focus_scope.owner_generation != self.owner_generation):
            raise ShellCompositionError("FocusScopeSnapshot owner/generation does not match Shell policy")


@dataclass(frozen=True, slots=True)
class ShellDisplayComposition:
    mapping: DisplayMappingRef
    mapping_owner_generation: int
    mapping_revision: int
    window_owner: str
    window_owner_generation: int
    source_revision: int
    surface_catalog_revision: int
    composition_policy_revision: int
    projections: tuple[WindowProjection, ...]


@dataclass(frozen=True, slots=True)
class ShellCompositionSnapshot:
    composition_revision: int
    latest_transaction: ShellCompositionTransactionRef
    displays: tuple[ShellDisplayComposition, ...]
    focus_scope: FocusScopeSnapshot


@dataclass(frozen=True, slots=True)
class _Receipt:
    transaction: ShellCompositionTransactionRef
    composition_revision: int


class ShellCompositionCoordinator:
    """Single-display transaction coordinator with bounded replay protection."""

    def __init__(self, *, policy: ShellCompositionPolicySnapshot,
                 limits: ShellCompositionLimits = ShellCompositionLimits(),
                 freshness_gate=None):
        if not isinstance(policy, ShellCompositionPolicySnapshot):
            raise ShellCompositionError("policy must be a ShellCompositionPolicySnapshot")
        if not isinstance(limits, ShellCompositionLimits):
            raise ShellCompositionError("limits must be ShellCompositionLimits")
        self._freshness_gate = freshness_gate
        self._policy = policy
        self._limits = limits
        self._composition_revision = 0
        self._snapshot: ShellCompositionSnapshot | None = None
        self._receipts: list[_Receipt] = []
        self._highest_sequence = 0
        self._wm_owner: str | None = None
        self._wm_generation = 0
        self._wm_source_revision = -1
        self._mapping_owner: str | None = None
        self._mapping_owner_generation = 0
        self._mapping_revision = -1
        self._mapping_generations: dict[tuple[str, int, str], int] = {}
        self._lock = RLock()

    def snapshot(self) -> ShellCompositionSnapshot | None:
        with self._lock:
            return self._snapshot

    @freshness_serialized
    def update_policy(self, policy: ShellCompositionPolicySnapshot) -> None:
        """Adopt monotonic Shell catalog/policy revisions; owner rotation recreates this owner."""
        if not isinstance(policy, ShellCompositionPolicySnapshot):
            raise ShellCompositionError("policy must be a ShellCompositionPolicySnapshot")
        with self._lock:
            old = self._policy
            if policy.owner_id != old.owner_id or policy.owner_generation != old.owner_generation:
                raise ShellCompositionError("Shell owner identity/generation changed; recreate coordinator")
            if (policy.surface_catalog_revision < old.surface_catalog_revision
                    or policy.composition_policy_revision < old.composition_policy_revision
                    or policy.focus_scope.revision < old.focus_scope.revision):
                raise ShellCompositionError("Shell catalog, composition policy or focus scope regressed")
            if policy.focus_scope != old.focus_scope and policy.focus_scope.revision <= old.focus_scope.revision:
                raise ShellCompositionError("FocusScopeSnapshot changed without advancing its own revision")
            self._policy = policy

    def make_transaction_ref(
        self, *, transaction_id: str, transaction_sequence: int, idempotency_key: str,
        wm_state: WindowManagerState, mapping_snapshot: DisplayMappingSnapshot,
    ) -> ShellCompositionTransactionRef:
        """Create the caller envelope using a fingerprint computed from the complete candidate."""
        with self._lock:
            projections = self._derive_candidate(wm_state, mapping_snapshot)
            policy = self._policy
            payload = self._fingerprint_payload(
                transaction_id=transaction_id, transaction_sequence=transaction_sequence,
                idempotency_key=idempotency_key, policy=policy, wm_state=wm_state,
                mapping_snapshot=mapping_snapshot, projections=projections,
            )
            fingerprint = sha256(json.dumps(
                payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")).hexdigest()
            return ShellCompositionTransactionRef(
                SHELL_COMPOSITION_CONTRACT_VERSION, transaction_id, transaction_sequence,
                idempotency_key, fingerprint, policy.owner_id, policy.owner_generation,
                wm_state.window_owner, wm_state.window_owner_generation, wm_state.revision,
                mapping_snapshot.ref, mapping_snapshot.owner_generation,
                mapping_snapshot.revision, wm_state.active_workspace,
                policy.surface_catalog_revision, policy.composition_policy_revision,
            )

    @freshness_serialized
    def submit(
        self, transaction: ShellCompositionTransactionRef, *,
        wm_state: WindowManagerState, mapping_snapshot: DisplayMappingSnapshot,
    ) -> ShellCompositionAck:
        """Validate and atomically promote one complete display candidate or return a fail-closed ack."""
        if not isinstance(transaction, ShellCompositionTransactionRef):
            raise ShellCompositionError("transaction must be a ShellCompositionTransactionRef")
        if not isinstance(wm_state, WindowManagerState):
            raise ShellCompositionError("wm_state must be an immutable WindowManagerState")
        if not isinstance(mapping_snapshot, DisplayMappingSnapshot):
            raise ShellCompositionError("mapping_snapshot must be a DisplayMappingSnapshot")
        with self._lock:
            policy = self._policy
            try:
                projections = self._derive_candidate(wm_state, mapping_snapshot)
            except _CandidateBackpressure as exc:
                return self._ack(transaction, ShellCompositionOutcome.BACKPRESSURE, str(exc))
            except SpatialContractError as exc:
                return self._ack(transaction, ShellCompositionOutcome.REJECTED, str(exc))

            mismatch = self._transaction_binding_error(transaction, wm_state, mapping_snapshot)
            if mismatch:
                return self._ack(transaction, ShellCompositionOutcome.REJECTED, mismatch)
            payload = self._fingerprint_payload(
                transaction_id=transaction.transaction_id,
                transaction_sequence=transaction.transaction_sequence,
                idempotency_key=transaction.idempotency_key, policy_values=transaction,
                wm_state=wm_state, mapping_snapshot=mapping_snapshot, projections=projections,
            )
            fingerprint = sha256(json.dumps(
                payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")).hexdigest()
            if fingerprint != transaction.fingerprint:
                return self._ack(transaction, ShellCompositionOutcome.REJECTED,
                                 "transaction fingerprint does not match the complete candidate")

            replay = self._replay(transaction)
            if replay is not None:
                outcome, revision, reason = replay
                return ShellCompositionAck(transaction, revision, outcome, reason)

            if transaction.shell_owner != policy.owner_id or transaction.shell_owner_generation != policy.owner_generation:
                return self._ack(transaction, ShellCompositionOutcome.STALE, "Shell owner generation is stale")
            if (transaction.surface_catalog_revision != policy.surface_catalog_revision
                    or transaction.composition_policy_revision != policy.composition_policy_revision):
                return self._ack(transaction, ShellCompositionOutcome.STALE,
                                 "Shell surface catalog or composition policy revision is stale")
            if not mapping_snapshot.available:
                return self._ack(transaction, ShellCompositionOutcome.UNAVAILABLE,
                                 "exact DisplayMapping snapshot is unavailable")
            if transaction.transaction_sequence <= self._highest_sequence:
                return self._ack(transaction, ShellCompositionOutcome.STALE,
                                 "transaction sequence is at or below the Shell owner high-water mark")
            freshness_error = self._freshness_error(transaction)
            if freshness_error:
                return self._ack(transaction, ShellCompositionOutcome.STALE, freshness_error)

            current_displays = self._snapshot.displays if self._snapshot is not None else ()
            reset_domain = bool(current_displays) and (
                any(item.window_owner_generation != transaction.window_owner_generation for item in current_displays)
                or any(item.mapping.owner_id == transaction.display_mapping.owner_id
                       and item.mapping_owner_generation != transaction.display_mapping_owner_generation
                       for item in current_displays)
                or any(item.surface_catalog_revision != transaction.surface_catalog_revision
                       or item.composition_policy_revision != transaction.composition_policy_revision
                       for item in current_displays)
            )
            if reset_domain:
                current_displays = ()
            replaced = tuple(item for item in current_displays if not (
                item.mapping.owner_id == transaction.display_mapping.owner_id
                and item.mapping.display_id == transaction.display_mapping.display_id
            ))
            if not any(item.mapping.owner_id == transaction.display_mapping.owner_id
                       and item.mapping.display_id == transaction.display_mapping.display_id
                       for item in current_displays):
                if len(current_displays) >= self._limits.max_displays:
                    return self._ack(transaction, ShellCompositionOutcome.BACKPRESSURE,
                                     "bounded display composition capacity reached")
            display = ShellDisplayComposition(
                transaction.display_mapping, transaction.display_mapping_owner_generation,
                transaction.display_mapping_revision, transaction.window_owner,
                transaction.window_owner_generation, transaction.source_revision,
                transaction.surface_catalog_revision, transaction.composition_policy_revision,
                projections,
            )
            displays = tuple(sorted(replaced + (display,), key=lambda item: (item.mapping.owner_id, item.mapping.display_id)))
            next_revision = self._composition_revision + 1
            candidate = ShellCompositionSnapshot(
                next_revision, transaction, displays, policy.focus_scope,
            )
            # Atomic in-process publication: no external owner calls occur under this lock.
            self._snapshot = candidate
            self._composition_revision = next_revision
            self._highest_sequence = transaction.transaction_sequence
            self._adopt_freshness(transaction)
            self._receipts.append(_Receipt(transaction, next_revision))
            if len(self._receipts) > self._limits.max_receipts:
                del self._receipts[0]
            return ShellCompositionAck(transaction, next_revision, ShellCompositionOutcome.COMMITTED,
                                      "complete display candidate promoted in Shell memory")

    def _ack(self, transaction: ShellCompositionTransactionRef,
             outcome: ShellCompositionOutcome, reason: str) -> ShellCompositionAck:
        return ShellCompositionAck(transaction, self._composition_revision, outcome, reason)

    def _derive_candidate(
        self, wm_state: WindowManagerState, mapping_snapshot: DisplayMappingSnapshot,
    ) -> tuple[WindowProjection, ...]:
        if not isinstance(wm_state, WindowManagerState):
            raise ShellCompositionError("wm_state must be a WindowManagerState")
        if not isinstance(mapping_snapshot, DisplayMappingSnapshot):
            raise ShellCompositionError("mapping_snapshot must be a DisplayMappingSnapshot")
        if not isinstance(wm_state.windows, tuple) or any(not isinstance(item, WindowRecord) for item in wm_state.windows):
            raise ShellCompositionError("WindowManager windows must be an immutable tuple of WindowRecord")
        if (not isinstance(wm_state.mappings, tuple) or not isinstance(wm_state.workspaces, tuple)
                or any(not isinstance(item, DisplayMappingRef) for item in wm_state.mappings)
                or any(not isinstance(item, WorkspaceRef) for item in wm_state.workspaces)):
            raise ShellCompositionError("WindowManager mappings/workspaces must be immutable tuples of shared refs")
        if (wm_state.active_workspace is not None
                and (not isinstance(wm_state.active_workspace, WorkspaceRef)
                     or wm_state.active_workspace not in wm_state.workspaces)):
            raise ShellCompositionError("WindowManager active Workspace is absent from its canonical snapshot")
        if isinstance(wm_state.revision, bool) or not isinstance(wm_state.revision, int) or wm_state.revision < 0:
            raise ShellCompositionError("WindowManager source revision must be a non-negative integer")
        mapping = mapping_snapshot.ref
        if wm_state.display_owner != mapping.owner_id:
            raise ShellCompositionError("WindowManager display owner does not match exact DisplayMapping owner")
        if mapping not in wm_state.mappings:
            raise ShellCompositionError("exact DisplayMappingRef is absent from WindowManagerState")
        if (mapping_snapshot.viewport.mapping != mapping or mapping_snapshot.safe_area.mapping != mapping):
            raise ShellCompositionError("DisplayMapping geometry does not use the exact mapping reference")
        for item in wm_state.windows:
            if (not isinstance(item.ref, WindowRef) or not isinstance(item.app_instance, AppInstanceRef)
                    or not isinstance(item.workspace, WorkspaceRef) or not isinstance(item.geometry, LogicalRect)
                    or not isinstance(item.lifecycle, WindowLifecycle)
                    or not isinstance(item.visibility, WindowVisibility)
                    or not isinstance(item.app_runtime_state, AppRuntimeState)):
                raise ShellCompositionError("WindowRecord contains malformed identity, geometry or lifecycle values")
            if item.ref.owner_id != wm_state.window_owner:
                raise ShellCompositionError("WindowRecord has a foreign WindowManager owner")
            if item.app_instance.owner_id != wm_state.app_runtime_owner:
                raise ShellCompositionError("WindowRecord has a foreign App runtime owner")
            if item.workspace.owner_id != wm_state.workspace_owner or item.workspace not in wm_state.workspaces:
                raise ShellCompositionError("WindowRecord WorkspaceRef is absent from the canonical Workspace snapshot")
            if item.geometry.mapping not in wm_state.mappings:
                raise ShellCompositionError("WindowRecord uses a DisplayMappingRef absent from WindowManagerState")
        selected = tuple(item for item in wm_state.windows if item.geometry.mapping == mapping)
        if len(selected) > self._limits.max_windows_per_display:
            raise _CandidateBackpressure("per-display WindowProjection capacity exceeds 64; candidate not truncated")
        if selected and wm_state.revision < 1:
            raise ShellCompositionError("non-empty WindowManager projections require a positive source revision")
        ordered = sorted(selected, key=lambda item: (item.ref.owner_id, item.ref.window_id, item.ref.generation))
        if len({item.ref for item in ordered}) != len(ordered):
            raise ShellCompositionError("WindowManager snapshot contains duplicate WindowRef identities")
        projections: list[WindowProjection] = []
        for item in ordered:
            if item.geometry.mapping != mapping:
                raise ShellCompositionError("candidate contains mixed DisplayMapping references")
            projections.append(WindowProjection(
                shell_owner=wm_state.shell_owner,
                window_owner=wm_state.window_owner,
                window_owner_generation=wm_state.window_owner_generation,
                target=item.ref, source_revision=wm_state.revision,
                app_instance=item.app_instance, workspace=item.workspace,
                geometry=item.geometry, lifecycle=item.lifecycle,
                visibility=item.visibility, app_runtime_state=item.app_runtime_state,
                composition_eligible=wm_state.is_composition_eligible(item.ref),
            ))
        return tuple(projections)

    def _transaction_binding_error(
        self, tx: ShellCompositionTransactionRef, wm: WindowManagerState,
        mapping: DisplayMappingSnapshot,
    ) -> str | None:
        if tx.contract_version != SHELL_COMPOSITION_CONTRACT_VERSION:
            return "unsupported Shell composition contract version"
        if tx.shell_owner != wm.shell_owner or tx.shell_owner != self._policy.owner_id:
            return "transaction Shell owner does not match trusted Shell/WindowManager owner"
        if tx.window_owner != wm.window_owner or tx.window_owner_generation != wm.window_owner_generation:
            return "transaction WindowManager owner/generation does not match source snapshot"
        if tx.source_revision != wm.revision or tx.active_workspace != wm.active_workspace:
            return "transaction WindowManager source revision/active Workspace does not match snapshot"
        if tx.display_mapping != mapping.ref:
            return "transaction DisplayMappingRef does not match exact provider snapshot"
        if (tx.display_mapping_owner_generation != mapping.owner_generation
                or tx.display_mapping_revision != mapping.revision):
            return "transaction DisplayMapping provider generation/revision does not match snapshot"
        return None

    def _fingerprint_payload(
        self, *, transaction_id: str, transaction_sequence: int, idempotency_key: str,
        wm_state: WindowManagerState, mapping_snapshot: DisplayMappingSnapshot,
        projections: tuple[WindowProjection, ...], policy: ShellCompositionPolicySnapshot | None = None,
        policy_values: ShellCompositionTransactionRef | None = None,
    ) -> dict[str, object]:
        if policy_values is not None:
            shell_owner = policy_values.shell_owner
            shell_generation = policy_values.shell_owner_generation
            surface_revision = policy_values.surface_catalog_revision
            composition_policy_revision = policy_values.composition_policy_revision
        else:
            assert policy is not None
            shell_owner = policy.owner_id
            shell_generation = policy.owner_generation
            surface_revision = policy.surface_catalog_revision
            composition_policy_revision = policy.composition_policy_revision
        return {
            "contract_version": SHELL_COMPOSITION_CONTRACT_VERSION,
            "transaction_id": transaction_id,
            "transaction_sequence": transaction_sequence,
            "idempotency_key": idempotency_key,
            "shell_owner": shell_owner,
            "shell_owner_generation": shell_generation,
            "surface_catalog_revision": surface_revision,
            "composition_policy_revision": composition_policy_revision,
            "window_owner": wm_state.window_owner,
            "window_owner_generation": wm_state.window_owner_generation,
            "source_revision": wm_state.revision,
            "active_workspace": self._workspace_value(wm_state.active_workspace),
            "display_mapping": {
                "owner_id": mapping_snapshot.ref.owner_id,
                "display_id": mapping_snapshot.ref.display_id,
                "generation": mapping_snapshot.ref.generation,
                "owner_generation": mapping_snapshot.owner_generation,
                "revision": mapping_snapshot.revision,
            },
            "projections": [self._projection_value(item) for item in projections],
        }

    @staticmethod
    def _workspace_value(workspace: WorkspaceRef | None) -> dict[str, object] | None:
        if workspace is None:
            return None
        return {"owner_id": workspace.owner_id, "workspace_id": workspace.workspace_id,
                "generation": workspace.generation}

    @classmethod
    def _projection_value(cls, item: WindowProjection) -> dict[str, object]:
        return {
            "shell_owner": item.shell_owner,
            "window_owner": item.window_owner,
            "window_owner_generation": item.window_owner_generation,
            "target": {"owner_id": item.target.owner_id, "window_id": item.target.window_id,
                       "generation": item.target.generation},
            "source_revision": item.source_revision,
            "app_instance": {"owner_id": item.app_instance.owner_id,
                             "instance_id": item.app_instance.instance_id,
                             "generation": item.app_instance.generation,
                             "application_id": item.app_instance.application_id,
                             "application_version": item.app_instance.application_version},
            "workspace": cls._workspace_value(item.workspace),
            "geometry": {"space_id": item.geometry.space_id, "x": item.geometry.x,
                         "y": item.geometry.y, "width": item.geometry.width,
                         "height": item.geometry.height,
                         "mapping": {"owner_id": item.geometry.mapping.owner_id,
                                     "display_id": item.geometry.mapping.display_id,
                                     "generation": item.geometry.mapping.generation}},
            "lifecycle": item.lifecycle.value,
            "visibility": item.visibility.value,
            "app_runtime_state": item.app_runtime_state.value,
            "composition_eligible": item.composition_eligible,
        }

    def _replay(self, tx: ShellCompositionTransactionRef):
        for receipt in self._receipts:
            original = receipt.transaction
            same_id = original.transaction_id == tx.transaction_id
            same_key = original.idempotency_key == tx.idempotency_key
            if not same_id and not same_key:
                continue
            if original == tx:
                return ShellCompositionOutcome.DUPLICATE, receipt.composition_revision, "exact retained transaction replay"
            return ShellCompositionOutcome.REJECTED, self._composition_revision, "retained transaction ID/idempotency key reused with conflicting fingerprint or bindings"
        return None

    def _freshness_error(self, tx: ShellCompositionTransactionRef) -> str | None:
        if tx.transaction_sequence <= self._highest_sequence:
            return "Shell transaction sequence regressed"
        if self._wm_owner is not None and tx.window_owner != self._wm_owner:
            return "WindowManager owner identity changed within this Shell owner generation"
        if tx.window_owner_generation < self._wm_generation:
            return "WindowManager owner generation regressed"
        if tx.window_owner_generation == self._wm_generation and tx.source_revision < self._wm_source_revision:
            return "WindowManager source revision regressed within owner generation"
        if tx.display_mapping_owner_generation < self._mapping_owner_generation:
            return "DisplayMapping provider owner generation regressed"
        if tx.display_mapping_owner_generation == self._mapping_owner_generation:
            if tx.display_mapping_revision < self._mapping_revision:
                return "DisplayMapping provider revision regressed within owner generation"
        if self._mapping_owner is not None and tx.display_mapping.owner_id != self._mapping_owner:
            return "DisplayMapping owner identity changed within this Shell owner generation"
        key = (tx.display_mapping.owner_id, tx.display_mapping_owner_generation,
               tx.display_mapping.display_id)
        previous_generation = self._mapping_generations.get(key, 0)
        if tx.display_mapping.generation < previous_generation:
            return "DisplayMapping reference generation regressed"
        return None

    def _adopt_freshness(self, tx: ShellCompositionTransactionRef) -> None:
        if tx.window_owner_generation > self._wm_generation or self._wm_owner is None:
            self._wm_owner = tx.window_owner
            self._wm_generation = tx.window_owner_generation
            self._wm_source_revision = tx.source_revision
        else:
            self._wm_source_revision = max(self._wm_source_revision, tx.source_revision)
        if self._mapping_owner is None:
            self._mapping_owner = tx.display_mapping.owner_id
        if tx.display_mapping_owner_generation > self._mapping_owner_generation:
            self._mapping_owner_generation = tx.display_mapping_owner_generation
            self._mapping_revision = tx.display_mapping_revision
        else:
            self._mapping_revision = max(self._mapping_revision, tx.display_mapping_revision)
        key = (tx.display_mapping.owner_id, tx.display_mapping_owner_generation,
               tx.display_mapping.display_id)
        self._mapping_generations[key] = max(self._mapping_generations.get(key, 0), tx.display_mapping.generation)


class _CandidateBackpressure(ShellCompositionError):
    pass


__all__ = [
    "ShellCompositionCoordinator", "ShellCompositionError", "ShellCompositionLimits",
    "ShellCompositionPolicySnapshot", "ShellCompositionSnapshot", "ShellDisplayComposition",
]
