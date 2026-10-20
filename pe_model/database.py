"""Mock database: CSV files standing in for database tables."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from .grade import Grade


def _read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class GradeDatabase:
    """Reads grades.csv, equipment.csv and losses.csv and builds Grade objects."""

    def __init__(self, data_dir: str | Path):
        self.data_dir = Path(data_dir)
        self.grades: dict[str, Grade] = {}

    def load(self) -> None:
        grade_rows = _read_csv(self.data_dir / "grades.csv")
        equipment_rows = _read_csv(self.data_dir / "equipment.csv")
        loss_rows = _read_csv(self.data_dir / "losses.csv")
        for row in grade_rows:
            tech = row["technology"]
            grade = Grade.from_row(
                row,
                [r for r in equipment_rows if r["technology"] == tech],
                [r for r in loss_rows if r["technology"] == tech],
            )
            self.grades[grade.name] = grade

    def get(self, name: str) -> Grade:
        if name not in self.grades:
            raise KeyError(f"Unknown grade '{name}'. Available: {self.list_grades()}")
        return self.grades[name]

    def list_grades(self) -> list[str]:
        return list(self.grades)


@dataclass(frozen=True)
class Factor:
    item: str
    value: float
    unit: str
    scope: str
    region: str
    year: str
    source: str


class FactorTable:
    """A table of per-unit factors (prices, emission factors, ...)."""

    title = "Factors"

    def __init__(self):
        self.factors: dict[str, Factor] = {}

    @classmethod
    def load(cls, path: str | Path) -> FactorTable:
        table = cls()
        for r in _read_csv(Path(path)):
            table.factors[r["item"]] = Factor(
                r["item"], float(r["value"]), r["unit"], r.get("scope", ""),
                r["region"], r["year"], r["source"],
            )
        return table

    def get(self, item: str) -> float:
        if item not in self.factors:
            raise KeyError(f"{self.title}: no entry for '{item}'")
        return self.factors[item].value

    def unit(self, item: str) -> str:
        return self.factors[item].unit

    def describe(self) -> list[Factor]:
        return list(self.factors.values())


class PriceList(FactorTable):
    title = "Prices"


class EmissionFactors(FactorTable):
    title = "Emission factors"

    def scope(self, item: str) -> str:
        return self.factors[item].scope
