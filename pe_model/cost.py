"""Cost model: physical quantities x prices, plus fixed costs."""
from __future__ import annotations

from .grade import Technology
from .impact import ImpactLine, ImpactModel, ImpactResult
from .process import UTILITY_UNITS, ProcessResult


class CostResult(ImpactResult):
    pass


class CostModel(ImpactModel):
    def evaluate(self, result: ProcessResult, technology: Technology) -> CostResult:
        prices = self.factors
        cost = CostResult("USD", result.production_rate_t_h, result.hours_per_year)

        for material, qty in result.inputs.items():
            price = prices.get(material)
            cost.lines.append(ImpactLine("Raw materials", material, "feed", qty, "t",
                                         price, prices.unit(material), qty * price))

        for equipment, uses in result.utilities.items():
            for utility, qty in uses.items():
                price = prices.get(utility)
                cost.lines.append(ImpactLine("Utilities", utility, equipment, qty,
                                             UTILITY_UNITS[utility], price,
                                             prices.unit(utility), qty * price))

        for loss in technology.losses:
            qty = result.byproducts[loss.name]
            if loss.destination == "sold":
                item = loss.name
            elif loss.destination == "fuel_gas":
                item = "fuel_gas"
            else:  # flare, incinerated: no value recovered
                cost.lines.append(ImpactLine("By-product credits", loss.name, loss.destination,
                                             qty, "t", 0.0, "USD/t", 0.0))
                continue
            price = prices.get(item)
            cost.lines.append(ImpactLine("By-product credits", loss.name, loss.destination,
                                         qty, "t", price, prices.unit(item), -qty * price))

        hours = result.hours_per_year
        cost.lines.append(ImpactLine("Fixed costs", "labour", "plant", 0.0, "-",
                                     technology.labour_cost_per_year, "USD/yr",
                                     technology.labour_cost_per_year / hours))
        for eq in technology.equipment:
            cost.lines.append(ImpactLine("Fixed costs", "maintenance", eq.name, 0.0, "-",
                                         eq.fixed_cost(), "USD/yr", eq.fixed_cost() / hours))
        return cost
