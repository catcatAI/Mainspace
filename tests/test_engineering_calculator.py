import pytest

from examples.engineering_calculator.app import build_calculator


def test_engineering_formulas_execute_through_graph_handles():
    calc = build_calculator()
    assert calc.start() == {"status": "ready", "application": "engineering-calculator", "version": "1.0.0"}
    assert calc.calculate("mechanics.force", 12, 9.81) == pytest.approx(117.72)
    assert calc.calculate("mechanics.pressure", 117.72, 0.01) == pytest.approx(11772)
    assert calc.calculate("electrical.voltage", 2, 6) == pytest.approx(12)
    assert calc.calculate("electrical.power", 12, 2) == pytest.approx(24)
    assert calc.plan.declared_node(calc.nodes["mechanics.force"].node_id).name == "formula.force"
    assert calc.nodes["mechanics.force"].node_id not in calc.plan.node_index


def test_unit_conversion_and_dimension_guard():
    calc = build_calculator()
    assert calc.convert(2500, "mm", "m") == pytest.approx(2.5)
    assert calc.convert(1, "bar", "kPa") == pytest.approx(100)
    with pytest.raises(ValueError, match="incompatible"):
        calc.convert(1, "m", "kg")
    with pytest.raises(ValueError, match="positive"):
        calc.calculate("mechanics.pressure", 10, 0)


def test_unknown_formula_is_not_path_fallback():
    calc = build_calculator()
    with pytest.raises(ValueError, match="unknown formula"):
        calc.calculate("../../etc/passwd")


def test_calculation_record_pins_formula_provenance():
    calc = build_calculator()
    record = calc.calculate_record("mechanics.force", 12, 9.81)
    node = calc.nodes["mechanics.force"]
    assert record.result == pytest.approx(117.72)
    assert record.node_id == node.node_id
    assert record.node_version == "1.0.0"
    assert record.content_hash == node.content_hash
    assert record.plan_hash == calc.runtime.active_plan_hash
    assert record.inputs == (12, 9.81)


def test_cli_calculation_prints_graph_provenance(capsys):
    from examples.engineering_calculator.app import main
    assert main(["force", "12", "9.81"]) == 0
    output = capsys.readouterr().out
    assert "result=117.72 N" in output
    assert "formula=mechanics.force" in output
    assert "plan_hash=" in output


def test_calculator_formula_nodes_are_loaded_only_when_used():
    calc = build_calculator()
    force = calc.nodes["mechanics.force"]
    pressure = calc.nodes["mechanics.pressure"]
    units = calc.nodes["units.convert"]

    assert not calc.runtime.is_loaded(force.node_id)
    assert not calc.runtime.is_loaded(pressure.node_id)
    assert not calc.runtime.is_loaded(units.node_id)

    assert calc.calculate("mechanics.force", 2, 9.81) == pytest.approx(19.62)
    assert calc.runtime.is_loaded(force.node_id)
    assert not calc.runtime.is_loaded(pressure.node_id)
    assert not calc.runtime.is_loaded(units.node_id)
    assert calc.runtime.load_count(force.node_id) == 1

    calc.calculate("mechanics.force", 3, 9.81)
    assert calc.runtime.load_count(force.node_id) == 1

    calc.convert(1000, "mm", "m")
    assert calc.runtime.is_loaded(units.node_id)
    assert not calc.runtime.is_loaded(pressure.node_id)


def test_calculator_initial_plan_and_first_formula_expansion_are_minimal():
    calc = build_calculator()
    force = calc.nodes["mechanics.force"]
    pressure = calc.nodes["mechanics.pressure"]
    units = calc.nodes["units.convert"]
    assert len(calc.plan.ordered_node_ids) == 3
    assert force.node_id in calc.plan.deferred_dependencies
    assert pressure.node_id in calc.plan.deferred_dependencies
    initial_hash = calc.runtime.active_plan_hash

    calc.calculate("mechanics.force", 2, 9.81)
    assert force.node_id in calc.runtime._active_nodes
    assert units.node_id in calc.runtime._active_nodes
    assert pressure.node_id not in calc.runtime._active_nodes
    assert units.node_id not in calc.runtime._deferred_dependencies
    assert calc.runtime.active_plan_hash != initial_hash
    expanded_hash = calc.runtime.active_plan_hash

    calc.calculate("mechanics.force", 3, 9.81)
    assert calc.runtime.active_plan_hash == expanded_hash
