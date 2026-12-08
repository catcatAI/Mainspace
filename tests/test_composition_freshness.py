import threading
import time
import pytest
from runtime.composition_freshness import (
    CompositionFreshnessBusy, CompositionFreshnessConfig,
    CompositionFreshnessError, CompositionFreshnessGate,
)


def gate(**overrides):
    values = dict(acquisition_timeout_seconds=0.2,
                  hold_deadline_seconds=1.0, max_waiters=4)
    values.update(overrides)
    return CompositionFreshnessGate(CompositionFreshnessConfig(**values))


def test_gate_excludes_other_thread_and_releases():
    item = gate()
    entered = threading.Event()
    acquired = threading.Event()
    def waiter():
        entered.set()
        with item.hold():
            acquired.set()
    with item.hold():
        thread = threading.Thread(target=waiter)
        thread.start()
        entered.wait(1)
        time.sleep(0.02)
        assert not acquired.is_set()
    thread.join(1)
    assert acquired.is_set()


def test_gate_is_non_reentrant():
    item = gate()
    with item.hold():
        with pytest.raises(CompositionFreshnessError):
            item.acquire()


def test_gate_timeout_and_waiter_capacity_fail_closed():
    item = gate(acquisition_timeout_seconds=0.02, max_waiters=1)
    acquired = threading.Event()
    errors = []
    def waiter():
        try:
            item.acquire()
            acquired.set()
            item.release()
        except Exception as exc:
            errors.append(exc)
    with item.hold():
        thread = threading.Thread(target=waiter)
        thread.start()
        thread.join(0.2)
        assert not acquired.is_set()
        assert errors and isinstance(errors[0], CompositionFreshnessBusy)


def test_hold_deadline_is_cooperative():
    item = gate(hold_deadline_seconds=0.01)
    with item.hold():
        time.sleep(0.02)
        assert item.deadline_exceeded()


def test_gate_cannot_be_closed_while_held():
    item = gate()
    with item.hold():
        with pytest.raises(CompositionFreshnessError):
            item.close()
    item.begin_draining()
    item.close()
    assert item.is_closed


def test_gate_enforces_fifo_waiter_order():
    item = gate()
    order = []
    ready = [threading.Event(), threading.Event()]
    def waiter(index):
        ready[index].set()
        with item.hold():
            order.append(index)
    with item.hold():
        first = threading.Thread(target=waiter, args=(0,))
        first.start()
        assert ready[0].wait(1)
        time.sleep(0.02)
        second = threading.Thread(target=waiter, args=(1,))
        second.start()
        assert ready[1].wait(1)
        time.sleep(0.02)
    first.join(1)
    second.join(1)
    assert order == [0, 1]


def test_gate_waiter_capacity_rejects_excess_waiter_before_enqueue():
    item = gate(acquisition_timeout_seconds=0.5, max_waiters=1)
    started = threading.Event()
    result = []
    def first_waiter():
        started.set()
        try:
            with item.hold():
                result.append("first")
        except Exception as exc:
            result.append(exc)
    with item.hold():
        first = threading.Thread(target=first_waiter)
        first.start()
        assert started.wait(1)
        time.sleep(0.02)
        errors = []
        def second_waiter():
            try:
                item.acquire()
            except Exception as exc:
                errors.append(exc)
        second = threading.Thread(target=second_waiter)
        second.start()
        second.join(1)
        assert errors and isinstance(errors[0], CompositionFreshnessBusy)
    first.join(1)
    assert result == ["first"]



def test_legacy_gate_alias_preserves_mandatory_context_close_quiescence():
    item = gate()
    entered = threading.Event()
    release = threading.Event()

    def mandatory_scope():
        with item.mandatory("legacy-stop") as execute:
            assert execute
            entered.set()
            assert release.wait(1)

    thread = threading.Thread(target=mandatory_scope)
    thread.start()
    assert entered.wait(1)
    item.begin_draining()
    with pytest.raises(CompositionFreshnessError):
        item.close()
    release.set()
    thread.join(1)
    item.close()
    assert item.is_closed
