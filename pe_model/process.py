"""Physical model: mass balance, energy balance and utilities. No prices here."""
from __future__ import annotations

from dataclasses import dataclass

from .grade import Grade

UTILITY_UNITS = {"electricity": "kWh", "cooling_water": "m3", "steam": "t", "nitrogen": "Nm3"}
PLANT = "Plant (degassing, recovery)"


@dataclass(frozen=True)
class MassBalance:
    product_t_h: float
    ethylene_feed_t_h: float
    comonomer_feed_t_h: float
    catalyst_t_h: float
    additives_t_h: float
    ethylene_in_product_t_h: float
    comonomer_in_product_t_h: float
    losses_t_h: dict[str, float]   # loss name -> t/h
    reaction_heat_MJ_h: float

    @property
    def monomer_feed_t_h(self) -> float:
        return self.ethylene_feed_t_h + self.comonomer_feed_t_h

    @property
    def monomer_in_product_t_h(self) -> float:
        return self.ethylene_in_product_t_h + self.comonomer_in_product_t_h


@dataclass(frozen=True)
class ProcessResult:
    grade: str
    technology: str
    model_version: str
    production_rate_t_h: float
    hours_per_year: float
    inputs: dict[str, float]                  # material -> t/h
    byproducts: dict[str, float]              # loss name -> t/h
    utilities: dict[str, dict[str, float]]    # equipment -> {utility -> amount/h}
    mass_balance: MassBalance

    @property
    def annual_production_t(self) -> float:
        return self.production_rate_t_h * self.hours_per_year

    def total_utilities(self) -> dict[str, float]:
        totals: dict[str, float] = {}
        for uses in self.utilities.values():
            for utility, amount in uses.items():
                totals[utility] = totals.get(utility, 0.0) + amount
        return totals

    def mass_balance_closure(self) -> float:
        """(product + by-products) / inputs. 1.0 means the balance closes."""
        out = self.production_rate_t_h + sum(self.byproducts.values())
        return out / sum(self.inputs.values())

    def describe(self) -> list[tuple[str, object]]:
        return [("grade", self.grade), ("technology", self.technology),
                ("model_version", self.model_version),
                ("production_rate_t_h", self.production_rate_t_h),
                ("annual_production_t", self.annual_production_t),
                ("mass_balance_closure", self.mass_balance_closure())]


class PEProcess:
    MODEL_VERSION = "0.1.0"

    def __init__(self, grade: Grade):
        self.grade = grade

    def run(self, production_rate_t_h: float) -> ProcessResult:
        mb = self._mass_balance(production_rate_t_h)
        product = self.grade.product
        tech = self.grade.technology
        inputs = {"ethylene": mb.ethylene_feed_t_h}
        if mb.comonomer_feed_t_h > 0:
            inputs[product.comonomer] = mb.comonomer_feed_t_h
        inputs[tech.reactor.catalyst] = mb.catalyst_t_h
        if mb.additives_t_h > 0:
            inputs["additives"] = mb.additives_t_h
        return ProcessResult(
            grade=self.grade.name,
            technology=tech.name,
            model_version=self.MODEL_VERSION,
            production_rate_t_h=production_rate_t_h,
            hours_per_year=tech.hours_per_year,
            inputs=inputs,
            byproducts=dict(mb.losses_t_h),
            utilities=self._utilities(mb),
            mass_balance=mb,
        )

    def _mass_balance(self, rate: float) -> MassBalance:
        product = self.grade.product
        tech = self.grade.technology
        reactor = tech.reactor

        # Composition of the product. Catalyst residues are assumed to stay in the PE.
        catalyst = rate * reactor.catalyst_kg_per_t / 1000.0
        additives = rate * product.additive_wt_frac
        comonomer_in = rate * product.comonomer_wt_frac
        ethylene_in = rate - comonomer_in - additives - catalyst

        # Global conversion applies to ethylene and comonomer alike (assumption).
        ethylene_feed = ethylene_in / tech.global_conversion
        comonomer_feed = comonomer_in / tech.global_conversion
        unconverted = (ethylene_feed - ethylene_in) + (comonomer_feed - comonomer_in)
        losses = {loss.name: unconverted * loss.fraction for loss in tech.losses}

        # Heat of reaction on monomer in the product (same dH used for comonomer).
        reaction_heat = (ethylene_in + comonomer_in) * 1000.0 * reactor.dH_reaction_MJ_per_kg

        return MassBalance(
            product_t_h=rate,
            ethylene_feed_t_h=ethylene_feed,
            comonomer_feed_t_h=comonomer_feed,
            catalyst_t_h=catalyst,
            additives_t_h=additives,
            ethylene_in_product_t_h=ethylene_in,
            comonomer_in_product_t_h=comonomer_in,
            losses_t_h=losses,
            reaction_heat_MJ_h=reaction_heat,
        )

    def _utilities(self, mb: MassBalance) -> dict[str, dict[str, float]]:
        tech = self.grade.technology
        result = {eq.name: eq.utilities(mb) for eq in tech.equipment}
        result[PLANT] = {
            "steam": mb.product_t_h * tech.steam_t_per_t,
            "nitrogen": mb.product_t_h * tech.nitrogen_nm3_per_t,
        }
        return result
