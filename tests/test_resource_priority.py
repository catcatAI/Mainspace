import pytest

from runtime.resource_priority import (
    PressureMetrics,
    PressureState,
    PresentationMode,
    ResourcePolicyError,
    ResourcePriorityArbiter,
    ServiceClass,
)


def test_normal_budget_reserves_os_and_presentation_before_apps():
    decision = ResourcePriorityArbiter().evaluate(PressureMetrics(), now=0)
    assert decision.state is PressureState.NORMAL
    shares = decision.budget.cpu_share_pct
    assert shares[ServiceClass.OS_CRITICAL] > shares[ServiceClass.APP_INTERACTIVE]
    assert shares[ServiceClass.PRESENTATION_CONTROL] > shares[ServiceClass.APP_BACKGROUND]
    assert sum(shares.values()) == 100
    assert decision.budget.preserve_last_known_good is True


def test_constrained_pressure_reduces_apps_and_degrades_optional_presentation():
    arbiter = ResourcePriorityArbiter()
    decision = arbiter.evaluate(PressureMetrics(memory=0.80), now=1)
    assert decision.state is PressureState.CONSTRAINED
    assert decision.budget.presentation_mode is PresentationMode.REDUCED
    assert decision.budget.animation_enabled is False
    assert decision.budget.cpu_share_pct[ServiceClass.APP_BACKGROUND] == 5
    assert decision.budget.cpu_share_pct[ServiceClass.PRESENTATION_CONTROL] == 18


def test_os_critical_pressure_keeps_static_presentation_and_minimum_control_budget():
    arbiter = ResourcePriorityArbiter()
    decision = arbiter.evaluate(PressureMetrics(memory=0.98), now=1)
    assert decision.state is PressureState.OS_CRITICAL
    assert decision.budget.presentation_mode is PresentationMode.STATIC
    assert decision.budget.cpu_share_pct[ServiceClass.OS_CRITICAL] == 70
    assert decision.budget.cpu_share_pct[ServiceClass.PRESENTATION_CONTROL] == 18
    assert decision.budget.cpu_share_pct[ServiceClass.APP_INTERACTIVE] == 8
    assert decision.budget.cpu_share_pct[ServiceClass.APP_BACKGROUND] == 2
    assert decision.budget.preserve_last_known_good is True
    assert decision.budget.frame_queue_limit == 1


def test_compositor_deadline_misses_degrade_quality_without_escalating_os_critical():
    decision = ResourcePriorityArbiter().evaluate(
        PressureMetrics(compositor_deadline_miss=0.20), now=1
    )
    assert decision.state is PressureState.CONSTRAINED
    assert decision.budget.presentation_mode is PresentationMode.REDUCED
    assert decision.budget.cpu_share_pct[ServiceClass.PRESENTATION_CONTROL] >= 15


def test_escalation_is_immediate_but_critical_deescalation_has_hysteresis():
    arbiter = ResourcePriorityArbiter()
    assert arbiter.evaluate(PressureMetrics(memory=0.99), now=0).state is PressureState.OS_CRITICAL
    assert arbiter.evaluate(PressureMetrics(memory=0.50), now=1).state is PressureState.OS_CRITICAL
    # Critical pressure remains latched until its lower exit threshold is stable.
    assert arbiter.evaluate(PressureMetrics(memory=0.50), now=2).state is PressureState.OS_CRITICAL
    assert arbiter.evaluate(PressureMetrics(memory=0.50), now=7).state is PressureState.RECOVERY


def test_recovery_is_gradual_and_new_pressure_escalates_immediately():
    arbiter = ResourcePriorityArbiter()
    arbiter.evaluate(PressureMetrics(memory=0.99), now=0)
    arbiter.evaluate(PressureMetrics(memory=0.50), now=1)
    arbiter.evaluate(PressureMetrics(memory=0.50), now=6)
    assert arbiter.evaluate(PressureMetrics(), now=7).state is PressureState.RECOVERY
    assert arbiter.evaluate(PressureMetrics(), now=12).state is PressureState.NORMAL
    assert arbiter.evaluate(PressureMetrics(run_queue=0.99), now=13).state is PressureState.OS_CRITICAL


def test_backend_failure_selects_static_fallback_without_claiming_device_recovery():
    decision = ResourcePriorityArbiter().evaluate(
        PressureMetrics(backend_healthy=False), now=1
    )
    assert decision.state is PressureState.NORMAL
    assert decision.presentation_backend_healthy is False
    assert decision.budget.presentation_mode is PresentationMode.STATIC
    assert decision.budget.preserve_last_known_good is True


def test_cpu_pressure_and_io_pressure_are_independent_inputs():
    arbiter = ResourcePriorityArbiter()
    assert arbiter.evaluate(PressureMetrics(cpu_saturation=0.80), now=0).state is PressureState.CONSTRAINED
    arbiter = ResourcePriorityArbiter()
    assert arbiter.evaluate(PressureMetrics(io=0.99), now=0).state is PressureState.OS_CRITICAL


@pytest.mark.parametrize("kwargs", [
    {"memory": 1.1},
    {"run_queue": -0.1},
    {"io": float("nan")},
    {"storage_bandwidth": 1.2},
    {"storage_iops": -0.1},
    {"storage_latency": float("inf")},
    {"memory_bandwidth": float("inf")},
    {"cpu_saturation": True},
])
def test_invalid_pressure_metrics_are_rejected(kwargs):
    with pytest.raises(ResourcePolicyError):
        PressureMetrics(**kwargs)


def test_non_monotonic_time_is_rejected():
    arbiter = ResourcePriorityArbiter()
    arbiter.evaluate(PressureMetrics(), now=10)
    with pytest.raises(ResourcePolicyError, match="monotonic"):
        arbiter.evaluate(PressureMetrics(), now=9)


def test_thresholds_reject_missing_hysteresis_gap():
    from runtime.resource_priority import PressureThresholds
    with pytest.raises(ResourcePolicyError):
        PressureThresholds(constrained_enter=0.7, constrained_exit=0.7)


def test_budget_cpu_share_mapping_is_immutable():
    decision = ResourcePriorityArbiter().evaluate(PressureMetrics(), now=0)
    with pytest.raises(TypeError):
        decision.budget.cpu_share_pct[ServiceClass.OS_CRITICAL] = 0


def test_os_critical_does_not_drop_to_constrained_without_critical_exit_dwell():
    arbiter = ResourcePriorityArbiter()
    arbiter.evaluate(PressureMetrics(memory=0.99), now=0)
    # Below critical entry but above critical exit: remain OS-critical.
    assert arbiter.evaluate(PressureMetrics(memory=0.90), now=10).state is PressureState.OS_CRITICAL
    # Below critical exit but still constrained: dwell before dropping one level.
    assert arbiter.evaluate(PressureMetrics(memory=0.80), now=11).state is PressureState.OS_CRITICAL
    assert arbiter.evaluate(PressureMetrics(memory=0.80), now=16).state is PressureState.CONSTRAINED


def test_critical_pressure_steps_down_to_constrained_when_exit_is_not_fully_healthy():
    arbiter = ResourcePriorityArbiter()
    arbiter.evaluate(PressureMetrics(memory=0.99), now=0)
    arbiter.evaluate(PressureMetrics(memory=0.70), now=1)
    assert arbiter.evaluate(PressureMetrics(memory=0.70), now=6).state is PressureState.CONSTRAINED


def test_storage_bandwidth_and_queue_pressure_can_trigger_os_critical():
    assert ResourcePriorityArbiter().evaluate(
        PressureMetrics(storage_bandwidth=0.99), now=0
    ).state is PressureState.OS_CRITICAL
    assert ResourcePriorityArbiter().evaluate(
        PressureMetrics(storage_queue=0.99), now=0
    ).state is PressureState.OS_CRITICAL


def test_memory_and_network_bandwidth_pressure_trigger_constrained_mode():
    assert ResourcePriorityArbiter().evaluate(
        PressureMetrics(memory_bandwidth=0.80), now=0
    ).state is PressureState.CONSTRAINED
    assert ResourcePriorityArbiter().evaluate(
        PressureMetrics(network_bandwidth=0.80), now=0
    ).state is PressureState.CONSTRAINED


def test_storage_tail_latency_can_escalate_to_os_critical():
    assert ResourcePriorityArbiter().evaluate(
        PressureMetrics(storage_latency=0.99), now=0
    ).state is PressureState.OS_CRITICAL
