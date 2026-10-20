"""Gate-to-gate carbon model: Scope 1 (on-site combustion) + Scope 2 (purchased energy)."""
from __future__ import annotations

from dataclasses import dataclass

from .grade import Technology
from .impact import ImpactLine, ImpactModel, ImpactResult
from .process import UTILITY_UNITS, ProcessResult

# Olefins, PE, wax and oil are all ~(CH2)n
CARBON_FRACTION_CH2 = 12.011 / 14.027
CARBON_FRACTION_CO2 = 12.011 / 44.01


@dataclass
class CarbonResult(ImpactResult):
    carbon_in_t_h: float = 0.0
    carbon_out_t_h: float = 0.0

    def carbon_balance_closure(self) -> float:
        return self.carbon_out_t_h / self.carbon_in_t_h

    def by_scope(self) -> dict[str, float]:
        return self.by_category()


class CarbonModel(ImpactModel):
    def evaluate(self, result: ProcessResult, technology: Technology) -> CarbonResult:
        ef = self.factors
        carbon = CarbonResult("t CO2e", result.production_rate_t_h, result.hours_per_year)
        combustion = ef.get("hydrocarbon_combustion") / 1000.0  # t CO2 / t
        co2_from_losses = vented = sold = 0.0

        # Scope 1: losses burned on site
        for loss in technology.losses:
            qty = result.byproducts[loss.name]
            if loss.destination == "sold":
                sold += qty
                continue
            burned = qty * technology.flare_efficiency if loss.destination == "flare" else qty
            vented += qty - burned
            co2 = burned * combustion
            co2_from_losses += co2
            carbon.lines.append(ImpactLine("Scope 1", f"{loss.name} ({loss.destination})",
                                           loss.destination, burned, "t burned",
                                           combustion, "t CO2/t", co2))

        # Utilities: Scope 2, except steam from a site boiler (Scope 1)
        for equipment, uses in result.utilities.items():
            for utility, qty in uses.items():
                factor = ef.get(utility) / 1000.0  # t CO2e per unit
                scope = ef.scope(utility)
                if utility == "steam" and technology.steam_supply == "site_boiler":
                    scope = "1"
                carbon.lines.append(ImpactLine(f"Scope {scope}", utility, equipment, qty,
                                               UTILITY_UNITS[utility], factor * 1000.0,
                                               ef.unit(utility), qty * factor))

        # Carbon balance on the monomer (catalyst and additives excluded)
        mb = result.mass_balance
        carbon.carbon_in_t_h = mb.monomer_feed_t_h * CARBON_FRACTION_CH2
        carbon.carbon_out_t_h = ((mb.monomer_in_product_t_h + sold + vented) * CARBON_FRACTION_CH2
                                 + co2_from_losses * CARBON_FRACTION_CO2)
        return carbon
