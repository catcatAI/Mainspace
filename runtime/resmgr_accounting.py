"""Typed child-to-CapacityLedger accounting adapter.

ResMgr owns the lock. This adapter must be invoked while that parent lock is
held; it never creates a child lock and never performs filesystem I/O.
"""
from __future__ import annotations

from typing import Callable

from runtime.capacity_ledger import CapacityLedger, CapacityLedgerError
from runtime.operation_lifecycle import (
    EvidenceCapacityError, OperationLifecycleLedger, OperationState,
)
from runtime.resmgr_contracts import (
    AccountingAction, AccountingCommand, AccountingDomain, AccountingErrorCode,
    AccountingPort, AccountingReceipt, AccountingReceiptState, AccountingResult,
)

R_CAP_RATIO = 0.12


class ResMgrAccountingPort(AccountingPort):
    def __init__(self, ledger: CapacityLedger,
                 lifecycle: OperationLifecycleLedger,
                 quarantine_bytes_provider: Callable[[], int],
                 transfer_effect: Callable[[AccountingCommand], None] | None = None) -> None:
        self._ledger = ledger
        self._lifecycle = lifecycle
        self._quarantine_bytes_provider = quarantine_bytes_provider
        self._transfer_effect = transfer_effect

    def execute(self, command: AccountingCommand) -> AccountingResult:
        if not isinstance(command, AccountingCommand):
            return AccountingResult(False, error_code=AccountingErrorCode.INVALID_COMMAND,
                                    reason="command must be AccountingCommand")
        try:
            if command.action is AccountingAction.TRANSFER and self._transfer_effect is None:
                raise ValueError("TRANSFER requires a Quarantine orchestration effect")
            if command.action is AccountingAction.COMPENSATE:
                return self._compensate(command)
            effect = self._effect(command)
            lifecycle_domain, lifecycle_action = self._lifecycle_identity(command)
            applied = self._lifecycle.apply_once(
                command.operation_id, lifecycle_domain, lifecycle_action,
                command.amount_bytes, effect,
                payload_identity=command.payload_identity,
            )
            receipt = self._receipt(
                command,
                AccountingReceiptState.APPLIED if applied else AccountingReceiptState.REPLAYED,
            )
            return AccountingResult(True, receipt=receipt)
        except Exception as exc:  # noqa: BLE001 — port returns typed failure
            return AccountingResult(
                False, error_code=self._error_code(exc), reason=str(exc)
            )

    @staticmethod
    def _lifecycle_identity(command: AccountingCommand) -> tuple[str, str]:
        if command.action is AccountingAction.RESERVE:
            return "update", "reserve"
        if command.action is AccountingAction.RELEASE_RESERVATION:
            return "update", "release"
        if command.action is AccountingAction.COMPENSATE:
            if command.domain is AccountingDomain.UPDATE_COMMITTED:
                return "update", "rollback_commit"
            if command.domain is AccountingDomain.SNAPSHOT:
                return "snapshot", "compensate"
            if command.domain is AccountingDomain.GC:
                return "gc", "compensate"
        if command.action is AccountingAction.TRANSFER:
            assert command.source_bucket is not None and command.target_bucket is not None
            return ("quarantine",
                    f"{command.source_bucket.value}_to_{command.target_bucket.value}")
        if command.action is AccountingAction.APPLY_DELTA:
            if command.domain is AccountingDomain.UPDATE_COMMITTED:
                return "update", "commit"
            if command.domain is AccountingDomain.SNAPSHOT:
                return "snapshot", "delta"
            if command.domain is AccountingDomain.GC:
                return "gc", "delta"
        raise ValueError(f"no lifecycle identity mapping for {command.action.value}/{command.domain.value}")

    def _effect(self, command: AccountingCommand) -> Callable[[], None]:
        if command.action is AccountingAction.RESERVE:
            assert command.reservation_id is not None
            return lambda: self._ledger.reserve_identified(
                command.reservation_id, command.amount_bytes,
                self._quarantine_bytes_provider(), R_CAP_RATIO,
            )
        if command.action is AccountingAction.RELEASE_RESERVATION:
            assert command.reservation_id is not None
            def release() -> None:
                if not self._ledger.release_identified(
                    command.reservation_id, command.amount_bytes
                ):
                    raise CapacityLedgerError(
                        "UNKNOWN_RESERVATION", "reservation missing or amount mismatch"
                    )
            return release
        if command.action is AccountingAction.TRANSFER:
            if self._transfer_effect is None:
                raise ValueError("TRANSFER requires a Quarantine orchestration effect")
            return lambda: self._transfer_effect(command)
        if command.action in (AccountingAction.APPLY_DELTA, AccountingAction.COMPENSATE):
            return lambda: self._ledger.apply_accounting_delta(
                command.domain.value, command.amount_bytes
            )
        raise ValueError(f"unsupported accounting action: {command.action.value}")

    def _compensate(self, command: AccountingCommand) -> AccountingResult:
        assert command.related_operation_id is not None

        # Validate a reused compensation ID before changing the referenced
        # original operation's lifecycle. Otherwise a payload-conflicting
        # replay could mutate a second original before apply_once notices the
        # operation-ID collision.
        prior_compensation = self._lifecycle.get(command.operation_id)
        if prior_compensation is not None:
            expected_domain, expected_action = self._lifecycle_identity(command)
            prior_identity = (
                prior_compensation.payload_identity
                if prior_compensation.payload_identity is not None
                else (prior_compensation.domain, prior_compensation.action,
                      prior_compensation.amount)
            )
            if (prior_identity != command.payload_identity
                    or prior_compensation.domain != expected_domain
                    or prior_compensation.action != expected_action
                    or prior_compensation.amount != abs(command.amount_bytes)):
                raise ValueError("operation_id reused with different compensation payload")

        original = self._lifecycle.get(command.related_operation_id)
        if original is None:
            raise RuntimeError("original accounting operation is missing")
        original_domain, original_action = self._lifecycle_identity(
            AccountingCommand(
                operation_id=command.related_operation_id,
                action=AccountingAction.APPLY_DELTA,
                amount_bytes=-command.amount_bytes,
                domain=command.domain,
            )
        )
        if (original.domain != original_domain
                or original.action != original_action
                or original.amount != -command.amount_bytes):
            raise ValueError("compensation does not exactly reverse original operation")

        already_compensated = original.state is OperationState.COMPENSATED
        prior_compensation = self._lifecycle.get(command.operation_id)
        if already_compensated and prior_compensation is None:
            raise RuntimeError("compensated original has no matching compensation evidence")

        if not already_compensated:
            if prior_compensation is None:
                # Reserve the compensation evidence slot before changing the
                # original operation's lifecycle state.
                self._lifecycle.ensure_capacity("compensation")
            self._lifecycle.require_compensation(
                command.related_operation_id, command.operation_id,
                allow_applying=False,
            )
            self._lifecycle.begin_compensation(command.related_operation_id)

        try:
            lifecycle_domain, lifecycle_action = self._lifecycle_identity(command)
            applied = self._lifecycle.apply_once(
                command.operation_id, lifecycle_domain, lifecycle_action,
                abs(command.amount_bytes), self._effect(command),
                payload_identity=command.payload_identity,
                evidence_class="compensation",
            )
        except Exception as exc:
            if not already_compensated:
                self._lifecycle.compensation_failed(command.related_operation_id, str(exc))
            raise

        if not already_compensated:
            self._lifecycle.finish_compensation(command.related_operation_id)
        state = (AccountingReceiptState.COMPENSATED if applied or already_compensated
                 else AccountingReceiptState.REPLAYED)
        return AccountingResult(True, receipt=self._receipt(command, state))

    @staticmethod
    def _receipt(command: AccountingCommand,
                 state: AccountingReceiptState) -> AccountingReceipt:
        return AccountingReceipt(
            operation_id=command.operation_id, action=command.action,
            domain=command.domain, amount_bytes=command.amount_bytes,
            state=state, reservation_id=command.reservation_id,
            related_operation_id=command.related_operation_id,
            object_id=command.object_id, quarantine_item_id=command.quarantine_item_id,
            source_bucket=command.source_bucket, target_bucket=command.target_bucket,
        )

    @staticmethod
    def _error_code(exc: Exception) -> AccountingErrorCode:
        if isinstance(exc, EvidenceCapacityError):
            return AccountingErrorCode.EVIDENCE_CAPACITY
        if isinstance(exc, CapacityLedgerError):
            return {
                "FROZEN": AccountingErrorCode.FROZEN,
                "NO_SPACE": AccountingErrorCode.NO_SPACE,
                "RESERVED_CAP": AccountingErrorCode.RESERVED_CAP,
                "UNKNOWN_RESERVATION": AccountingErrorCode.UNKNOWN_RESERVATION,
                "RESERVATION_EXISTS": AccountingErrorCode.OPERATION_ID_CONFLICT,
            }.get(exc.code, AccountingErrorCode.INVALID_COMMAND)
        if isinstance(exc, ValueError):
            message = str(exc).lower()
            if ("mismatch" in message
                    or ("different" in message and "payload" in message)):
                return AccountingErrorCode.OPERATION_ID_CONFLICT
            return AccountingErrorCode.INVALID_COMMAND
        if isinstance(exc, RuntimeError):
            if "underflow" in str(exc):
                return AccountingErrorCode.ACCOUNTING_UNDERFLOW
            if "not safely replayable" in str(exc) or "missing" in str(exc):
                return AccountingErrorCode.OPERATION_NOT_REPLAYABLE
            return AccountingErrorCode.OPERATION_NOT_REPLAYABLE
        return AccountingErrorCode.INVALID_COMMAND
