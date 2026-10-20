"""PDF report of all inputs and outputs of one run. The only module using fpdf2."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from .carbon import CarbonResult
from .cost import CostResult
from .database import EmissionFactors, FactorTable, PriceList
from .grade import Grade
from .process import UTILITY_UNITS, ProcessResult

ASSUMPTIONS = [
    "Global conversion (prime PE / monomer feed) applies to ethylene and comonomer alike; "
    "off-spec is therefore counted as a loss.",
    "The unconverted monomer is split between loss streams by fixed fractions.",
    "Catalyst / initiator residues are assumed to remain in the product.",
    "The same heat of polymerisation (per kg) is used for ethylene and comonomer.",
    "All heat of reaction and all compressor shaft work end up in cooling water.",
    "Compressors: ideal-gas isentropic compression with intercooling to inlet temperature; "
    "at LDPE pressures a specific energy per tonne of gas is used instead.",
    "Gas flow through each compressor is a fixed multiple of the monomer feed "
    "(stands in for recycle, since per-pass conversion is not modelled).",
    "Degassing / recovery steam and nitrogen are per-tonne figures for the whole plant.",
    "Carbon: gate-to-gate (Scope 1 + 2). Upstream ethylene, comonomer and catalyst are excluded.",
    "Carbon: losses sent to fuel gas are counted when burned on site; no credit for displaced "
    "natural gas. Unburnt flare gas (mostly ethylene) is not counted as a greenhouse gas.",
    "Carbon in sold by-products leaves the gate and is not counted.",
    "Cost: sold by-products and fuel gas are credited; flared and incinerated losses are not.",
    "All numerical inputs flagged 'Illustrative assumption' must be replaced with cited values.",
]


def fmt(value: object) -> str:
    if isinstance(value, float):
        if value == 0:
            return "0"
        if abs(value) >= 1000:
            return f"{value:,.0f}"
        if abs(value) >= 1:
            return f"{value:,.2f}"
        return f"{value:.4g}"
    return str(value)


def _latin1(text: str) -> str:
    return text.encode("latin-1", "replace").decode("latin-1")


class ReportGenerator:
    def __init__(self):
        self.pdf = FPDF(orientation="P", unit="mm", format="A4")
        self.pdf.set_auto_page_break(auto=True, margin=15)
        self.pdf.set_margins(15, 15, 15)

    # ---- layout helpers -------------------------------------------------
    def _heading(self, text: str, size: int = 13) -> None:
        self.pdf.ln(3)
        self.pdf.set_font("Helvetica", "B", size)
        self.pdf.cell(0, 8, _latin1(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def _text(self, text: str, size: int = 9) -> None:
        self.pdf.set_font("Helvetica", "", size)
        self.pdf.multi_cell(0, 5, _latin1(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def _table(self, headings: list[str], rows: list[list[object]], widths=None,
               size: int = 8) -> None:
        self.pdf.set_font("Helvetica", "", size)
        with self.pdf.table(col_widths=widths, line_height=4.5, text_align="LEFT") as table:
            head = table.row()
            for h in headings:
                head.cell(_latin1(h))
            for r in rows:
                row = table.row()
                for v in r:
                    row.cell(_latin1(fmt(v)))
        self.pdf.ln(2)

    # ---- sections -------------------------------------------------------
    def build(self, grade: Grade, result: ProcessResult, cost: CostResult,
              carbon: CarbonResult, prices: PriceList,
              emission_factors: EmissionFactors) -> ReportGenerator:
        tech = grade.technology
        rate = result.production_rate_t_h
        hours = result.hours_per_year
        pdf = self.pdf
        pdf.add_page()

        pdf.set_font("Helvetica", "B", 16)
        pdf.cell(0, 10, _latin1(f"PE process model: {grade.name} / {tech.name}"),
                 new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self._text(f"Model version {result.model_version}  |  Generated {date.today()}  |  "
                   f"Production rate {fmt(rate)} t/h  |  "
                   f"{fmt(result.annual_production_t)} t/yr ({fmt(tech.operating_days_per_year)} days)")

        # Summary
        self._heading("Summary")
        self._table(["Indicator", "Value", "Unit"], [
            ["Cash cost", cost.per_tonne(), "USD/t PE"],
            ["Annual cost", cost.annual(), "USD/yr"],
            ["Gate-to-gate carbon intensity", carbon.per_tonne(), "t CO2e/t PE"],
            ["Annual emissions", carbon.annual(), "t CO2e/yr"],
            ["Mass balance closure", f"{result.mass_balance_closure():.6f}", "out / in"],
            ["Carbon balance closure", f"{carbon.carbon_balance_closure():.6f}", "out / in"],
        ], widths=(3, 2, 2))

        # Inputs
        self._heading("1. Inputs")
        self._heading("1.1 Product properties", 11)
        self._table(["Parameter", "Value"], [list(r) for r in grade.product.describe()],
                    widths=(3, 2))
        self._heading("1.2 Technology", 11)
        self._table(["Parameter", "Value"], [list(r) for r in tech.describe()], widths=(3, 2))
        self._heading("1.3 Loss streams (split of unconverted monomer)", 11)
        self._table(["Stream", "Fraction", "Destination"],
                    [[l.name, l.fraction, l.destination] for l in tech.losses], widths=(2, 1, 2))
        self._heading("1.4 Equipment", 11)
        for eq in tech.equipment:
            self._text(f"{eq.name} ({type(eq).__name__})", size=9)
            self._table(["Parameter", "Value", "Unit", "Source"],
                        [list(r) for r in eq.describe()], widths=(3, 2, 2, 5), size=7)
        for table in (prices, emission_factors):
            self._heading(f"1.{5 if table is prices else 6} {table.title}", 11)
            self._factor_table(table)

        # Physical outputs
        self._heading("2. Mass and energy balance")
        mb = result.mass_balance
        rows = [[m, q, q / rate, q * hours] for m, q in result.inputs.items()]
        rows.append(["TOTAL IN", sum(result.inputs.values()),
                     sum(result.inputs.values()) / rate, sum(result.inputs.values()) * hours])
        self._heading("2.1 Inputs", 11)
        self._table(["Material", "t/h", "t/t PE", "t/yr"], rows, widths=(3, 2, 2, 2))
        self._heading("2.2 Outputs", 11)
        dest = {l.name: l.destination for l in tech.losses}
        rows = [["PE (prime product)", "product", rate, 1.0, rate * hours]]
        rows += [[n, dest[n], q, q / rate, q * hours] for n, q in result.byproducts.items()]
        out = rate + sum(result.byproducts.values())
        rows.append(["TOTAL OUT", "", out, out / rate, out * hours])
        self._table(["Stream", "Destination", "t/h", "t/t PE", "t/yr"], rows,
                    widths=(3, 2, 2, 2, 2))
        self._text(f"Mass balance closure (out / in): {result.mass_balance_closure():.6f}")
        self._heading("2.3 Energy", 11)
        self._table(["Quantity", "MJ/h", "GJ/t PE"], [
            ["Heat of reaction (removed by cooling)", mb.reaction_heat_MJ_h,
             mb.reaction_heat_MJ_h / rate / 1000.0],
        ], widths=(4, 2, 2))

        self._heading("2.4 Utilities by equipment", 11)
        rows = []
        for eq_name, uses in result.utilities.items():
            for utility, q in uses.items():
                unit = UTILITY_UNITS[utility]
                rows.append([eq_name, utility, unit, q, q / rate, q * hours])
        for utility, q in result.total_utilities().items():
            unit = UTILITY_UNITS[utility]
            rows.append(["TOTAL", utility, unit, q, q / rate, q * hours])
        self._table(["Equipment", "Utility", "Unit", "per h", "per t PE", "per yr"], rows,
                    widths=(4, 2, 1, 2, 2, 2))

        # Cost
        self._heading("3. Cost")
        self._impact_table(cost, rate, "USD")
        self._category_table(cost, rate, "USD")

        # Carbon
        self._heading("4. Carbon (gate-to-gate)")
        self._impact_table(carbon, rate, "t CO2e")
        self._category_table(carbon, rate, "t CO2e")
        self._text(f"Carbon balance closure on monomer (out / in): "
                   f"{carbon.carbon_balance_closure():.6f}")

        # Assumptions
        self._heading("5. Assumptions")
        for a in ASSUMPTIONS:
            self._text(f"- {a}")
        return self

    def _factor_table(self, table: FactorTable) -> None:
        self._table(["Item", "Value", "Unit", "Scope", "Region", "Year", "Source"],
                    [[f.item, f.value, f.unit, f.scope, f.region, f.year, f.source]
                     for f in table.describe()],
                    widths=(3, 1.5, 2, 1, 2, 1, 5), size=7)

    def _impact_table(self, impact, rate: float, unit: str) -> None:
        total = impact.total_per_h()
        rows = []
        for l in impact.lines:
            qty = fmt(l.quantity_per_h) + " " + l.unit if l.quantity_per_h else "-"
            share = f"{100 * l.value_per_h / total:.1f}%" if total else "-"
            rows.append([l.category, l.item, l.source, qty, f"{fmt(l.factor)} {l.factor_unit}",
                         l.value_per_h / rate, share])
        self._table(["Category", "Item", "Source", "Quantity / h", "Factor",
                     f"{unit}/t PE", "Share"], rows,
                    widths=(2.2, 2.4, 3, 2.2, 2.4, 1.6, 1.2), size=7)

    def _category_table(self, impact, rate: float, unit: str) -> None:
        total = impact.total_per_h()
        rows = [[c, v / rate, v * impact.hours_per_year, f"{100 * v / total:.1f}%"]
                for c, v in impact.by_category().items()]
        rows.append(["TOTAL", impact.per_tonne(), impact.annual(), "100%"])
        self._table(["Category", f"{unit}/t PE", f"{unit}/yr", "Share"], rows,
                    widths=(3, 2, 2, 1))

    def save_pdf(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.pdf.output(str(path))
        return path
