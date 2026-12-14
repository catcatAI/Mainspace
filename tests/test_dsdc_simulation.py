from applications.unified_ai.dsdc_simulation import (
    MemoryItem, SimulatedEMC, SimulatedIMC, assert_equal_information_budget, run_arm,
)
from applications.unified_ai.trigger_contracts import (
    MemoryNeed, MemoryRequest, RequestKind, TriggerSignal, TriggerSource,
)


def make_request(*, version=3, budget_items=2):
    signal = TriggerSignal(
        signal_id="sig-1", source=TriggerSource.T1_MODEL_INTERFACE,
        producer="test-model", session_id="session-1", task_id="task-1",
        step=1, need=MemoryNeed.RECALL, confidence=0.8, reason="need prior state",
        state_version=version, observed_at="2026-12-14T00:00:00+00:00",
        model_kind="test",
    )
    return MemoryRequest(
        request_id="req-1", trigger=signal, kind=RequestKind.READ,
        scope="memory.read", created_at="2026-12-14T00:00:00+00:00",
        budget_items=budget_items,
    )


def counter(text):
    return len(text.split())


def fixtures():
    imc = SimulatedIMC([MemoryItem("state.step", "step three", "STATE")])
    emc = SimulatedEMC([MemoryItem("episode.error", "missing field", "EPISODE")])
    return imc, emc


def test_all_four_arms_are_read_only_and_share_tokenizer():
    imc, emc = fixtures()
    req = make_request()
    results = {
        arm: run_arm(
            arm, imc=imc, emc=emc, request=req, current_state_version=3,
            token_budget=100, token_counter=counter,
        )
        for arm in "ABCD"
    }
    assert results["A"].items == ()
    assert results["B"].items == (*imc.snapshot(), *emc.snapshot())
    assert results["C"].items == results["D"].items
    assert results["D"].admitted is True
    assert_equal_information_budget(results, 100)
    assert imc.snapshot()[0].value == "step three"
    assert emc.snapshot()[0].value == "missing field"


def test_dccc_denies_stale_state_without_reading():
    imc, emc = fixtures()
    result = run_arm(
        "D", imc=imc, emc=emc, request=make_request(version=2),
        current_state_version=3, token_budget=100, token_counter=counter,
    )
    assert result.admitted is False
    assert result.decision == "deny"
    assert result.items == ()


def test_dccc_defers_when_memory_unavailable():
    imc, emc = fixtures()
    result = run_arm(
        "D", imc=imc, emc=emc, request=make_request(),
        current_state_version=3, token_budget=100, token_counter=counter,
        memory_available=False,
    )
    assert result.admitted is False
    assert result.decision == "defer"
    assert result.items == ()


def test_token_budget_is_enforced_identically():
    imc, emc = fixtures()
    results = [
        run_arm(
            arm, imc=imc, emc=emc, request=make_request(),
            current_state_version=3, token_budget=2, token_counter=counter,
        )
        for arm in "BCD"
    ]
    assert all(result.token_count <= 2 for result in results)
    assert len({result.token_budget for result in results}) == 1
    assert all(result.token_budget == 2 for result in results)


def test_token_counter_contract_is_checked():
    imc, emc = fixtures()
    try:
        run_arm(
            "B", imc=imc, emc=emc, request=make_request(),
            current_state_version=3, token_budget=100,
            token_counter=lambda _: -1,
        )
    except ValueError as exc:
        assert "token_counter" in str(exc)
    else:
        raise AssertionError("negative token cost must be rejected")


def test_all_memory_arms_apply_the_same_requested_item_limit():
    imc, emc = fixtures()
    req = make_request(budget_items=1)
    results = [
        run_arm(arm, imc=imc, emc=emc, request=req, current_state_version=3,
               token_budget=100, token_counter=counter)
        for arm in "BCD"
    ]
    assert all(len(result.items) == 1 for result in results)


def test_dccc_policy_item_budget_can_deny_a_request():
    imc, emc = fixtures()
    result = run_arm(
        "D", imc=imc, emc=emc, request=make_request(), current_state_version=3,
        token_budget=100, token_counter=counter, admission_budget_items=0,
    )
    assert result.admitted is False
    assert result.reason == "budget exceeded"
    assert result.items == ()
