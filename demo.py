"""Demo: load the mock database, run a grade, cost it, compute carbon, write a PDF.

Usage:
    python demo.py                    # all grades at the default rate
    python demo.py --grade LLDPE      # one grade
    python demo.py --grade HDPE --rate 40
"""
import argparse
from pathlib import Path

from pe_model import CarbonModel, CostModel, EmissionFactors, GradeDatabase, PEProcess, PriceList
from pe_model.report import ReportGenerator

HERE = Path(__file__).parent
DATA = HERE / "data"
OUTPUT = HERE / "output"


def run(grade_name: str, rate: float, database: GradeDatabase, prices: PriceList,
        emission_factors: EmissionFactors) -> None:
    grade = database.get(grade_name)
    result = PEProcess(grade).run(rate)
    cost = CostModel(prices).evaluate(result, grade.technology)
    carbon = CarbonModel(emission_factors).evaluate(result, grade.technology)

    print(f"\n{grade.name}  |  {grade.technology.name}  |  {rate} t/h")
    print(f"  Mass balance closure   {result.mass_balance_closure():.6f}")
    print(f"  Carbon balance closure {carbon.carbon_balance_closure():.6f}")
    for material, qty in result.inputs.items():
        print(f"  {material:<28} {qty / rate:8.4f} t/t PE")
    for utility, qty in result.total_utilities().items():
        print(f"  {utility:<28} {qty / rate:8.2f} per t PE")
    print(f"  Cash cost                    {cost.per_tonne():8.1f} USD/t PE")
    print(f"  Carbon intensity             {carbon.per_tonne():8.3f} t CO2e/t PE")

    report = ReportGenerator().build(grade, result, cost, carbon, prices, emission_factors)
    path = report.save_pdf(OUTPUT / f"{grade.name}_{grade.technology.name.replace(' ', '_')}.pdf")
    print(f"  Report -> {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="PE process model demo")
    parser.add_argument("--grade", help="grade name (default: all grades)")
    parser.add_argument("--rate", type=float, default=37.5,
                        help="production rate in t/h (default 37.5, ~300 kt/yr)")
    args = parser.parse_args()

    database = GradeDatabase(DATA)
    database.load()
    prices = PriceList.load(DATA / "prices.csv")
    emission_factors = EmissionFactors.load(DATA / "emission_factors.csv")

    for name in [args.grade] if args.grade else database.list_grades():
        run(name, args.rate, database, prices, emission_factors)


if __name__ == "__main__":
    main()
