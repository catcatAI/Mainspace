"""A small application assembled and executed through a graph plan."""
from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import math
import tempfile
from pathlib import Path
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
    graph: ApplicationGraph | None
    plan: ExecutionPlan
    runtime: GraphRuntime
    nodes: dict[str, GraphNode]
    cas: CASStore
    _cas_owner: object | None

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
        try:
            self.runtime.close()
        finally:
            if self._cas_owner is not None:
                self._cas_owner.cleanup()
                self._cas_owner = None

    def __enter__(self) -> "EngineeringCalculator":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


@dataclass(frozen=True)
class CalculatorGraphBundle:
    graph: ApplicationGraph
    nodes: dict[str, GraphNode]
    artifacts: dict[str, tuple[bytes, object]]
    root_node_id: str
    entry_node_id: str
    artifact_digest: str


def build_calculator_graph(cas: CASStore, *, artifact_manifest: bytes | None = None) -> CalculatorGraphBundle:
    """Build the immutable calculator graph into a caller-owned persistent CAS."""
    graph = ApplicationGraph()
    if artifact_manifest is None:
        source_files = (
            ("examples/engineering_calculator/app.py", Path(__file__).read_bytes()),
            ("examples/engineering_calculator/modules.py", Path(modules.__file__).read_bytes()),
        )
        manifest = [
            {"path": name, "sha256": hashlib.sha256(data).hexdigest()}
            for name, data in source_files
        ]
        artifact_manifest = json.dumps(
            {"format": "mainspace.bundle-manifest/1", "files": manifest},
            ensure_ascii=True, sort_keys=True, separators=(",", ":"),
        ).encode("ascii")
    artifact_digest = cas.put_blob(artifact_manifest)
    if hashlib.sha256(artifact_manifest).hexdigest() != artifact_digest:
        raise ValueError("CAS returned an unexpected artifact manifest digest")

    def artifact_node(name: str, implementation):
        artifact = inspect.getsource(implementation).encode("utf-8")
        digest = cas.put_blob(artifact)
        node = graph.add_node(GraphNode.create(
            NodeKind.LIBRARY, name, "1.0.0", content_hash=digest, trust="trusted",
            metadata={"artifact_format": "python-source-reference", "lazy": "true"},
        ))
        return node, artifact

    app = graph.add_node(GraphNode.create(
        NodeKind.APPLICATION, "engineering-calculator", "1.0.0",
        content_hash=artifact_digest, trust="manifest",
        metadata={
            "entry": "calculator.entry",
            "description": "Graph-native engineering calculator",
            "artifact_digest": artifact_digest,
        },
    ))
    entry = graph.add_node(GraphNode.create(
        NodeKind.EXECUTABLE, "calculator.entry", "1.0.0", trust="trusted",
        metadata={"interface": "engineering-calculator/entry-v1"},
    ))
    core = graph.add_node(GraphNode.create(
        NodeKind.RUNTIME, "calculator.core", "1.0.0", trust="trusted"
    ))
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
    for formula_node in (force, pressure, voltage, power, gas, molarity):
        graph.connect(app, formula_node, Relation.LOADS, constraint="1.0.0")
        graph.connect(formula_node, units, Relation.USES)

    nodes = {
        "application.entry": entry,
        "units.convert": units,
        "mechanics.force": force,
        "mechanics.pressure": pressure,
        "electrical.voltage": voltage,
        "electrical.power": power,
        "chemistry.ideal_gas": gas,
        "chemistry.molarity": molarity,
    }
    artifacts = {
        units.node_id: (units_blob, modules.convert),
        force.node_id: (force_blob, modules.force),
        pressure.node_id: (pressure_blob, modules.pressure),
        voltage.node_id: (voltage_blob, modules.ohms_voltage),
        power.node_id: (power_blob, modules.electrical_power),
        gas.node_id: (gas_blob, modules.ideal_gas_pressure),
        molarity.node_id: (molarity_blob, modules.molarity),
    }
    return CalculatorGraphBundle(
        graph=graph, nodes=nodes, artifacts=artifacts,
        root_node_id=app.node_id, entry_node_id=entry.node_id,
        artifact_digest=artifact_digest,
    )


def _create_calculator_runtime(plan: ExecutionPlan, cas: CASStore,
                               bundle: CalculatorGraphBundle) -> GraphRuntime:
    runtime = GraphRuntime(plan)
    try:
        entry = bundle.nodes["application.entry"]
        runtime.bind(
            entry.node_id,
            lambda: {"status": "ready", "application": "engineering-calculator", "version": "1.0.0"},
        )
        for node_id, (expected_blob, implementation) in bundle.artifacts.items():
            def factory(payload: bytes, *, expected=expected_blob, fn=implementation):
                if payload != expected:
                    raise ValueError("artifact descriptor does not match registered implementation")
                return fn
            runtime.bind_lazy(node_id, cas, factory)
        return runtime
    except BaseException:
        runtime.close()
        raise


def create_registered_calculator(context, catalog, plan, cas: CASStore,
                                  bundle: CalculatorGraphBundle) -> EngineeringCalculator:
    """Create one app instance from the exact Registry-resolved plan."""
    if plan.root_id != bundle.root_node_id:
        raise ValueError("Registry plan root does not match the calculator bundle")
    if bundle.entry_node_id not in plan.node_index:
        raise ValueError("calculator entry node is not active in the resolved plan")
    if dict(plan.node(bundle.entry_node_id).metadata).get("interface") != "engineering-calculator/entry-v1":
        raise ValueError("calculator entry interface mismatch")
    runtime = _create_calculator_runtime(plan, cas, bundle)
    return EngineeringCalculator(
        graph=None, plan=plan, runtime=runtime, nodes=bundle.nodes,
        cas=cas, _cas_owner=None,
    )


def calculator_dispatcher(application: EngineeringCalculator, operation: str, payload: dict):
    if not isinstance(payload, dict):
        raise ValueError("calculator operation payload must be an object")
    if operation == "start":
        if payload:
            raise ValueError("start payload must be empty")
        return application.start()
    if operation != "calculate" or set(payload) != {"formula", "args"}:
        raise ValueError("unsupported calculator operation or fields")

    formula = payload["formula"]
    args = payload["args"]
    if not isinstance(formula, str) or len(formula) > 64:
        raise ValueError("formula identifier is invalid or too long")
    expected_counts = {
        "mechanics.force": 2,
        "mechanics.pressure": 2,
        "electrical.voltage": 2,
        "electrical.power": 2,
        "chemistry.ideal_gas": 3,
        "chemistry.molarity": 2,
        "units.convert": 3,
    }
    if formula not in expected_counts or not isinstance(args, list):
        raise ValueError("formula is not in the calculator operation allowlist")
    if len(args) != expected_counts[formula]:
        raise ValueError("calculator argument count does not match formula")
    if formula == "units.convert":
        value, source, target = args
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ValueError("unit conversion value must be finite")
        if (not isinstance(source, str) or not isinstance(target, str)
                or not source or not target or len(source) > 32 or len(target) > 32):
            raise ValueError("unit names must be non-empty strings up to 32 characters")
    else:
        if any(isinstance(value, bool) or not isinstance(value, (int, float))
               or not math.isfinite(float(value)) for value in args):
            raise ValueError("formula inputs must be finite numbers")

    record = application.calculate_record(formula, *args)
    if not math.isfinite(record.result):
        raise ValueError("calculator result is not finite")
    return {
        "formula": record.formula,
        "node_id": record.node_id,
        "node_version": record.node_version,
        "content_hash": record.content_hash,
        "plan_hash": record.plan_hash,
        "inputs": list(record.inputs),
        "result": record.result,
    }


def build_calculator() -> EngineeringCalculator:
    # CLI/example mode owns a disposable CAS. Registered Demo apps use a shared
    # persistent CAS and never call this function.
    cas_owner = tempfile.TemporaryDirectory(prefix="mainspace-engineering-cas-")
    try:
        cas = CASStore(cas_owner.name)
        bundle = build_calculator_graph(cas)
        plan = bundle.graph.resolve(bundle.root_node_id)
        runtime = _create_calculator_runtime(plan, cas, bundle)
        return EngineeringCalculator(
            graph=bundle.graph, plan=plan, runtime=runtime,
            nodes=bundle.nodes, cas=cas, _cas_owner=cas_owner,
        )
    except BaseException:
        cas_owner.cleanup()
        raise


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
