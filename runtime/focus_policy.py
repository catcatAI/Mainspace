"""Pure in-memory global keyboard-focus arbitration owner (W4.11-D3E1).

Consumes immutable WindowManager state and trusted Shell focus-scope snapshots.
It owns only the selected keyboard-focus target and bounded decision receipts.
No I/O, event routing, pointer capture, Shell lifecycle or WindowManager mutation.
"""
from __future__ import annotations

from dataclasses import dataclass
from threading import RLock

from runtime.spatial_contracts import (
    FocusOutcomeKind, FocusRestorationToken, FocusScopeKind, FocusScopeSnapshot,
    FocusTargetKind, FocusTargetRef, FocusTransitionIntent, FocusTransitionOutcome,
    FocusTransitionRequest, SpatialContractError, WindowLifecycle, WindowRef,
    WindowVisibility, AppRuntimeState,
)
from runtime.window_manager_model import WindowManagerState


class FocusPolicyError(SpatialContractError):
    """Invalid FocusPolicy owner state, request or trusted input snapshot."""


@dataclass(frozen=True, slots=True)
class FocusPolicyLimits:
    max_receipts: int = 256
    max_requesters: int = 64
    max_restoration_tokens: int = 64

    def __post_init__(self) -> None:
        for name, value in (("max_receipts", self.max_receipts),
                            ("max_requesters", self.max_requesters),
                            ("max_restoration_tokens", self.max_restoration_tokens)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise FocusPolicyError(f"{name} must be a positive integer")
        if self.max_receipts > 256 or self.max_requesters > 64 or self.max_restoration_tokens > 64:
            raise FocusPolicyError("FocusPolicy limits exceed the frozen bounded contract")


@dataclass(frozen=True, slots=True)
class FocusPolicyReceipt:
    request: FocusTransitionRequest
    outcome: FocusTransitionOutcome


@dataclass(frozen=True, slots=True)
class FocusPolicySnapshot:
    owner_id: str
    generation: int
    revision: int
    current_target: FocusTargetRef
    scope_owner: str
    scope_generation: int
    scope_revision: int
    receipts: tuple[FocusPolicyReceipt, ...]
    restoration_tokens: tuple[FocusRestorationToken, ...]
    window_manager_owner: str
    window_manager_generation: int
    window_manager_source_revision: int


class FocusPolicy:
    """Serialized, deterministic focus owner; inputs are immutable snapshots."""

    def __init__(
        self, *, owner_id: str, generation: int, wm_state: WindowManagerState,
        scope: FocusScopeSnapshot, trusted_requesters: tuple[tuple[str, int], ...],
        limits: FocusPolicyLimits = FocusPolicyLimits(),
    ) -> None:
        self._required(owner_id, "FocusPolicy owner")
        self._positive(generation, "FocusPolicy generation")
        if not isinstance(wm_state, WindowManagerState):
            raise FocusPolicyError("wm_state must be an immutable WindowManagerState")
        self._validate_scope_binding(wm_state, scope)
        if wm_state.focus_owner != owner_id or wm_state.focus_policy_generation != generation:
            raise FocusPolicyError("WindowManager FocusPolicy owner/generation binding mismatch")
        if not isinstance(limits, FocusPolicyLimits):
            raise FocusPolicyError("limits must be FocusPolicyLimits")
        if not isinstance(trusted_requesters, tuple) or not trusted_requesters:
            raise FocusPolicyError("trusted_requesters must be a non-empty immutable tuple")
        for entry in trusted_requesters:
            if (not isinstance(entry, tuple) or len(entry) != 2
                    or not isinstance(entry[0], str) or not entry[0].strip()
                    or isinstance(entry[1], bool) or not isinstance(entry[1], int) or entry[1] < 1):
                raise FocusPolicyError("trusted requester entries must be (owner_id, positive generation)")
        if len(trusted_requesters) > limits.max_requesters or len(set(trusted_requesters)) != len(trusted_requesters):
            raise FocusPolicyError("trusted requester set is duplicate or exceeds capacity")
        self._owner_id = owner_id
        self._generation = generation
        self._revision = 0
        self._wm_state = wm_state
        self._scope = scope
        self._trusted_requesters = trusted_requesters
        self._limits = limits
        self._current_target = scope.safe_anchor
        self._receipts: list[FocusPolicyReceipt] = []
        self._restoration_tokens: list[FocusRestorationToken] = []
        self._source_revisions: dict[tuple[str, int], int] = {}
        self._lock = RLock()

    @staticmethod
    def _required(value: object, name: str) -> None:
        if not isinstance(value, str) or not value.strip() or len(value.encode("utf-8")) > 256:
            raise FocusPolicyError(f"{name} must be a non-empty string within 256 bytes")

    @staticmethod
    def _positive(value: int, name: str) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise FocusPolicyError(f"{name} must be a positive integer")

    @staticmethod
    def _validate_scope_binding(wm_state: WindowManagerState, scope: FocusScopeSnapshot) -> None:
        if not isinstance(scope, FocusScopeSnapshot):
            raise FocusPolicyError("scope must be a trusted FocusScopeSnapshot")
        if scope.owner_id != wm_state.shell_owner:
            raise FocusPolicyError("focus scope owner does not match WindowManager's trusted Shell owner")

    @staticmethod
    def _window_eligible(wm_state: WindowManagerState, target: FocusTargetRef) -> bool:
        if target.kind != FocusTargetKind.WINDOW or target.owner_id != wm_state.window_owner:
            return False
        try:
            ref = target.to_window_ref()
        except SpatialContractError:
            return False
        item = wm_state.window(ref)
        return bool(
            item is not None
            and item.lifecycle == WindowLifecycle.READY
            and item.visibility == WindowVisibility.VISIBLE
            and item.app_runtime_state == AppRuntimeState.RUNNING
            and item.workspace in wm_state.workspaces
            and item.workspace == wm_state.active_workspace
            and item.geometry.mapping in wm_state.mappings
        )

    def _eligible(self, target: FocusTargetRef) -> bool:
        if target.kind == FocusTargetKind.WINDOW:
            return self._window_eligible(self._wm_state, target)
        return target in self._scope.shell_targets and target.owner_id == self._scope.owner_id

    def snapshot(self) -> FocusPolicySnapshot:
        with self._lock:
            return FocusPolicySnapshot(
                self._owner_id, self._generation, self._revision, self._current_target,
                self._scope.owner_id, self._scope.owner_generation, self._scope.revision,
                tuple(self._receipts), tuple(self._restoration_tokens),
                self._wm_state.window_owner, self._wm_state.window_owner_generation, self._wm_state.revision,
            )

    def update_inputs(self, *, wm_state: WindowManagerState, scope: FocusScopeSnapshot) -> FocusPolicySnapshot:
        """Accept fresh owner snapshots and enforce scope preemption/fail-safe fallback."""
        with self._lock:
            if not isinstance(wm_state, WindowManagerState):
                raise FocusPolicyError("wm_state must be a WindowManagerState")
            self._validate_scope_binding(wm_state, scope)
            if wm_state.focus_owner != self._owner_id or wm_state.focus_policy_generation != self._generation:
                raise FocusPolicyError("WindowManager FocusPolicy owner/generation binding mismatch")
            if wm_state.window_owner != self._wm_state.window_owner:
                raise FocusPolicyError("WindowManager owner identity changed; FocusPolicy must be recreated")
            if wm_state.window_owner_generation != self._wm_state.window_owner_generation:
                raise FocusPolicyError("WindowManager owner generation changed; recreate FocusPolicy with a new policy generation")
            if wm_state.revision < self._wm_state.revision:
                raise FocusPolicyError("stale WindowManager source revision")
            old_scope = self._scope
            old_wm_state = self._wm_state
            if scope.owner_generation != old_scope.owner_generation:
                raise FocusPolicyError("Shell owner generation changed; recreate FocusPolicy with a new policy generation")
            if scope.revision < old_scope.revision:
                raise FocusPolicyError("stale Shell focus-scope revision")
            if (scope.owner_generation == old_scope.owner_generation
                    and scope.scope_id == old_scope.scope_id
                    and scope.scope_generation < old_scope.scope_generation):
                raise FocusPolicyError("stale Shell focus-scope generation")
            if scope.owner_generation > old_scope.owner_generation:
                if scope.revision < 0:
                    raise FocusPolicyError("invalid new Shell owner snapshot")
            if not self._eligible_with(wm_state, scope, self._current_target):
                previous = self._current_target
                if previous.kind == FocusTargetKind.WINDOW:
                    self._save_restoration(previous, old_scope, old_wm_state)
                next_target = scope.preempt_target if scope.blocks_background else scope.safe_anchor
                if next_target is None or not self._eligible_with(wm_state, scope, next_target):
                    next_target = scope.safe_anchor
                self._set_target(next_target)
            elif scope.blocks_background and self._current_target not in scope.allowed_targets:
                previous = self._current_target
                if previous.kind == FocusTargetKind.WINDOW:
                    self._save_restoration(previous, old_scope, old_wm_state)
                next_target = scope.preempt_target
                if next_target is None or not self._eligible_with(wm_state, scope, next_target):
                    next_target = scope.safe_anchor
                self._set_target(next_target)
            self._wm_state, self._scope = wm_state, scope
            return self.snapshot()

    @staticmethod
    def _eligible_with(
        wm_state: WindowManagerState, scope: FocusScopeSnapshot, target: FocusTargetRef,
    ) -> bool:
        if target.kind == FocusTargetKind.WINDOW:
            return FocusPolicy._window_eligible(wm_state, target)
        return target in scope.shell_targets and target.owner_id == scope.owner_id

    def _save_restoration(
        self, target: FocusTargetRef, scope: FocusScopeSnapshot, wm_state: WindowManagerState,
    ) -> None:
        if len(self._restoration_tokens) >= self._limits.max_restoration_tokens:
            return
        token = FocusRestorationToken(
            token_id=f"restore:{self._owner_id}:{self._generation}:{self._revision + 1}",
            focus_owner=self._owner_id, focus_generation=self._generation,
            previous_target=target,
            previous_workspace=(wm_state.window(target.to_window_ref()).workspace
                                if wm_state.window(target.to_window_ref()) is not None else None),
            scope_owner=scope.owner_id, scope_id=scope.scope_id,
            scope_generation=scope.scope_generation, source_revision=wm_state.revision,
        )
        if token not in self._restoration_tokens:
            self._restoration_tokens.append(token)

    def _set_target(self, target: FocusTargetRef) -> None:
        if target != self._current_target:
            self._current_target = target
            self._revision += 1

    def transition(
        self, request: FocusTransitionRequest, *,
        restoration_token: FocusRestorationToken | None = None,
    ) -> FocusTransitionOutcome:
        with self._lock:
            if not isinstance(request, FocusTransitionRequest):
                raise FocusPolicyError("request must be a FocusTransitionRequest")
            replay = self._find_replay(request)
            if replay is not None:
                return replay
            if len(self._receipts) >= self._limits.max_receipts:
                return FocusTransitionOutcome(
                    self._owner_id, self._generation, request.request_id, request.fingerprint,
                    request.requester_owner, request.requester_generation, request.target,
                    request.source_revision, self._scope.owner_id, self._scope.scope_generation,
                    self._scope.revision, FocusOutcomeKind.DEFERRED,
                    "bounded focus receipt capacity reached",
                )
            outcome, reason = self._decide(request, restoration_token)
            result = FocusTransitionOutcome(
                self._owner_id, self._generation, request.request_id, request.fingerprint,
                request.requester_owner, request.requester_generation, request.target,
                request.source_revision, self._scope.owner_id, self._scope.scope_generation,
                self._scope.revision, outcome, reason,
            )
            self._receipts.append(FocusPolicyReceipt(request, result))
            if (request.requester_owner, request.requester_generation) in self._trusted_requesters:
                self._source_revisions[(request.requester_owner, request.requester_generation)] = request.source_revision
            return result

    def _find_replay(self, request: FocusTransitionRequest) -> FocusTransitionOutcome | None:
        for receipt in self._receipts:
            original = receipt.request
            same_request_id = original.request_id == request.request_id
            same_idempotency = (
                original.requester_owner == request.requester_owner
                and original.requester_generation == request.requester_generation
                and original.idempotency_key == request.idempotency_key
            )
            if not (same_request_id or same_idempotency):
                continue
            # A retry may carry a new request ID only when every other semantic
            # field is identical. Reusing an ID across requesters never replays.
            same_payload = (
                original.requester_owner == request.requester_owner
                and original.requester_generation == request.requester_generation
                and original.source_revision == request.source_revision
                and original.target == request.target
                and original.intent == request.intent
                and original.reason == request.reason
                and original.idempotency_key == request.idempotency_key
                and original.fingerprint == request.fingerprint
                and original.scope_owner == request.scope_owner
                and original.scope_generation == request.scope_generation
                and original.scope_revision == request.scope_revision
            )
            if not same_payload:
                return FocusTransitionOutcome(
                    self._owner_id, self._generation, request.request_id, request.fingerprint,
                    request.requester_owner, request.requester_generation, request.target,
                    request.source_revision, self._scope.owner_id, self._scope.scope_generation,
                    self._scope.revision, FocusOutcomeKind.DENIED,
                    "request ID/idempotency identity reused with conflicting bindings",
                )
            return receipt.outcome
        return None

    def _decide(
        self, request: FocusTransitionRequest,
        token: FocusRestorationToken | None,
    ) -> tuple[FocusOutcomeKind, str]:
        if (request.requester_owner, request.requester_generation) not in self._trusted_requesters:
            return FocusOutcomeKind.DENIED, "requester owner/generation is not trusted"
        if request.scope_owner != self._scope.owner_id:
            return FocusOutcomeKind.STALE, "request Shell scope owner is stale"
        if (request.scope_generation != self._scope.scope_generation
                or request.scope_revision != self._scope.revision):
            return FocusOutcomeKind.STALE, "request Shell scope generation/revision is stale"
        if request.source_revision <= self._source_revisions.get(
            (request.requester_owner, request.requester_generation), -1
        ):
            return FocusOutcomeKind.STALE, "request source revision is not newer"
        if request.intent == FocusTransitionIntent.AUTOMATIC:
            if self._eligible(self._current_target):
                return FocusOutcomeKind.DEFERRED, "automatic focus cannot steal a valid current target"
            return FocusOutcomeKind.DENIED, "automatic focus cannot establish focus without explicit intent"
        if request.intent == FocusTransitionIntent.OS_PREEMPT:
            if self._scope.kind not in {FocusScopeKind.OS_MODAL, FocusScopeKind.OS_CRITICAL}:
                return FocusOutcomeKind.DENIED, "only OS modal/critical scope may request OS preemption"
            if request.target != self._scope.preempt_target or request.target not in self._scope.allowed_targets:
                return FocusOutcomeKind.DENIED, "OS preemption target is not the declared scope target"
            if not self._eligible(request.target):
                return FocusOutcomeKind.DENIED, "OS preemption target is not eligible"
            self._set_target(request.target)
            return FocusOutcomeKind.PREEMPTED, "OS modal/critical scope preempted keyboard focus"
        if request.intent == FocusTransitionIntent.RESTORE:
            if token is None or token not in self._restoration_tokens:
                return FocusOutcomeKind.DENIED, "restoration token is absent, unknown or already consumed"
            if (token.focus_owner != self._owner_id or token.focus_generation != self._generation
                    or token.scope_owner != self._scope.owner_id
                    or token.scope_generation != self._scope.scope_generation
                    or token.scope_id != self._scope.scope_id):
                return FocusOutcomeKind.STALE, "restoration token owner or scope generation is stale"
            if self._scope.blocks_background:
                return FocusOutcomeKind.DEFERRED, "blocking scope still prevents restoration"
            if token.previous_workspace != self._wm_state.active_workspace or not self._eligible(token.previous_target):
                self._set_target(self._scope.safe_anchor)
                self._restoration_tokens.remove(token)
                return FocusOutcomeKind.PREEMPTED, "restoration target is no longer eligible; safe anchor selected"
            if request.target != token.previous_target:
                return FocusOutcomeKind.DENIED, "restore request target does not match token target"
            self._set_target(token.previous_target)
            self._restoration_tokens.remove(token)
            return FocusOutcomeKind.GRANTED, "previous focus target restored"
        if request.intent != FocusTransitionIntent.EXPLICIT:
            return FocusOutcomeKind.DENIED, "unsupported focus transition intent"
        if self._scope.blocks_background and request.target not in self._scope.allowed_targets:
            return FocusOutcomeKind.DENIED, "target is outside the active blocking focus scope"
        if not self._eligible(request.target):
            return FocusOutcomeKind.DENIED, "target is stale, hidden, non-running or outside active Workspace/DisplayMapping"
        self._set_target(request.target)
        return FocusOutcomeKind.GRANTED, "explicit focus target accepted"

    def compatibility_outcome(self, outcome: FocusTransitionOutcome):
        """Project a generic decision to legacy WindowManager FocusOutcome only for WINDOW."""
        if not isinstance(outcome, FocusTransitionOutcome):
            raise FocusPolicyError("outcome must be a FocusTransitionOutcome")
        if outcome.policy_owner != self._owner_id or outcome.focus_generation != self._generation:
            raise FocusPolicyError("outcome belongs to a different FocusPolicy generation")
        return outcome.to_window_outcome()
