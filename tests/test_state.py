from runtime.state import RuntimeState, can_transition, TRANSITIONS


def test_basic_transitions():
    assert can_transition(RuntimeState.OFFLINE, RuntimeState.BOOTING)
    assert can_transition(RuntimeState.BOOTING, RuntimeState.READY)
    assert not can_transition(RuntimeState.OFFLINE, RuntimeState.READY)
    assert not can_transition(RuntimeState.STOPPED, RuntimeState.READY)


def test_all_states_have_entries():
    assert len(TRANSITIONS) == len(RuntimeState)
    for s in RuntimeState:
        assert s in TRANSITIONS
