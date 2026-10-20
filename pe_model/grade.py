"""Domain objects: a PE grade, its product properties and its technology."""
from __future__ import annotations

from dataclasses import dataclass, fields

from .equipment import Equipment, Reactor, build_equipment

LOSS_DESTINATIONS = {"flare", "fuel_gas", "sold", "incinerated"}


def _describe(obj, skip=()) -> list[tuple[str, object]]:
    return [(f.name, getattr(obj, f.name)) for f in fields(obj) if f.name not in skip]


@dataclass(frozen=True)
class ProductProperties:
    family: str
    density_g_cm3: float
    melt_index_g_10min: float
    comonomer: str            # "none" for homopolymers
    comonomer_wt_frac: float
    additive_wt_frac: float

    def describe(self) -> list[tuple[str, object]]:
        return _describe(self)


@dataclass(frozen=True)
class LossStream:
    name: str
    fraction: float           # fraction of the unconverted monomer
    destination: str

    def __post_init__(self):
        if self.destination not in LOSS_DESTINATIONS:
            raise ValueError(f"Loss '{self.name}': unknown destination '{self.destination}'")

    def describe(self) -> list[tuple[str, object]]:
        return _describe(self)


@dataclass(frozen=True)
class Technology:
    name: str
    operating_days_per_year: float
    global_conversion: float  # prime PE / monomer feed
    labour_cost_per_year: float
    steam_supply: str         # "purchased" or "site_boiler"
    steam_t_per_t: float      # degassing / recovery, per t PE
    nitrogen_nm3_per_t: float
    flare_efficiency: float
    losses: tuple[LossStream, ...]
    equipment: tuple[Equipment, ...]

    def __post_init__(self):
        if not 0.0 < self.global_conversion <= 1.0:
            raise ValueError(f"{self.name}: global_conversion must be in (0, 1]")
        total = sum(loss.fraction for loss in self.losses)
        if self.global_conversion < 1.0 and abs(total - 1.0) > 1e-6:
            raise ValueError(f"{self.name}: loss fractions sum to {total}, expected 1")

    @property
    def reactor(self) -> Reactor:
        return next(e for e in self.equipment if isinstance(e, Reactor))

    @property
    def hours_per_year(self) -> float:
        return self.operating_days_per_year * 24.0

    def describe(self) -> list[tuple[str, object]]:
        return _describe(self, skip=("losses", "equipment"))


@dataclass(frozen=True)
class Grade:
    name: str
    product: ProductProperties
    technology: Technology

    @classmethod
    def from_row(cls, row: dict, equipment_rows: list[dict], loss_rows: list[dict]) -> Grade:
        """Alternative constructor: build a Grade from database records."""
        product = ProductProperties(
            family=row["family"],
            density_g_cm3=float(row["density_g_cm3"]),
            melt_index_g_10min=float(row["melt_index_g_10min"]),
            comonomer=row["comonomer"],
            comonomer_wt_frac=float(row["comonomer_wt_frac"]),
            additive_wt_frac=float(row["additive_wt_frac"]),
        )
        losses = tuple(
            LossStream(r["name"], float(r["fraction"]), r["destination"]) for r in loss_rows
        )
        technology = Technology(
            name=row["technology"],
            operating_days_per_year=float(row["operating_days_per_year"]),
            global_conversion=float(row["global_conversion"]),
            labour_cost_per_year=float(row["labour_cost_per_year"]),
            steam_supply=row["steam_supply"],
            steam_t_per_t=float(row["steam_t_per_t"]),
            nitrogen_nm3_per_t=float(row["nitrogen_nm3_per_t"]),
            flare_efficiency=float(row["flare_efficiency"]),
            losses=losses,
            equipment=build_equipment(equipment_rows),
        )
        return cls(row["grade"], product, technology)

    def describe(self) -> list[tuple[str, object]]:
        return [("name", self.name), ("family", self.product.family),
                ("technology", self.technology.name)]
