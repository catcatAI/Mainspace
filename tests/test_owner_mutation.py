import threading
import time
import pytest
from runtime.owner_mutation import (
    OwnerMutationBusy, OwnerMutationConfig, OwnerMutationError,
    OwnerMutationGate, OwnerMutationState,
)


def make_gate(**overrides):
    values = dict(acquisition_timeout_seconds=0.15, hold_deadline_seconds=1.0,
                  max_waiters=2, mandatory_intent_capacity=33)
    values.update(overrides)
    return OwnerMutationGate(OwnerMutationConfig(**values))


def test_ordinary_fifo_and_exclusion():
    gate = make_gate()
    order, ready = [], [threading.Event(), threading.Event()]
    def waiter(index):
        ready[index].set()
        with gate.hold():
            order.append(index)
    with gate.hold():
        a = threading.Thread(target=waiter, args=(0,)); a.start()
        assert ready[0].wait(1); time.sleep(0.01)
        b = threading.Thread(target=waiter, args=(1,)); b.start()
        assert ready[1].wait(1); time.sleep(0.01)
    a.join(1); b.join(1)
    assert order == [0, 1]


def test_ordinary_capacity_timeout_busy_before_mutation():
    gate = make_gate(acquisition_timeout_seconds=0.02, max_waiters=1)
    started, result = threading.Event(), []
    def waiter():
        started.set()
        try:
            with gate.hold(): result.append("mutated")
        except OwnerMutationBusy: result.append("busy")
    with gate.hold():
        thread = threading.Thread(target=waiter); thread.start()
        assert started.wait(1); thread.join(0.3)
        assert result == ["busy"]
    thread.join(1)


def test_mandatory_priority_and_admission_despite_ordinary_waiter():
    gate = make_gate(acquisition_timeout_seconds=0.5, max_waiters=1)
    ordinary_started, mandatory_done = threading.Event(), threading.Event()
    def ordinary():
        ordinary_started.set()
        try:
            with gate.hold(): pass
        except OwnerMutationBusy: pass
    def mandatory():
        with gate.mandatory(("stop", 1)) as execute:
            assert execute; mandatory_done.set()
    with gate.hold():
        a = threading.Thread(target=ordinary); a.start()
        assert ordinary_started.wait(1); time.sleep(0.02)
        b = threading.Thread(target=mandatory); b.start(); time.sleep(0.02)
    a.join(1); b.join(1)
    assert mandatory_done.is_set()


def test_duplicate_mandatory_intent_coalesces():
    gate, entered, results = make_gate(), threading.Event(), []
    def leader():
        with gate.mandatory(("stop", "A")) as execute:
            results.append(("leader", execute)); entered.set(); time.sleep(0.04)
    def duplicate():
        assert entered.wait(1)
        with gate.mandatory(("stop", "A")) as execute:
            results.append(("duplicate", execute))
    a = threading.Thread(target=leader); b = threading.Thread(target=duplicate)
    a.start(); b.start(); a.join(1); b.join(1)
    assert sorted(results) == [("duplicate", False), ("leader", True)]


def test_mandatory_overflow_waits_without_extra_ticket():
    gate, done = make_gate(mandatory_intent_capacity=1), threading.Event()
    with gate.mandatory("one") as execute:
        assert execute
        def second():
            with gate.mandatory("two") as run:
                assert run; done.set()
        thread = threading.Thread(target=second); thread.start()
        time.sleep(0.03)
        assert gate.mandatory_outstanding == 1 and not done.is_set()
    thread.join(1)
    assert done.is_set()


def test_draining_accepts_mandatory_rejects_ordinary_and_closes():
    gate = make_gate(); gate.begin_draining()
    assert gate.state is OwnerMutationState.DRAINING
    with pytest.raises(OwnerMutationBusy): gate.acquire()
    with gate.mandatory("revoke") as execute: assert execute
    gate.close()
    assert gate.state is OwnerMutationState.CLOSED
    with pytest.raises(OwnerMutationBusy): gate.acquire_mandatory("late")


def test_close_requires_draining_and_quiescence():
    gate = make_gate()
    with pytest.raises(OwnerMutationError): gate.close()
    with gate.hold():
        gate.begin_draining()
        with pytest.raises(OwnerMutationError): gate.close()
    gate.close()


def test_non_reentrant_wrong_thread_release_and_deadline():
    gate = make_gate(hold_deadline_seconds=0.01)
    with gate.hold():
        with pytest.raises(OwnerMutationError): gate.acquire()
        errors = []
        def release_elsewhere():
            try: gate.release()
            except Exception as exc: errors.append(exc)
        thread = threading.Thread(target=release_elsewhere); thread.start(); thread.join(1)
        assert errors and isinstance(errors[0], OwnerMutationError)
        time.sleep(0.02)
        assert gate.deadline_exceeded()
    with pytest.raises(OwnerMutationError): gate.deadline_exceeded()


def test_legacy_exports_are_exact_same_objects():
    from runtime.composition_freshness import (
        CompositionFreshnessBusy, CompositionFreshnessConfig,
        CompositionFreshnessError, CompositionFreshnessGate,
    )
    from runtime.owner_mutation import OwnerMutationBusy, OwnerMutationConfig, OwnerMutationError, OwnerMutationGate
    assert CompositionFreshnessGate is OwnerMutationGate
    assert CompositionFreshnessConfig is OwnerMutationConfig
    assert CompositionFreshnessBusy is OwnerMutationBusy
    assert CompositionFreshnessError is OwnerMutationError


def test_context_managers_release_after_body_exception():
    gate = make_gate()
    with pytest.raises(RuntimeError):
        with gate.hold():
            raise RuntimeError("ordinary body failure")
    with pytest.raises(RuntimeError):
        with gate.mandatory("failed-transition") as execute:
            assert execute
            raise RuntimeError("mandatory body failure")
    assert not gate.is_held
    assert gate.mandatory_outstanding == 0
    with gate.hold():
        pass


def test_default_mandatory_capacity_matches_lifecycle_reservation():
    config = OwnerMutationConfig(0.1, 1.0, 4)
    assert config.mandatory_intent_capacity == 33


class _ConditionWaitProbe:
    """Test-local proxy: signal only after a worker enters Condition.wait()."""
    def __init__(self, condition):
        self._condition = condition
        self.waiting = threading.Event()

    def __enter__(self):
        self._condition.__enter__()
        return self

    def __exit__(self, *args):
        return self._condition.__exit__(*args)

    def wait(self, timeout=None):
        self.waiting.set()
        return self._condition.wait(timeout)

    def notify(self, n=1):
        return self._condition.notify(n)

    def notify_all(self):
        return self._condition.notify_all()


def _probed(gate):
    gate._condition = _ConditionWaitProbe(gate._condition)
    return gate


def test_duplicate_context_remains_live_after_leader_ticket_release():
    gate = _probed(make_gate())
    leader_entered = threading.Event()
    release_leader = threading.Event()
    duplicate_body = threading.Event()
    release_duplicate = threading.Event()
    results = []

    def leader():
        with gate.mandatory(("stop", "shared")) as execute:
            assert execute
            leader_entered.set()
            assert release_leader.wait(1)

    def duplicate():
        assert leader_entered.wait(1)
        with gate.mandatory(("stop", "shared")) as execute:
            results.append(execute)
            duplicate_body.set()
            assert release_duplicate.wait(1)

    a = threading.Thread(target=leader)
    b = threading.Thread(target=duplicate)
    a.start()
    assert leader_entered.wait(1)
    b.start()
    assert gate._condition.waiting.wait(1)
    gate.begin_draining()
    release_leader.set()
    assert duplicate_body.wait(1)
    with pytest.raises(OwnerMutationError):
        gate.close()
    assert results == [False]
    release_duplicate.set()
    a.join(1); b.join(1)
    gate.close()
    assert gate.state is OwnerMutationState.CLOSED


def test_mandatory_capacity_waiter_is_counted_until_ticket_handoff_and_exit():
    gate = _probed(make_gate(mandatory_intent_capacity=1))
    first_entered = threading.Event()
    release_first = threading.Event()
    second_entered = threading.Event()
    release_second = threading.Event()

    def first():
        with gate.mandatory("first") as execute:
            assert execute
            first_entered.set()
            assert release_first.wait(1)

    def second():
        with gate.mandatory("second") as execute:
            assert execute
            second_entered.set()
            assert release_second.wait(1)

    a = threading.Thread(target=first)
    b = threading.Thread(target=second)
    a.start()
    assert first_entered.wait(1)
    b.start()
    assert gate._condition.waiting.wait(1)
    gate.begin_draining()
    release_first.set()
    assert second_entered.wait(1)
    with pytest.raises(OwnerMutationError):
        gate.close()
    release_second.set()
    a.join(1); b.join(1)
    gate.close()
    assert gate._mandatory_admissions == gate._mandatory_contexts == 0


def test_multiple_duplicate_joiners_all_remain_accounted_until_context_exit():
    gate = _probed(make_gate())
    leader_entered = threading.Event()
    release_leader = threading.Event()
    duplicate_bodies = [threading.Event(), threading.Event()]
    release_bodies = [threading.Event(), threading.Event()]
    results = []

    def leader():
        with gate.mandatory("one-key") as execute:
            assert execute
            leader_entered.set()
            assert release_leader.wait(1)

    def duplicate(index):
        assert leader_entered.wait(1)
        with gate.mandatory("one-key") as execute:
            results.append(execute)
            duplicate_bodies[index].set()
            assert release_bodies[index].wait(1)

    threads = [threading.Thread(target=leader)]
    threads += [threading.Thread(target=duplicate, args=(i,)) for i in range(2)]
    threads[0].start()
    assert leader_entered.wait(1)
    for thread in threads[1:]:
        thread.start()
    # Both duplicate threads have reached the real Condition wait.
    assert gate._condition.waiting.wait(1)
    # Wait until the two admission calls have registered; Condition.wait releases the lock.
    with gate._condition:
        assert gate._mandatory_admissions == 2
    gate.begin_draining()
    release_leader.set()
    assert all(event.wait(1) for event in duplicate_bodies)
    with pytest.raises(OwnerMutationError):
        gate.close()
    for event in release_bodies:
        event.set()
    for thread in threads:
        thread.join(1)
    assert results == [False, False]
    gate.close()


def test_mandatory_accounting_balances_on_body_and_acquisition_errors():
    gate = make_gate()
    with pytest.raises(RuntimeError):
        with gate.mandatory("body-error") as execute:
            assert execute
            raise RuntimeError("expected")
    with pytest.raises(OwnerMutationError):
        with gate.hold():
            gate.acquire_mandatory("reentrant")
    assert gate._mandatory_admissions == 0
    assert gate._mandatory_contexts == 0
    assert gate.mandatory_outstanding == 0


def test_protocol_v2_declares_caller_facing_context_manager_signatures():
    from typing import get_type_hints, ContextManager
    from runtime.owner_mutation import OwnerMutationGateProtocol
    hints = get_type_hints(OwnerMutationGateProtocol.hold)
    assert hints["return"] == ContextManager[OwnerMutationGateProtocol]
    hints = get_type_hints(OwnerMutationGateProtocol.mandatory)
    assert hints["intent"] is not None
    assert hints["return"] == ContextManager[bool]



def test_direct_low_level_duplicate_and_capacity_admissions_balance():
    gate = _probed(make_gate(mandatory_intent_capacity=1))
    assert gate.acquire_mandatory("leader")
    duplicate_result = []

    def duplicate():
        duplicate_result.append(gate.acquire_mandatory("leader"))

    dup = threading.Thread(target=duplicate)
    dup.start()
    assert gate._condition.waiting.wait(1)
    gate.release()
    dup.join(1)
    assert duplicate_result == [False]
    assert gate._mandatory_admissions == 0

    assert gate.acquire_mandatory("capacity-owner")
    gate._condition.waiting.clear()
    capacity_result = []

    def capacity_waiter():
        acquired = gate.acquire_mandatory("capacity-next")
        capacity_result.append(acquired)
        if acquired:
            gate.release()

    waiter = threading.Thread(target=capacity_waiter)
    waiter.start()
    assert gate._condition.waiting.wait(1)
    with gate._condition:
        assert gate._mandatory_admissions == 1
    gate.release()
    waiter.join(1)
    assert capacity_result == [True]
    assert gate._mandatory_admissions == 0
    assert gate._mandatory_contexts == 0
    assert gate.mandatory_outstanding == 0
    gate.begin_draining()
    gate.close()


def test_repeated_close_after_closed_is_idempotent_and_late_context_is_rejected():
    gate = make_gate()
    gate.begin_draining()
    gate.close()
    gate.close()
    with pytest.raises(OwnerMutationBusy):
        with gate.mandatory("too-late"):
            pytest.fail("CLOSED Gate must reject before entering the context body")
    assert gate.state is OwnerMutationState.CLOSED
