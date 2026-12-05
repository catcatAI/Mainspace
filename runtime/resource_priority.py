"""Deterministic software policy for OS resource priority and display continuity.

This module is a policy simulator only. It does not call the OS scheduler,
read host metrics, control a compositor, or access display/GPU devices.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
import math
from types import MappingProxyType
from typing import Mapping


class ResourcePolicyError(ValueError):
    pass


class PressureState(str, Enum):
    NORMAL = "normal"
    CONSTRAINED = "constrained"
    OS_CRITICAL = "os_critical"
    RECOVERY = "recovery"


class ServiceClass(str, Enum):
    OS_CRITICAL = "os_critical"
    PRESENTATION_CONTROL = "presentation_control"
    PRESENTATION_QUALITY = "presentation_quality"
    APP_INTERACTIVE = "app_interactive"
    APP_BACKGROUND = "app_background"


class PresentationMode(str, Enum):
    FULL = "full"
    REDUCED = "reduced"
    STATIC = "static"


@dataclass(frozen=True)
class PressureMetrics:
    """Synthetic normalized pressure inputs; each numeric value is in [0, 1]."""

    memory: float = 0.0
    run_queue: float = 0.0
    io: float = 0.0
    storage_bandwidth: float = 0.0
    storage_iops: float = 0.0
    storage_queue: float = 0.0
    storage_latency: float = 0.0
    memory_bandwidth: float = 0.0
    network_bandwidth: float = 0.0
    cpu_saturation: float = 0.0
    compositor_deadline_miss: float = 0.0
    backend_healthy: bool = True

    def __post_init__(self) -> None:
        for name in ("memory", "run_queue", "io", "storage_bandwidth",
                     "storage_iops", "storage_queue", "storage_latency", "memory_bandwidth",
                     "network_bandwidth", "cpu_saturation", "compositor_deadline_miss"):
            value = getattr(self, name)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or not 0.0 <= value <= 1.0):
                raise ResourcePolicyError(f"{name} must be finite and between 0 and 1")
        if not isinstance(self.backend_healthy, bool):
            raise ResourcePolicyError("backend_healthy must be bool")


@dataclass(frozen=True)
class PressureThresholds:
    constrained_enter: float = 0.75
    constrained_exit: float = 0.60
    critical_memory_enter: float = 0.95
    critical_run_queue_enter: float = 0.95
    critical_io_enter: float = 0.98
    critical_memory_exit: float = 0.85
    critical_run_queue_exit: float = 0.80
    critical_io_exit: float = 0.85
    compositor_miss_enter: float = 0.10
    compositor_miss_exit: float = 0.03
    recovery_dwell_seconds: float = 5.0

    def __post_init__(self) -> None:
        for name in (
            "constrained_enter", "constrained_exit", "critical_memory_enter",
            "critical_run_queue_enter", "critical_io_enter",
            "critical_memory_exit", "critical_run_queue_exit",
            "critical_io_exit", "compositor_miss_enter",
            "compositor_miss_exit",
        ):
            value = getattr(self, name)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or not 0.0 <= value <= 1.0):
                raise ResourcePolicyError(f"{name} must be between 0 and 1")
        if self.constrained_exit >= self.constrained_enter:
            raise ResourcePolicyError("constrained exit must be below enter")
        if self.compositor_miss_exit >= self.compositor_miss_enter:
            raise ResourcePolicyError("compositor miss exit must be below enter")
        for enter, leave in (
            (self.critical_memory_enter, self.critical_memory_exit),
            (self.critical_run_queue_enter, self.critical_run_queue_exit),
            (self.critical_io_enter, self.critical_io_exit),
        ):
            if leave >= enter:
                raise ResourcePolicyError("critical exit thresholds must be below enter")
        if (isinstance(self.recovery_dwell_seconds, bool)
                or not isinstance(self.recovery_dwell_seconds, (int, float))
                or not math.isfinite(self.recovery_dwell_seconds)
                or self.recovery_dwell_seconds < 0):
            raise ResourcePolicyError("recovery dwell must be finite and non-negative")


@dataclass(frozen=True)
class ResourceBudget:
    """Advisory CPU shares and presentation limits; not kernel-enforced quotas."""

    cpu_share_pct: Mapping[ServiceClass, int]
    presentation_mode: PresentationMode
    frame_queue_limit: int
    animation_enabled: bool
    optional_effects_enabled: bool
    asset_decode_budget_kib_per_tick: int
    preserve_last_known_good: bool = True
    reserve_presentation_control: bool = True

    def __post_init__(self) -> None:
        shares = dict(self.cpu_share_pct)
        if set(shares) != set(ServiceClass):
            raise ResourcePolicyError("CPU shares must define every service class")
        if any(isinstance(v, bool) or not isinstance(v, int) or v < 0 for v in shares.values()):
            raise ResourcePolicyError("CPU shares must be non-negative integers")
        if sum(shares.values()) != 100:
            raise ResourcePolicyError("CPU shares must sum to 100")
        if (isinstance(self.frame_queue_limit, bool)
                or not isinstance(self.frame_queue_limit, int)
                or self.frame_queue_limit < 1):
            raise ResourcePolicyError("frame_queue_limit must be a positive integer")
        if (isinstance(self.asset_decode_budget_kib_per_tick, bool)
                or not isinstance(self.asset_decode_budget_kib_per_tick, int)
                or self.asset_decode_budget_kib_per_tick < 0):
            raise ResourcePolicyError("asset decode budget must be a non-negative integer")
        if not isinstance(self.presentation_mode, PresentationMode):
            raise ResourcePolicyError("presentation_mode must be a PresentationMode")
        if not isinstance(self.animation_enabled, bool) or not isinstance(self.optional_effects_enabled, bool):
            raise ResourcePolicyError("presentation feature switches must be bool")
        object.__setattr__(self, "cpu_share_pct", MappingProxyType(shares))


_BUDGETS = {
    PressureState.NORMAL: ResourceBudget(
        {ServiceClass.OS_CRITICAL: 36, ServiceClass.PRESENTATION_CONTROL: 15,
         ServiceClass.PRESENTATION_QUALITY: 9, ServiceClass.APP_INTERACTIVE: 30,
         ServiceClass.APP_BACKGROUND: 10},
        PresentationMode.FULL, 3, True, True, 4096),
    PressureState.CONSTRAINED: ResourceBudget(
        {ServiceClass.OS_CRITICAL: 45, ServiceClass.PRESENTATION_CONTROL: 18,
         ServiceClass.PRESENTATION_QUALITY: 7, ServiceClass.APP_INTERACTIVE: 25,
         ServiceClass.APP_BACKGROUND: 5},
        PresentationMode.REDUCED, 2, False, False, 1024),
    PressureState.OS_CRITICAL: ResourceBudget(
        {ServiceClass.OS_CRITICAL: 70, ServiceClass.PRESENTATION_CONTROL: 18,
         ServiceClass.PRESENTATION_QUALITY: 2, ServiceClass.APP_INTERACTIVE: 8,
         ServiceClass.APP_BACKGROUND: 2},
        PresentationMode.STATIC, 1, False, False, 128),
    PressureState.RECOVERY: ResourceBudget(
        {ServiceClass.OS_CRITICAL: 35, ServiceClass.PRESENTATION_CONTROL: 15,
         ServiceClass.PRESENTATION_QUALITY: 10, ServiceClass.APP_INTERACTIVE: 30,
         ServiceClass.APP_BACKGROUND: 10},
        PresentationMode.REDUCED, 2, False, False, 512),
}


@dataclass(frozen=True)
class PolicyDecision:
    state: PressureState
    budget: ResourceBudget
    reason: str
    changed: bool
    presentation_backend_healthy: bool


class ResourcePriorityArbiter:
    """Pure deterministic pressure state machine with escalation and hysteresis."""

    def __init__(self, *, thresholds: PressureThresholds | None = None) -> None:
        if thresholds is not None and not isinstance(thresholds, PressureThresholds):
            raise ResourcePolicyError("thresholds must be PressureThresholds")
        self.thresholds = thresholds or PressureThresholds()
        self._state = PressureState.NORMAL
        self._healthy_since: float | None = None
        self._last_now: float | None = None

    @property
    def state(self) -> PressureState:
        return self._state

    def _target(self, metrics: PressureMetrics) -> tuple[PressureState, str]:
        t = self.thresholds
        storage_critical = max(metrics.io, metrics.storage_bandwidth,
                               metrics.storage_iops, metrics.storage_queue,
                               metrics.storage_latency)
        if (metrics.memory >= t.critical_memory_enter
                or metrics.run_queue >= t.critical_run_queue_enter
                or storage_critical >= t.critical_io_enter):
            reasons = []
            if metrics.memory >= t.critical_memory_enter:
                reasons.append("memory critical")
            if metrics.run_queue >= t.critical_run_queue_enter:
                reasons.append("run queue critical")
            if storage_critical >= t.critical_io_enter:
                reasons.append("storage I/O critical")
            return PressureState.OS_CRITICAL, ", ".join(reasons)
        if (metrics.memory >= t.constrained_enter
                or metrics.run_queue >= t.constrained_enter
                or metrics.io >= t.constrained_enter
                or metrics.storage_bandwidth >= t.constrained_enter
                or metrics.storage_iops >= t.constrained_enter
                or metrics.storage_queue >= t.constrained_enter
                or metrics.storage_latency >= t.constrained_enter
                or metrics.memory_bandwidth >= t.constrained_enter
                or metrics.network_bandwidth >= t.constrained_enter
                or metrics.cpu_saturation >= t.constrained_enter
                or metrics.compositor_deadline_miss >= t.compositor_miss_enter):
            return PressureState.CONSTRAINED, "resource or compositor pressure"
        return PressureState.NORMAL, "pressure below entry thresholds"

    def _critical_pressure_cleared(self, metrics: PressureMetrics) -> bool:
        t = self.thresholds
        storage_pressure = max(metrics.io, metrics.storage_bandwidth,
                               metrics.storage_iops, metrics.storage_queue,
                               metrics.storage_latency)
        return (metrics.memory <= t.critical_memory_exit
                and metrics.run_queue <= t.critical_run_queue_exit
                and storage_pressure <= t.critical_io_exit)

    def _healthy_for_exit(self, metrics: PressureMetrics) -> bool:
        t = self.thresholds
        return (
            self._critical_pressure_cleared(metrics)
            and metrics.memory <= t.constrained_exit
            and metrics.run_queue <= t.constrained_exit
            and metrics.io <= t.constrained_exit
            and metrics.storage_bandwidth <= t.constrained_exit
            and metrics.storage_iops <= t.constrained_exit
            and metrics.storage_queue <= t.constrained_exit
            and metrics.storage_latency <= t.constrained_exit
            and metrics.memory_bandwidth <= t.constrained_exit
            and metrics.network_bandwidth <= t.constrained_exit
            and metrics.cpu_saturation <= t.constrained_exit
            and metrics.compositor_deadline_miss <= t.compositor_miss_exit
        )

    def evaluate(self, metrics: PressureMetrics, *, now: float) -> PolicyDecision:
        if not isinstance(metrics, PressureMetrics):
            raise ResourcePolicyError("metrics must be PressureMetrics")
        if (isinstance(now, bool) or not isinstance(now, (int, float))
                or not math.isfinite(now)):
            raise ResourcePolicyError("now must be a finite monotonic timestamp")
        if self._last_now is not None and now < self._last_now:
            raise ResourcePolicyError("now must be monotonic")
        previous = self._state
        target, reason = self._target(metrics)

        dwell = self.thresholds.recovery_dwell_seconds
        if target == PressureState.OS_CRITICAL:
            # Escalation is immediate; no hysteresis delays protection.
            self._state = PressureState.OS_CRITICAL
            self._healthy_since = None
        elif self._state == PressureState.OS_CRITICAL:
            # Do not drop directly from critical to constrained on one sample.
            if self._critical_pressure_cleared(metrics):
                if self._healthy_since is None:
                    self._healthy_since = float(now)
                if now - self._healthy_since >= dwell:
                    if target == PressureState.CONSTRAINED or not self._healthy_for_exit(metrics):
                        self._state = PressureState.CONSTRAINED
                        self._healthy_since = None
                        reason = "critical pressure cleared; constrained mode retained"
                    else:
                        self._state = PressureState.RECOVERY
                        self._healthy_since = float(now)
                        reason = "critical pressure cleared; gradual recovery"
                else:
                    reason = "critical pressure cleared; waiting for exit dwell"
            else:
                self._healthy_since = None
                reason = "critical pressure remains above exit thresholds"
        elif target == PressureState.CONSTRAINED:
            self._state = PressureState.CONSTRAINED
            self._healthy_since = None
        elif self._state == PressureState.CONSTRAINED:
            if self._healthy_for_exit(metrics):
                if self._healthy_since is None:
                    self._healthy_since = float(now)
                if now - self._healthy_since >= dwell:
                    self._state = PressureState.RECOVERY
                    self._healthy_since = float(now)
                    reason = "pressure cleared; gradual recovery"
                else:
                    reason = "pressure cleared; waiting for recovery dwell"
            else:
                self._healthy_since = None
                reason = "pressure remains above exit thresholds"
        elif self._state == PressureState.RECOVERY:
            if target != PressureState.NORMAL:
                self._state = target
                self._healthy_since = None
                reason = "pressure returned during recovery"
            elif self._healthy_since is None:
                self._healthy_since = float(now)
            elif now - self._healthy_since >= dwell:
                self._state = PressureState.NORMAL
                self._healthy_since = None
                reason = "recovery dwell complete"
            else:
                reason = "gradual recovery in progress"
        else:
            self._state = PressureState.NORMAL
            self._healthy_since = None

        self._last_now = float(now)
        budget = _BUDGETS[self._state]
        if not metrics.backend_healthy:
            budget = replace(budget, presentation_mode=PresentationMode.STATIC,
                             frame_queue_limit=1, animation_enabled=False,
                             optional_effects_enabled=False,
                             asset_decode_budget_kib_per_tick=0)
        return PolicyDecision(
            state=self._state,
            budget=budget,
            reason=reason,
            changed=self._state != previous,
            presentation_backend_healthy=metrics.backend_healthy,
        )


__all__ = [
    "ResourcePolicyError", "PressureState", "ServiceClass",
    "PresentationMode", "PressureMetrics", "PressureThresholds",
    "ResourceBudget", "PolicyDecision", "ResourcePriorityArbiter",
]
