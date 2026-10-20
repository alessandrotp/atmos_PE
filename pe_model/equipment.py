"""Equipment classes.

Each piece of equipment computes its own utility consumption from the mass
balance. Equipment never sees prices or emission factors.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field, fields
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .process import MassBalance

R_KJ_PER_KMOL_K = 8.314
CP_WATER_KJ_PER_KG_K = 4.186
WATER_DENSITY_KG_PER_M3 = 1000.0


def cooling_water_m3_per_h(duty_mj_per_h: float, delta_t_k: float) -> float:
    """Cooling water needed to absorb a heat duty: m = Q / (cp * dT)."""
    kg_per_h = duty_mj_per_h * 1000.0 / (CP_WATER_KJ_PER_KG_K * delta_t_k)
    return kg_per_h / WATER_DENSITY_KG_PER_M3


@dataclass(kw_only=True)
class Equipment(ABC):
    name: str
    maintenance_cost_per_year: float = 0.0
    # parameter name -> (unit, source), as read from the database
    meta: dict = field(default_factory=dict, repr=False, compare=False)

    @abstractmethod
    def utilities(self, mb: MassBalance) -> dict[str, float]:
        """Utility consumption per hour, e.g. {"electricity": kWh/h}."""

    def fixed_cost(self) -> float:
        return self.maintenance_cost_per_year

    def describe(self) -> list[tuple[str, object, str, str]]:
        """(parameter, value, unit, source) for every parameter."""
        rows = []
        for f in fields(self):
            if f.name in ("name", "meta"):
                continue
            unit, source = self.meta.get(f.name, ("", ""))
            rows.append((f.name, getattr(self, f.name), unit, source))
        return rows


@dataclass(kw_only=True)
class Reactor(Equipment):
    reactor_type: str
    mode: str
    phase: str
    temperature_C: float
    pressure_bar: float
    residence_time_h: float
    catalyst: str
    catalyst_kg_per_t: float
    dH_reaction_MJ_per_kg: float

    def utilities(self, mb: MassBalance) -> dict[str, float]:
        # The reactor's own inputs (monomer, catalyst) are in the mass balance;
        # its heat is removed by the HeatRemoval equipment.
        return {}


@dataclass(kw_only=True)
class HeatRemoval(Equipment):
    method: str
    cw_T_in_C: float
    cw_T_out_C: float

    def utilities(self, mb: MassBalance) -> dict[str, float]:
        # Assumption: all heat of reaction ends up in cooling water.
        delta_t = self.cw_T_out_C - self.cw_T_in_C
        return {"cooling_water": cooling_water_m3_per_h(mb.reaction_heat_MJ_h, delta_t)}


@dataclass(kw_only=True)
class Compressor(Equipment):
    method: str                      # "isentropic" or "specific"
    throughput_t_per_t_feed: float   # gas compressed per t of monomer feed
    eta_motor: float
    cooler_cw_dT_K: float
    # isentropic method
    suction_bar: float = 0.0
    discharge_bar: float = 0.0       # set from the reactor pressure
    inlet_T_C: float = 0.0
    k_cp_cv: float = 0.0
    molar_mass_kg_kmol: float = 0.0
    stages: float = 1
    eta_isentropic: float = 0.0
    # specific method
    specific_kwh_per_t_gas: float = 0.0

    def isentropic_work_kj_per_kg(self) -> float:
        """Ideal-gas isentropic work, equal pressure ratio per stage,
        intercooling back to inlet temperature."""
        n = int(self.stages)
        k = self.k_cp_cv
        t_in = self.inlet_T_C + 273.15
        ratio_per_stage = (self.discharge_bar / self.suction_bar) ** (1.0 / n)
        return (n * k / (k - 1.0) * R_KJ_PER_KMOL_K * t_in / self.molar_mass_kg_kmol
                * (ratio_per_stage ** ((k - 1.0) / k) - 1.0))

    def utilities(self, mb: MassBalance) -> dict[str, float]:
        gas_t_h = mb.monomer_feed_t_h * self.throughput_t_per_t_feed
        if self.method == "isentropic":
            shaft_kw = gas_t_h * 1000.0 / 3600.0 * self.isentropic_work_kj_per_kg() / self.eta_isentropic
            electricity = shaft_kw / self.eta_motor
        elif self.method == "specific":
            electricity = gas_t_h * self.specific_kwh_per_t_gas
            shaft_kw = electricity * self.eta_motor
        else:
            raise ValueError(f"{self.name}: unknown compressor method '{self.method}'")
        # Shaft work ends up as heat in the intercoolers / aftercooler.
        cw = cooling_water_m3_per_h(shaft_kw * 3.6, self.cooler_cw_dT_K)
        return {"electricity": electricity, "cooling_water": cw}


@dataclass(kw_only=True)
class Extruder(Equipment):
    sec_kwh_per_t: float     # specific energy at the shaft
    motor_efficiency: float
    melt_T_C: float

    def utilities(self, mb: MassBalance) -> dict[str, float]:
        return {"electricity": mb.product_t_h * self.sec_kwh_per_t / self.motor_efficiency}


EQUIPMENT_TYPES: dict[str, type[Equipment]] = {
    "reactor": Reactor,
    "heat_removal": HeatRemoval,
    "compressor": Compressor,
    "extruder": Extruder,
}


def _parse(value: str) -> object:
    try:
        return float(value)
    except ValueError:
        return value


def build_equipment(rows: list[dict]) -> tuple[Equipment, ...]:
    """Build equipment objects from long-format rows
    (equipment, type, parameter, value, unit, source)."""
    grouped: dict[str, dict] = {}
    for r in rows:
        g = grouped.setdefault(r["equipment"], {"type": r["type"], "params": {}, "meta": {}})
        g["params"][r["parameter"]] = _parse(r["value"])
        g["meta"][r["parameter"]] = (r["unit"], r["source"])

    reactors = [g for g in grouped.values() if g["type"] == "reactor"]
    if len(reactors) != 1:
        raise ValueError(f"Expected exactly one reactor, found {len(reactors)}")
    reactor_pressure = reactors[0]["params"]["pressure_bar"]

    items = []
    for name, g in grouped.items():
        cls = EQUIPMENT_TYPES[g["type"]]
        if cls is Compressor and g["params"].get("method") == "isentropic":
            g["params"]["discharge_bar"] = reactor_pressure
            g["meta"]["discharge_bar"] = ("bar", "Set equal to reactor pressure")
        items.append(cls(name=name, meta=g["meta"], **g["params"]))
    return tuple(items)
