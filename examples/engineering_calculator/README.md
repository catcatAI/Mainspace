# Graph-Native Engineering Calculator

A software-only reference application for the first graph-native runtime slice.

Run the demo from the repository root:

    python3 -m examples.engineering_calculator.app

Run a calculation:

    python3 -m examples.engineering_calculator.app force 12 9.81
    python3 -m examples.engineering_calculator.app pressure 117.72 0.01
    python3 -m examples.engineering_calculator.app voltage 2 6
    python3 -m examples.engineering_calculator.app power 12 2
    python3 -m examples.engineering_calculator.app convert 2500 mm m

The application graph has one application root, a runtime node, an SI unit
library, and separately addressable formula nodes. Dependencies are resolved
once into a version-pinned execution plan. Formula calls then use node handles;
no directory traversal or path-based module lookup occurs in the calculator's
execution path.

Included checks: force (F=ma), pressure (p=F/A), Ohm's law (V=IR), electrical
power (P=VI), and dimension-checked unit conversion. This is an architectural
prototype, not a certified engineering design tool. It does not yet implement
uncertainty propagation, material limits, standards tables, or dimensional
algebra for arbitrary expressions.
