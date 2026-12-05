"""A small application assembled and executed through a graph plan."""
from __future__ import annotations

import argparse
import inspect
import tempfile
from dataclasses import dataclass

from runtime.cas import CASStore
from runtime.graph import ApplicationGraph, ExecutionPlan, GraphNode, GraphRuntime, NodeKind, Relation
from . import modules


@dataclass(frozen=True)
class CalculationRecord:
    formula: str
    node_id: str
    node_version: str
    content_hash: str
    plan_hash: str
    inputs: tuple[object, ...]
    result: float


@dataclass
class EngineeringCalculator:
    graph: ApplicationGraph
    plan: ExecutionPlan
    runtime: GraphRuntime
    nodes: dict[str, GraphNode]
    cas: CASStore
    _cas_owner: object

    def start(self) -> dict[str, str]:
        return self.runtime.call(self.runtime.handle(self.nodes["application.entry"].node_id))

    def calculate_record(self, formula: str, *args: object) -> CalculationRecord:
        node = self.nodes.get(formula)
        if node is None:
            raise ValueError(f"unknown formula: {formula}")
        result = self.runtime.call(self.runtime.handle(node.node_id), *args)
        if not isinstance(result, (int, float)):
            raise TypeError("engineering formula must return a numeric result")
        return CalculationRecord(
            formula=formula, node_id=node.node_id, node_version=node.version,
            content_hash=node.content_hash, plan_hash=self.runtime.active_plan_hash,
            inputs=tuple(args), result=float(result),
        )

    def calculate(self, formula: str, *args: object) -> float:
        return self.calculate_record(formula, *args).result

    def convert(self, value: float, source: str, target: str) -> float:
        return self.calculate("units.convert", value, source, target)

    def close(self) -> None:
        self.runtime.close()
        self._cas_owner.cleanup()

    def __enter__(self) -> "EngineeringCalculator":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


def build_calculator() -> EngineeringCalculator:
    # A disposable software-only CAS workspace; no project or system files touched.
    cas_owner = tempfile.TemporaryDirectory(prefix="mainspace-engineering-cas-")
    cas = CASStore(cas_owner.name)

    def artifact_node(name: str, implementation):
        artifact = inspect.getsource(implementation).encode("utf-8")
        digest = cas.put_blob(artifact)
        node = graph.add_node(GraphNode.create(
            NodeKind.LIBRARY, name, "1.0.0", content_hash=digest, trust="trusted",
            metadata={"artifact_format": "python-source-reference", "lazy": "true"},
        ))
        return node, artifact

    graph = ApplicationGraph()
    app = graph.add_node(GraphNode.create(
        NodeKind.APPLICATION, "engineering-calculator", "1.0.0", trust="manifest",
        metadata={"entry": "calculator.entry", "description": "Graph-native engineering calculator"},
    ))
    entry = graph.add_node(GraphNode.create(
        NodeKind.EXECUTABLE, "calculator.entry", "1.0.0", trust="trusted",
        metadata={"interface": "engineering-calculator/entry-v1"},
    ))
    core = graph.add_node(GraphNode.create(NodeKind.RUNTIME, "calculator.core", "1.0.0", trust="trusted"))
    units, units_blob = artifact_node("units.si", modules.convert)
    force, force_blob = artifact_node("formula.force", modules.force)
    pressure, pressure_blob = artifact_node("formula.pressure", modules.pressure)
    voltage, voltage_blob = artifact_node("formula.ohms-law", modules.ohms_voltage)
    power, power_blob = artifact_node("formula.electrical-power", modules.electrical_power)
    gas, gas_blob = artifact_node("formula.ideal-gas", modules.ideal_gas_pressure)
    molarity, molarity_blob = artifact_node("formula.molarity", modules.molarity)

    graph.connect(app, entry, Relation.REQUIRES, constraint="1.0.0")
    graph.connect(app, core, Relation.REQUIRES, constraint="1.0.0")
    graph.connect(app, units, Relation.LOADS, constraint="1.0.0")
    graph.connect(app, force, Relation.LOADS, constraint="1.0.0")
    graph.connect(app, pressure, Relation.LOADS, constraint="1.0.0")
    graph.connect(app, voltage, Relation.LOADS, constraint="1.0.0")
    graph.connect(app, power, Relation.LOADS, constraint="1.0.0")
    graph.connect(app, gas, Relation.LOADS, constraint="1.0.0")
    graph.connect(app, molarity, Relation.LOADS, constraint="1.0.0")
    for formula_node in (force, pressure, voltage, power, gas, molarity):
        graph.connect(formula_node, units, Relation.USES)

    plan = graph.resolve(app.node_id)
    runtime = GraphRuntime(plan)
    runtime.bind(entry.node_id, lambda: {"status": "ready", "application": app.name, "version": app.version})
    implementations = {
        units.node_id: (units_blob, modules.convert),
        force.node_id: (force_blob, modules.force),
        pressure.node_id: (pressure_blob, modules.pressure),
        voltage.node_id: (voltage_blob, modules.ohms_voltage),
        power.node_id: (power_blob, modules.electrical_power),
        gas.node_id: (gas_blob, modules.ideal_gas_pressure),
        molarity.node_id: (molarity_blob, modules.molarity),
    }
    for node_id, (expected_blob, implementation) in implementations.items():
        def factory(payload: bytes, *, expected=expected_blob, fn=implementation):
            if payload != expected:
                raise ValueError("artifact descriptor does not match registered implementation")
            return fn
        runtime.bind_lazy(node_id, cas, factory)
    return EngineeringCalculator(
        graph=graph, plan=plan, runtime=runtime,
        nodes={"application.entry": entry, "units.convert": units, "mechanics.force": force,
               "mechanics.pressure": pressure, "electrical.voltage": voltage,
               "electrical.power": power, "chemistry.ideal_gas": gas,
               "chemistry.molarity": molarity}, cas=cas, _cas_owner=cas_owner,
    )


def demo() -> list[str]:
    calc = build_calculator()
    return [
        f"plan={calc.plan.plan_hash[:16]} nodes={len(calc.plan.ordered_node_ids)} start={calc.start()['status']}",
        f"force(12 kg, 9.81 m/s^2) = {calc.calculate('mechanics.force', 12, 9.81):.2f} N",
        f"pressure(117.72 N, 0.01 m^2) = {calc.calculate('mechanics.pressure', 117.72, 0.01):.2f} Pa",
        f"12 V × 2 A = {calc.calculate('electrical.power', 12, 2):.2f} W",
        f"2500 mm = {calc.convert(2500, 'mm', 'm'):.3f} m",
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Graph-native engineering calculator")
    sub = parser.add_subparsers(dest="command")
    p_force = sub.add_parser("force", help="F = m × a")
    p_force.add_argument("mass_kg", type=float)
    p_force.add_argument("acceleration_m_s2", type=float)
    p_pressure = sub.add_parser("pressure", help="p = F / A")
    p_pressure.add_argument("force_n", type=float)
    p_pressure.add_argument("area_m2", type=float)
    p_voltage = sub.add_parser("voltage", help="V = I × R")
    p_voltage.add_argument("current_a", type=float)
    p_voltage.add_argument("resistance_ohm", type=float)
    p_power = sub.add_parser("power", help="P = V × I")
    p_power.add_argument("voltage_v", type=float)
    p_power.add_argument("current_a", type=float)
    p_gas = sub.add_parser("gas-law", help="P = nRT / V (Pa)")
    p_gas.add_argument("amount_mol", type=float)
    p_gas.add_argument("temperature_k", type=float)
    p_gas.add_argument("volume_m3", type=float)
    p_molarity = sub.add_parser("molarity", help="c = n / V (mol/L)")
    p_molarity.add_argument("amount_mol", type=float)
    p_molarity.add_argument("volume_l", type=float)
    p_convert = sub.add_parser("convert", help="dimension-checked unit conversion")
    p_convert.add_argument("value", type=float)
    p_convert.add_argument("source")
    p_convert.add_argument("target")
    args = parser.parse_args(argv)
    if args.command is None:
        print("\n".join(demo()))
        return 0

    calc = build_calculator()
    calls = {
        "force": lambda: ("mechanics.force", (args.mass_kg, args.acceleration_m_s2), "N"),
        "pressure": lambda: ("mechanics.pressure", (args.force_n, args.area_m2), "Pa"),
        "voltage": lambda: ("electrical.voltage", (args.current_a, args.resistance_ohm), "V"),
        "power": lambda: ("electrical.power", (args.voltage_v, args.current_a), "W"),
        "gas-law": lambda: ("chemistry.ideal_gas", (args.amount_mol, args.temperature_k, args.volume_m3), "Pa"),
        "molarity": lambda: ("chemistry.molarity", (args.amount_mol, args.volume_l), "mol/L"),
    }
    if args.command == "convert":
        record = calc.calculate_record("units.convert", args.value, args.source, args.target)
        unit = args.target
    else:
        formula, inputs, unit = calls[args.command]()
        record = calc.calculate_record(formula, *inputs)
    print(f"result={record.result:.12g} {unit}")
    print(f"formula={record.formula} node={record.node_id} version={record.node_version}")
    print(f"content_hash={record.content_hash} plan_hash={record.plan_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
