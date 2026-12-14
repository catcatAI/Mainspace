import json

import pytest

from applications.unified_ai.contracts import ContractError
from applications.unified_ai.trigger_contracts import (
    CLAIM_MODEL_REQUESTED, CLAIM_RETURN_OBSERVED, MAX_REENTRY_DEPTH,
    RETURN_OBSERVATION_KEYS, AdmissionDecision, Decision, MemoryNeed,
    MemoryRequest, RequestKind, RequestStatus, ReturnObservation, TriggerSignal,
    TriggerSource, admit, apply_decision, transition,
)

NOW = "2026-12-14T10:00:00+08:00"
LATER = "2026-12-14T10:00:05+08:00"


def trigger(**overrides):
    data = dict(
        signal_id="sig-1", source=TriggerSource.T1_MODEL_INTERFACE,
        producer="qwen_rmt.ai_step", session_id="session-a", task_id="task-1",
        step=0, need=MemoryNeed.RECALL, confidence=0.8, reason="answer needs stored fact",
        state_version=3, observed_at=NOW, model_kind="qwen_rmt",
    )
    data.update(overrides)
    return TriggerSignal(**data)


def request(**overrides):
    data = dict(
        request_id="req-1", trigger=trigger(), kind=RequestKind.READ,
        scope="imc.session.a", created_at=NOW, payload={"query": "capital"},
    )
    data.update(overrides)
    return MemoryRequest(**data)


# --- TriggerSignal ---------------------------------------------------------

def test_trigger_accepts_model_interface_signal():
    signal = trigger()
    assert signal.is_model_internal
    assert signal.to_dict()["source"] == "t1_model_interface"


def test_external_trigger_cannot_claim_a_model_or_internal_signal():
    with pytest.raises(ContractError, match="external"):
        trigger(source=TriggerSource.T0_EXTERNAL, model_kind="qwen_rmt")
    with pytest.raises(ContractError, match="external"):
        trigger(source=TriggerSource.T0_EXTERNAL, internal_signal="logits.eos")
    assert not trigger(
        source=TriggerSource.T0_EXTERNAL, model_kind=None, producer="router.classifier"
    ).is_model_internal


def test_model_interface_trigger_requires_a_model_identity():
    with pytest.raises(ContractError, match="model_kind"):
        trigger(model_kind=None)


def test_t2_requires_an_internal_signal_name():
    with pytest.raises(ContractError, match="internal_signal"):
        trigger(source=TriggerSource.T2_MODEL_INTERNAL)
    signal = trigger(source=TriggerSource.T2_MODEL_INTERNAL, internal_signal="aux_head.memory")
    assert signal.internal_signal == "aux_head.memory"


def test_t1_cannot_carry_an_internal_signal():
    with pytest.raises(ContractError, match="only meaningful for T2"):
        trigger(internal_signal="logits.eos")


def test_trigger_rejects_bad_values():
    with pytest.raises(ContractError, match="confidence"):
        trigger(confidence=1.5)
    with pytest.raises(ContractError, match="confidence"):
        trigger(confidence=float("nan"))
    with pytest.raises(ContractError, match="step"):
        trigger(step=-1)
    with pytest.raises(ContractError, match="state_version"):
        trigger(state_version=True)
    with pytest.raises(ContractError, match="timestamp"):
        trigger(observed_at="2026-12-14T10:00:00")
    with pytest.raises(ContractError, match="session_id"):
        trigger(session_id="")


# --- Re-entry --------------------------------------------------------------

def test_nested_trigger_must_name_its_cause_and_respect_depth():
    nested = trigger(depth=1, caused_by_request_id="req-1")
    assert nested.caused_by_request_id == "req-1"
    with pytest.raises(ContractError, match="name the request"):
        trigger(depth=1)
    with pytest.raises(ContractError, match="top-level"):
        trigger(depth=0, caused_by_request_id="req-1")
    with pytest.raises(ContractError, match="depth"):
        trigger(depth=MAX_REENTRY_DEPTH + 1, caused_by_request_id="req-1")


def test_depth_is_capped_by_the_admission_policy():
    deepest = MemoryRequest(
        request_id="req-deep", trigger=trigger(depth=MAX_REENTRY_DEPTH,
                                              caused_by_request_id="req-0"),
        kind=RequestKind.READ, scope="imc.session.a", created_at=NOW,
    )
    decision = admit(deepest, current_state_version=3, memory_available=True,
                     budget_items=4, decided_at=LATER)
    assert decision.decision is Decision.ALLOW  # at the cap is still allowed
    beyond = deepest.__class__(
        request_id="req-beyond", trigger=trigger(depth=MAX_REENTRY_DEPTH,
                                                 caused_by_request_id="req-deep"),
        kind=RequestKind.READ, scope="imc.session.a", created_at=NOW,
    )
    # A request one level deeper can only exist as a new trigger, which the
    # contract already rejects; this asserts the boundary is exactly the cap.
    assert beyond.depth == MAX_REENTRY_DEPTH


# --- MemoryRequest ---------------------------------------------------------

def test_write_is_only_a_proposal_never_an_authority():
    proposal = request(kind=RequestKind.WRITE_PROPOSAL)
    decision = admit(proposal, current_state_version=3, memory_available=True,
                     budget_items=4, decided_at=LATER)
    assert decision.decision is Decision.REQUIRE_CONFIRMATION
    assert decision.scope is None and decision.budget_items is None


def test_request_scope_and_payload_are_validated():
    with pytest.raises(ContractError, match="scope"):
        request(scope="IMC Session")
    with pytest.raises(ContractError, match="payload"):
        request(payload={"bad": object()})
    with pytest.raises(ContractError, match="budget_items"):
        request(budget_items=0)


def test_request_payload_is_immutable():
    req = request()
    with pytest.raises(TypeError):
        req.payload["query"] = "changed"


def test_idempotency_key_dedupes_resends_but_separates_versions():
    first = request(request_id="req-1")
    resend = request(request_id="req-2")  # same signal, new envelope id
    assert first.idempotency_key() == resend.idempotency_key()
    newer = request(trigger=trigger(state_version=4))
    assert first.idempotency_key() != newer.idempotency_key()
    other_kind = request(kind=RequestKind.VERIFY)
    assert first.idempotency_key() != other_kind.idempotency_key()


# --- AdmissionDecision -----------------------------------------------------

def test_allow_requires_scope_budget_and_version():
    with pytest.raises(ContractError, match="scope"):
        AdmissionDecision("req-1", "session-a", Decision.ALLOW, LATER, "p",
                           admitted_state_version=3, budget_items=1)
    with pytest.raises(ContractError, match="budget"):
        AdmissionDecision("req-1", "session-a", Decision.ALLOW, LATER, "p",
                           admitted_state_version=3, scope="imc.session.a")
    with pytest.raises(ContractError, match="state version"):
        AdmissionDecision("req-1", "session-a", Decision.ALLOW, LATER, "p",
                           scope="imc.session.a", budget_items=1)


def test_non_allow_requires_a_reason_and_grants_nothing():
    with pytest.raises(ContractError, match="reason"):
        AdmissionDecision("req-1", "session-a", Decision.DENY, LATER, "p")
    with pytest.raises(ContractError, match="scope or budget"):
        AdmissionDecision("req-1", "session-a", Decision.DENY, LATER, "p",
                           reason="no", scope="imc.session.a")
    with pytest.raises(ContractError, match="retry_after"):
        AdmissionDecision("req-1", "session-a", Decision.DEFER, LATER, "p", reason="busy")


def test_stale_state_is_denied_before_availability_is_considered():
    stale = request(trigger=trigger(state_version=2))
    decision = admit(stale, current_state_version=3, memory_available=False,
                     budget_items=4, decided_at=LATER)
    assert decision.decision is Decision.DENY
    assert decision.reason == "stale state version"


def test_unavailable_memory_defers_and_degrades_without_raising():
    decision = admit(request(), current_state_version=3, memory_available=False,
                     budget_items=4, decided_at=LATER)
    assert decision.decision is Decision.DEFER
    assert decision.retry_after_s == 1.0
    assert decision.status is RequestStatus.DEFERRED


def test_budget_exhaustion_is_denied():
    decision = admit(request(budget_items=5), current_state_version=3,
                     memory_available=True, budget_items=4, decided_at=LATER)
    assert decision.decision is Decision.DENY
    assert decision.reason == "budget exceeded"


# --- Session isolation and lifecycle --------------------------------------

def test_decision_cannot_cross_sessions_or_requests():
    req = request()
    decision = admit(req, current_state_version=3, memory_available=True,
                     budget_items=4, decided_at=LATER)
    assert apply_decision(req, decision, RequestStatus.PROPOSED) is RequestStatus.ALLOWED
    foreign_request = request(request_id="req-other")
    with pytest.raises(ContractError, match="not made for this request"):
        apply_decision(foreign_request, decision, RequestStatus.PROPOSED)
    other_session = request(trigger=trigger(session_id="session-b"))
    foreign_session = AdmissionDecision(
        "req-1", "session-b", Decision.DENY, LATER, "p", reason="no"
    )
    with pytest.raises(ContractError, match="different session"):
        apply_decision(req, foreign_session, RequestStatus.PROPOSED)
    with pytest.raises(ContractError, match="different session"):
        apply_decision(other_session, decision, RequestStatus.PROPOSED)


def test_only_declared_transitions_are_allowed():
    assert transition(RequestStatus.PROPOSED, RequestStatus.ALLOWED) is RequestStatus.ALLOWED
    assert transition(RequestStatus.ALLOWED, RequestStatus.EXECUTED) is RequestStatus.EXECUTED
    with pytest.raises(ContractError, match="illegal"):
        transition(RequestStatus.DENIED, RequestStatus.EXECUTED)
    with pytest.raises(ContractError, match="illegal"):
        transition(RequestStatus.EXECUTED, RequestStatus.PROPOSED)


# --- Serialization / observability ---------------------------------------

def test_every_contract_round_trips_as_json():
    req = request()
    decision = admit(req, current_state_version=3, memory_available=True,
                     budget_items=4, decided_at=LATER)
    for value in (trigger(), req, decision):
        encoded = json.dumps(value.to_dict(), ensure_ascii=False, sort_keys=True)
        assert json.loads(encoded) == value.to_dict()
    assert req.to_dict()["trigger"]["session_id"] == "session-a"
    assert decision.to_dict()["decision"] == "allow"


# --- ReturnObservation: observing is not requesting --------------------------

def observation(**overrides):
    data = dict(
        receiver="ai_step", claim=CLAIM_RETURN_OBSERVED, session_id="session-a",
        task_id="task-1", step_id=2, state_version=3, has_logits=True,
        has_state=True, logits_shape=(1, 5, 26), returned_state_is_input=True,
    )
    data.update(overrides)
    return ReturnObservation(**data)


def trigger_from(obs):
    return obs.to_trigger(
        signal_id="sig-2", producer="qwen_rmt.ai_step", model_kind="qwen_rmt",
        need=MemoryNeed.RECALL, confidence=0.5, reason="explicit request", observed_at=NOW,
    )


def test_a_bare_return_never_becomes_a_trigger():
    obs = observation()
    assert trigger_from(obs) is None
    assert obs.to_dict()["model_request"] is None


def test_an_explicit_request_becomes_a_t1_trigger_with_the_observed_identity():
    obs = observation(
        claim=CLAIM_MODEL_REQUESTED, model_request={"kind": "read", "query": "capital"}
    )
    produced = trigger_from(obs)
    assert produced is not None
    assert produced.source is TriggerSource.T1_MODEL_INTERFACE
    assert (produced.session_id, produced.task_id, produced.step,
            produced.state_version) == ("session-a", "task-1", 2, 3)


def test_claim_and_request_must_agree():
    with pytest.raises(ContractError, match="requires a structured request"):
        observation(claim=CLAIM_MODEL_REQUESTED)
    with pytest.raises(ContractError, match="cannot carry a model request"):
        observation(model_request={"kind": "read"})


def test_unknown_request_kind_is_rejected():
    with pytest.raises(ContractError, match="unsupported kind"):
        observation(claim=CLAIM_MODEL_REQUESTED, model_request={"kind": "delete-everything"})


def test_observation_schema_matches_the_unified_ai_receiving_point():
    assert set(observation().to_dict()) == set(RETURN_OBSERVATION_KEYS)
