"""Pure engineering functions used as independently addressable graph nodes."""
from __future__ import annotations

def force(mass_kg: float, acceleration_m_s2: float) -> float:
    return mass_kg * acceleration_m_s2

def pressure(force_n: float, area_m2: float) -> float:
    if area_m2 <= 0:
        raise ValueError("area must be positive")
    return force_n / area_m2

def ohms_voltage(current_a: float, resistance_ohm: float) -> float:
    return current_a * resistance_ohm

def electrical_power(voltage_v: float, current_a: float) -> float:
    return voltage_v * current_a

def convert(value: float, source: str, target: str) -> float:
    """Convert within a physical dimension using SI base-unit factors."""
    units = {
        "m": ("length", 1.0), "mm": ("length", 1e-3), "cm": ("length", 1e-2),
        "km": ("length", 1e3), "in": ("length", 0.0254), "ft": ("length", 0.3048),
        "m2": ("area", 1.0), "cm2": ("area", 1e-4), "mm2": ("area", 1e-6),
        "kg": ("mass", 1.0), "g": ("mass", 1e-3),
        "N": ("force", 1.0), "kN": ("force", 1e3),
        "Pa": ("pressure", 1.0), "kPa": ("pressure", 1e3), "MPa": ("pressure", 1e6),
        "bar": ("pressure", 1e5),
        "J": ("energy", 1.0), "kJ": ("energy", 1e3),
        "W": ("power", 1.0), "kW": ("power", 1e3),
        "V": ("voltage", 1.0), "mV": ("voltage", 1e-3),
        "A": ("current", 1.0), "mA": ("current", 1e-3),
        "ohm": ("resistance", 1.0), "kohm": ("resistance", 1e3),
    }
    if source not in units or target not in units:
        raise ValueError(f"unknown unit: {source if source not in units else target}")
    source_dim, source_factor = units[source]
    target_dim, target_factor = units[target]
    if source_dim != target_dim:
        raise ValueError(f"incompatible units: {source} and {target}")
    return value * source_factor / target_factor

def safe_sqrt(value: float) -> float:
    if value < 0:
        raise ValueError("sqrt domain must be non-negative")
    return value ** 0.5


def ideal_gas_pressure(amount_mol: float, temperature_k: float, volume_m3: float) -> float:
    """Ideal gas law: P = nRT/V, pressure in pascals."""
    if amount_mol < 0 or temperature_k <= 0 or volume_m3 <= 0:
        raise ValueError("amount must be non-negative; temperature and volume must be positive")
    gas_constant = 8.31446261815324
    return amount_mol * gas_constant * temperature_k / volume_m3


def molarity(amount_mol: float, volume_l: float) -> float:
    """Molar concentration: c = n/V, in mol/L."""
    if amount_mol < 0 or volume_l <= 0:
        raise ValueError("amount must be non-negative and volume must be positive")
    return amount_mol / volume_l
