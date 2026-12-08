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
