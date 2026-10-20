"""Shared base for models that turn physical quantities into impacts
(cost, carbon): impact = quantity x factor."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from .database import FactorTable
from .grade import Technology
from .process import ProcessResult


@dataclass(frozen=True)
class ImpactLine:
    category: str        # e.g. "Raw materials", "Scope 1"
    item: str            # e.g. "ethylene", "electricity"
    source: str          # equipment or stream it comes from
    quantity_per_h: float
    unit: str
    factor: float
    factor_unit: str
    value_per_h: float   # in the result's value unit


@dataclass
class ImpactResult:
    value_unit: str
    production_rate_t_h: float
    hours_per_year: float
    lines: list[ImpactLine] = field(default_factory=list)

    def total_per_h(self) -> float:
        return sum(line.value_per_h for line in self.lines)

    def per_tonne(self) -> float:
        return self.total_per_h() / self.production_rate_t_h

    def annual(self) -> float:
        return self.total_per_h() * self.hours_per_year

    def by_category(self) -> dict[str, float]:
        totals: dict[str, float] = {}
        for line in self.lines:
            totals[line.category] = totals.get(line.category, 0.0) + line.value_per_h
        return totals


class ImpactModel(ABC):
    def __init__(self, factors: FactorTable):
        self.factors = factors

    @abstractmethod
    def evaluate(self, result: ProcessResult, technology: Technology) -> ImpactResult:
        ...
