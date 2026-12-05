import pytest

from runtime.resource_budget import (
    InfeasibleResourceBudget,
    ResourceBudgetArbiter,
    ResourceBudgetError,
    ResourceCapacity,
    ResourceDemand,
    ResourceDimension as D,
    ResourceOwner as O,
)


def test_shared_disk_reserves_bandwidth_for_os_and_presentation():
    plan = ResourceBudgetArbiter().allocate(
        (ResourceCapacity(D.STORAGE_BANDWIDTH, "disk0", 1000),),
        (
            ResourceDemand(O.OS_CRITICAL, "os-journal", D.STORAGE_BANDWIDTH, "disk0", 150, 300),
            ResourceDemand(O.PRESENTATION_CONTROL, "desktop-state", D.STORAGE_BANDWIDTH, "disk0", 100, 150),
            ResourceDemand(O.APP_INTERACTIVE, "editor-cache", D.STORAGE_BANDWIDTH, "disk0", 0, 900),
            ResourceDemand(O.APP_BACKGROUND, "indexer", D.STORAGE_BANDWIDTH, "disk0", 0, 700),
        ),
    )
    assert plan.allocation_for("os-journal", D.STORAGE_BANDWIDTH, "disk0").allocated >= 150
    assert plan.allocation_for("desktop-state", D.STORAGE_BANDWIDTH, "disk0").allocated >= 100
    assert plan.allocation_for("indexer", D.STORAGE_BANDWIDTH, "disk0").allocated == 0
    assert plan.used(D.STORAGE_BANDWIDTH, "disk0") <= 1000


def test_storage_iops_and_queue_slots_are_independent_contention_domains():
    plan = ResourceBudgetArbiter().allocate(
        (
            ResourceCapacity(D.STORAGE_BANDWIDTH, "disk0", 1000),
            ResourceCapacity(D.STORAGE_IOPS, "disk0", 5000),
            ResourceCapacity(D.STORAGE_QUEUE_SLOTS, "disk0", 32),
        ),
        (
            ResourceDemand(O.OS_CRITICAL, "os", D.STORAGE_BANDWIDTH, "disk0", 100, 200),
            ResourceDemand(O.APP_INTERACTIVE, "app", D.STORAGE_BANDWIDTH, "disk0", 0, 900),
            ResourceDemand(O.OS_CRITICAL, "os", D.STORAGE_IOPS, "disk0", 500, 1000),
            ResourceDemand(O.APP_INTERACTIVE, "app", D.STORAGE_IOPS, "disk0", 0, 5000),
            ResourceDemand(O.OS_CRITICAL, "os", D.STORAGE_QUEUE_SLOTS, "disk0", 4, 8),
            ResourceDemand(O.APP_BACKGROUND, "backup", D.STORAGE_QUEUE_SLOTS, "disk0", 0, 32),
        ),
    )
    assert plan.allocation_for("os", D.STORAGE_IOPS, "disk0").allocated >= 500
    assert plan.allocation_for("os", D.STORAGE_QUEUE_SLOTS, "disk0").allocated >= 4
    assert plan.used(D.STORAGE_QUEUE_SLOTS, "disk0") <= 32


def test_memory_bandwidth_and_network_are_separately_budgeted():
    plan = ResourceBudgetArbiter().allocate(
        (
            ResourceCapacity(D.MEMORY_BANDWIDTH, "memory-controller0", 10000),
            ResourceCapacity(D.NETWORK_BANDWIDTH, "nic0", 2000),
        ),
        (
            ResourceDemand(O.OS_CRITICAL, "kernel", D.MEMORY_BANDWIDTH, "memory-controller0", 2000, 5000),
            ResourceDemand(O.APP_INTERACTIVE, "ai", D.MEMORY_BANDWIDTH, "memory-controller0", 0, 10000),
            ResourceDemand(O.OS_CRITICAL, "control-plane", D.NETWORK_BANDWIDTH, "nic0", 200, 500),
            ResourceDemand(O.APP_BACKGROUND, "sync", D.NETWORK_BANDWIDTH, "nic0", 0, 2000),
        ),
    )
    assert plan.allocation_for("kernel", D.MEMORY_BANDWIDTH, "memory-controller0").allocated >= 2000
    assert plan.allocation_for("control-plane", D.NETWORK_BANDWIDTH, "nic0").allocated >= 200
    assert plan.used(D.MEMORY_BANDWIDTH, "memory-controller0") <= 10000
    assert plan.used(D.NETWORK_BANDWIDTH, "nic0") <= 2000


def test_application_cannot_take_more_than_remaining_after_reservations():
    plan = ResourceBudgetArbiter().allocate(
        (ResourceCapacity(D.STORAGE_BANDWIDTH, "shared", 100),),
        (
            ResourceDemand(O.OS_CRITICAL, "os", D.STORAGE_BANDWIDTH, "shared", 40, 40),
            ResourceDemand(O.PRESENTATION_CONTROL, "ui", D.STORAGE_BANDWIDTH, "shared", 30, 30),
            ResourceDemand(O.APP_INTERACTIVE, "app", D.STORAGE_BANDWIDTH, "shared", 0, 100),
        ),
    )
    app = plan.allocation_for("app", D.STORAGE_BANDWIDTH, "shared")
    assert app.allocated == 30
    assert app.throttled is True


def test_infeasible_os_and_presentation_minimums_fail_closed():
    with pytest.raises(InfeasibleResourceBudget):
        ResourceBudgetArbiter().allocate(
            (ResourceCapacity(D.STORAGE_BANDWIDTH, "disk0", 100),),
            (
                ResourceDemand(O.OS_CRITICAL, "os", D.STORAGE_BANDWIDTH, "disk0", 80, 100),
                ResourceDemand(O.PRESENTATION_CONTROL, "ui", D.STORAGE_BANDWIDTH, "disk0", 40, 50),
            ),
        )


def test_unknown_domain_and_duplicate_capacity_are_rejected():
    arbiter = ResourceBudgetArbiter()
    with pytest.raises(ResourceBudgetError, match="unknown"):
        arbiter.allocate(
            (ResourceCapacity(D.STORAGE_BANDWIDTH, "disk0", 100),),
            (ResourceDemand(O.OS_CRITICAL, "os", D.STORAGE_BANDWIDTH, "disk1", 1, 2),),
        )
    with pytest.raises(ResourceBudgetError, match="duplicate"):
        arbiter.allocate(
            (
                ResourceCapacity(D.STORAGE_BANDWIDTH, "disk0", 100),
                ResourceCapacity(D.STORAGE_BANDWIDTH, "disk0", 200),
            ), (),
        )


def test_minimum_and_desired_are_validated():
    with pytest.raises(ResourceBudgetError):
        ResourceDemand(O.APP_INTERACTIVE, "app", D.STORAGE_BANDWIDTH, "disk0", 5, 4)


def test_equal_priority_consumers_share_surplus_without_identifier_bias():
    plan = ResourceBudgetArbiter().allocate(
        (ResourceCapacity(D.STORAGE_BANDWIDTH, "disk0", 100),),
        (
            ResourceDemand(O.OS_CRITICAL, "os", D.STORAGE_BANDWIDTH, "disk0", 20, 20),
            ResourceDemand(O.APP_INTERACTIVE, "app-a", D.STORAGE_BANDWIDTH, "disk0", 0, 100),
            ResourceDemand(O.APP_INTERACTIVE, "app-z", D.STORAGE_BANDWIDTH, "disk0", 0, 100),
        ),
    )
    a = plan.allocation_for("app-a", D.STORAGE_BANDWIDTH, "disk0").allocated
    z = plan.allocation_for("app-z", D.STORAGE_BANDWIDTH, "disk0").allocated
    assert a == z == 40
