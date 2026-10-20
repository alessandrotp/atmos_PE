# PE process model: demo

## Table of contents

- [Introductory notes](#introductory-notes)
- [General description](#general-description)
  - [Scope](#scope)
- [Setup and run](#setup-and-run)
  - [Arguments](#arguments)
- [Folder Structure](#folder-structure)
  - [Call flow](#call-flow)
- [Class diagram](#class-diagram)
  - [1. Domain](#1-domain-grade-product-and-technology)
  - [2. Equipment](#2-equipment)
  - [3. Physics](#3-physics)
  - [4. Impact models and factor tables](#4-impact-models-and-factor-tables)
  - [5. Results and report](#5-results-and-report)
- [Modelling assumptions](#modelling-assumptions)
  - [Mass balance](#mass-balance)
  - [Energy balance and utilities](#energy-balance-and-utilities)
  - [Cost](#cost)
  - [Carbon (gate-to-gate)](#carbon-gate-to-gate)
  - [Data status](#data-status)
- [Possible expansions for the model](#possible-expansions-for-the-model)

## Introductory notes: 

- The code was generated using agents. 
- The time was kept at maximum 2 hours including the report generation. 
- The majority of the time was used discussing/deciding about the code structure, its constraints, scopes, class/objects design and general data flow.
- The resulting UML/Class diagram is provided below
- Mock CSV files were populated with educated guesses for the demo purposes.
- The CSV files could be substituted with more complete databases.
- Example PDF reports, one per grade, are in the [`output/`](output/) folder. Running the demo regenerates them there.

## General description

Object-oriented Python model of ethylene polymerisation  (Part 3 of the
take-home). Given a **grade** and a **production rate**, it returns input consumption,
utilities and by-products. It then computes **cost** and **gate-to-gate CO2** and writes a
**PDF report** of every input and output.

### Scope
- **One material only: PE**, in three grade families: HDPE, LLDPE and LDPE.
- **Each grade is paired with exactly one technology** (this can be expanded):
  - HDPE: slurry loop
  - LLDPE: gas-phase fluidised bed
  - LDPE: high-pressure tubular
- **The technology is just a name.** Everything that differs between technologies is data, so a
  single process class covers all three.
- **Out of scope:** validation (Part 4) and a test suite. Mass and carbon balance closure checks
  are printed in every report.

## Setup and run

Tested on Python 3.12. The only dependency is `fpdf2`, used only to generate the PDF report.

I created two automatic scripts (one for Linux and one for Windows) to install dependencies and run the demo. The scripts also create the virtual environment on the first run, then run the demo. Any arguments are passed through to `demo.py`.

```
run.bat                             # Windows
./run.sh                            # Linux/macOS (first time: chmod +x run.sh)
run.bat --grade LLDPE --rate 40
```

Or the command lines can also be run by hand:

```
python -m venv .venv
.venv\Scripts\activate              # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
python demo.py
```

PDF reports are written to `output/`.

### Arguments

| Argument | Meaning | Default |
|---|---|---|
| `--grade` | Grade to run, as named in `data/grades.csv` (`HDPE`, `LLDPE`, `LDPE`) | all grades, one report each |
| `--rate` | PE production rate in t/h | 37.5 (~300 kt/yr at 335 days) |

All hourly flows scale linearly with the rate. Annual figures are rate x 24 h x operating days.
Changing the rate does not change how much ethylene, power, etc. each tonne of PE needs. It does
change fixed costs per tonne: labour and maintenance cost the same every year, so producing less
means each tonne carries a larger share.

## Folder Structure

```
data/                    mock database (one CSV per table)
  grades.csv             product properties + technology, one row per grade
  equipment.csv          equipment parameters (long format: parameter, value, unit, source)
  losses.csv             split of unconverted monomer and its destination
  prices.csv             raw material and utility prices
  emission_factors.csv   CO2 factors with scope
pe_model/
  database.py            GradeDatabase, FactorTable -> PriceList, EmissionFactors
  grade.py               Grade, ProductProperties, Technology, LossStream
  equipment.py           Equipment -> Reactor, HeatRemoval, Compressor, Extruder
  process.py             PEProcess, ProcessResult (physics only, no prices)
  impact.py              ImpactModel -> CostModel, CarbonModel (quantity x factor)
  cost.py, carbon.py
  report.py              ReportGenerator (the only module using fpdf2)
demo.py                  runs everything
run.bat, run.sh          set up and run in one step
```

### Call flow

```
demo.py
  1. GradeDatabase.load()         CSV -> Grade.from_row() -> ProductProperties, Technology,
                                  LossStream, Equipment subclasses (by "type" column)
  2. PriceList / EmissionFactors  load the factor tables
  3. PEProcess(grade).run(rate)   mass balance -> asks each Equipment for its utilities
                                  -> ProcessResult (+ mass balance closure)
  4. CostModel.evaluate()         raw materials + utilities - credits + fixed -> CostResult
  5. CarbonModel.evaluate()       Scope 1 + Scope 2 -> CarbonResult (+ carbon balance closure)
  6. ReportGenerator              calls describe() on everything -> PDF
```

Data flows one way: CSV -> objects -> physics -> cost and carbon -> report.

## Class diagram

The model is split into five diagrams so that every arrow can be drawn without crossing a box.
Classes that belong to another diagram appear as a small box with only their name.
<u>Probably more classes than needed are included, but I left them for illustration purposes of what a more general/detailed model could do, and also to improve readability</u>

- **Data in:** `GradeDatabase` reads the CSVs and builds each `Grade`. A grade is its
  `ProductProperties` plus a `Technology`, which holds the loss streams and the equipment.
- **Equipment:** `Reactor`, `HeatRemoval`, `Compressor` and `Extruder` all inherit from
  `Equipment`. Each one calculates its own utilities from the `MassBalance`.
- **Physics:** `PEProcess` runs the mass balance and returns a `ProcessResult`. It only produces
  quantities, never costs.
- **Cost and carbon:** `CostModel` and `CarbonModel` share one base class, `ImpactModel`. Both
  multiply quantities by factors from a `FactorTable` (`PriceList` or `EmissionFactors`).
- **Output:** `ReportGenerator` takes everything above and writes the PDF.

**Legend:** a solid diamond is composition (one object owns another), a hollow arrow is
inheritance, and a dashed arrow means one class uses or reads another. Underlined methods are
static and italic ones are abstract. `describe()` returns an object's own parameters, which is how
`ReportGenerator` lists every input without knowing the classes.

### 1. Domain: grade, product and technology

```mermaid
classDiagram
    direction TB
    class GradeDatabase {
        data_dir: Path
        grades: dict~str, Grade~
        load()
        get(name) Grade
        list_grades() list
    }
    class Grade {
        name: str
        product: ProductProperties
        technology: Technology
        from_row(row, equipment_rows, loss_rows)$ Grade
        describe()
    }
    class ProductProperties {
        family: str
        density_g_cm3: float
        melt_index_g_10min: float
        comonomer: str
        comonomer_wt_frac: float
        additive_wt_frac: float
        describe()
    }
    class Technology {
        name: str
        operating_days_per_year: float
        global_conversion: float
        labour_cost_per_year: float
        steam_supply: str
        steam_t_per_t: float
        nitrogen_nm3_per_t: float
        flare_efficiency: float
        losses: tuple~LossStream~
        equipment: tuple~Equipment~
        reactor() Reactor
        hours_per_year() float
        describe()
    }
    class LossStream {
        name: str
        fraction: float
        destination: str
        describe()
    }
    class Equipment {
        <<abstract>>
    }
    GradeDatabase --> "*" Grade : builds
    Grade *-- ProductProperties
    Grade *-- Technology
    Technology *-- "*" LossStream
    Technology *-- "*" Equipment
```

### 2. Equipment

```mermaid
classDiagram
    direction TB
    class Equipment {
        <<abstract>>
        name: str
        maintenance_cost_per_year: float
        utilities(mb)* dict
        fixed_cost() float
        describe()
    }
    class Reactor {
        reactor_type: str
        mode: str
        phase: str
        temperature_C: float
        pressure_bar: float
        residence_time_h: float
        catalyst: str
        catalyst_kg_per_t: float
        dH_reaction_MJ_per_kg: float
    }
    class HeatRemoval {
        method: str
        cw_T_in_C: float
        cw_T_out_C: float
    }
    class Compressor {
        method: str
        throughput_t_per_t_feed: float
        suction_bar: float
        discharge_bar: float
        inlet_T_C: float
        k_cp_cv: float
        molar_mass_kg_kmol: float
        stages: float
        eta_isentropic: float
        eta_motor: float
        specific_kwh_per_t_gas: float
        cooler_cw_dT_K: float
        isentropic_work_kj_per_kg() float
    }
    class Extruder {
        sec_kwh_per_t: float
        motor_efficiency: float
        melt_T_C: float
    }
    Equipment <|-- Reactor
    Equipment <|-- HeatRemoval
    Equipment <|-- Compressor
    Equipment <|-- Extruder
```

When the equipment is built, an isentropic compressor's `discharge_bar` is set from the reactor's
`pressure_bar`, so the two can never disagree.

### 3. Physics

```mermaid
classDiagram
    direction LR
    class Grade
    class Equipment {
        <<abstract>>
        utilities(mb)* dict
    }
    class PEProcess {
        MODEL_VERSION: str
        grade: Grade
        run(production_rate_t_h) ProcessResult
        _mass_balance(rate) MassBalance
        _utilities(mb) dict
    }
    class MassBalance {
        product_t_h: float
        ethylene_feed_t_h: float
        comonomer_feed_t_h: float
        catalyst_t_h: float
        additives_t_h: float
        ethylene_in_product_t_h: float
        comonomer_in_product_t_h: float
        losses_t_h: dict
        reaction_heat_MJ_h: float
        monomer_feed_t_h() float
        monomer_in_product_t_h() float
    }
    class ProcessResult {
        grade: str
        technology: str
        model_version: str
        production_rate_t_h: float
        hours_per_year: float
        inputs: dict
        byproducts: dict
        utilities: dict
        mass_balance: MassBalance
        annual_production_t() float
        total_utilities() dict
        mass_balance_closure() float
        describe()
    }
    PEProcess --> Grade : uses
    PEProcess ..> ProcessResult : creates
    PEProcess ..> Equipment : asks for utilities
    ProcessResult *-- MassBalance
    Equipment ..> MassBalance : reads
```

### 4. Impact models and factor tables

```mermaid
classDiagram
    direction TB
    class ImpactModel {
        <<abstract>>
        factors: FactorTable
        evaluate(result, technology)* ImpactResult
    }
    class CostModel {
        evaluate(result, technology) CostResult
    }
    class CarbonModel {
        evaluate(result, technology) CarbonResult
    }
    class FactorTable {
        title: str
        factors: dict~str, Factor~
        load(path)$ FactorTable
        get(item) float
        unit(item) str
        describe()
    }
    class Factor {
        item: str
        value: float
        unit: str
        scope: str
        region: str
        year: str
        source: str
    }
    class PriceList {
        title = "Prices"
    }
    class EmissionFactors {
        title = "Emission factors"
        scope(item) str
    }
    ImpactModel <|-- CostModel
    ImpactModel <|-- CarbonModel
    ImpactModel --> FactorTable : uses
    FactorTable *-- "*" Factor
    FactorTable <|-- PriceList
    FactorTable <|-- EmissionFactors
```

`CostModel` and `CarbonModel` each override `evaluate()`, which holds all of their logic and
returns a `CostResult` or `CarbonResult`. `PriceList` only differs from `FactorTable` by its title.

### 5. Results and report

```mermaid
classDiagram
    direction TB
    class ReportGenerator {
        build(grade, result, cost, carbon, prices, emission_factors)
        save_pdf(path) Path
    }
    class ImpactResult {
        value_unit: str
        production_rate_t_h: float
        hours_per_year: float
        lines: list~ImpactLine~
        total_per_h() float
        per_tonne() float
        annual() float
        by_category() dict
    }
    class ImpactLine {
        category: str
        item: str
        source: str
        quantity_per_h: float
        unit: str
        factor: float
        factor_unit: str
        value_per_h: float
    }
    class CostResult
    class CarbonResult {
        carbon_in_t_h: float
        carbon_out_t_h: float
        carbon_balance_closure() float
        by_scope() dict
    }
    ReportGenerator ..> ImpactResult : reads
    ImpactResult <|-- CostResult
    ImpactResult <|-- CarbonResult
    ImpactResult *-- "*" ImpactLine
```

`CostResult` adds nothing to `ImpactResult`; it exists so that cost results have their own type,
alongside `CarbonResult`. Besides the results, `ReportGenerator` also reads the `Grade`, the
`ProcessResult` and both factor tables, calling `describe()` on each.

## Modelling assumptions

The following parameters can be expanded, simplified or removed as needed. <u>The equipments include more details than needed but I left it for illustration purposes of what a general model could do</u>. An example of this is the type of reactor (e.g. slurry), which is inconsequential for the calculations

### Mass balance
- **Global conversion, not per-pass**: conversion = prime PE / monomer feed, which is simpler.
  Consequences:
  - Conversion and losses are the same thing (losses = 1 - conversion), so only one is stored to
    avoid double counting.
  - Off-spec counts as a "loss" even though it is polymer.
  - Recycle flows cannot be derived (see Compressor below).
- **The same global conversion is applied to ethylene and comonomer.**
- **The unconverted monomer is split into loss streams by fixed fractions**, each with a
  destination: `flare`, `fuel_gas`, `sold` or `incinerated`. The destination drives both cost
  credits and CO2.
- **Comonomer is set by the grade**:
  - LLDPE is a copolymer by definition (1-butene, about 8 wt%), and the comonomer is what lowers
    its density.
  - HDPE has a small amount (1-hexene, 0.5 wt%).
  - LDPE is a homopolymer: its branching comes from the free-radical chemistry, not from a
    comonomer.
- **Additives are part of the grade spec** (wt% of product) and are dosed at the extruder.
- **Catalyst and initiator residues stay in the product.**
- **Not modelled:** hydrogen (melt-index control) and cocatalyst. Both are small in mass.

### Energy balance and utilities
- **Heat of reaction**: 3.6 MJ/kg of monomer (about 100 kJ/mol), applied to ethylene and comonomer
  alike.
- **All reaction heat goes to cooling water**: m3/h = Q / (cp x dT).
- **Compressor**:
  - Gas phase and slurry: ideal-gas isentropic compression, multi-stage with intercooling, using
    isentropic and motor efficiencies.
  - Gas flow = monomer feed x a throughput ratio. This one number stands in for recycle, since
    global conversion gives no per-pass flow.
  - LDPE (~2,500 bar): ideal gas is invalid at this pressure, so a specific energy per tonne of gas
    is used instead.
  - Shaft work ends up in cooling water (intercoolers).
- **Extruder**: specific energy (kWh/t at the shaft) divided by motor efficiency. LDPE uses a
  lower value, because the polymer leaves the reactor molten.
- **Degassing and recovery steam and nitrogen** are per-tonne figures for the whole plant, not
  modelled per piece of equipment.

### Cost
- **Variable costs** = each input and utility x its price. Ethylene dominates, at about 83-92% of
  cash cost in the demo results.
- **By-product credits**: sold streams at their price, fuel gas at fuel value. Flared and
  incinerated streams get no credit.
- **Fixed costs**:
  - Labour sits on the Technology (whole plant).
  - Maintenance sits on each piece of equipment.
  - Both are divided by annual production (rate x 24 h x operating days), so fixed cost per tonne
    rises at lower rates.
- **Not included:** capital and depreciation.

### Carbon (gate-to-gate)
- **Scope 1 (direct)**:
  - Losses burned on site (flare, fuel gas, incinerated): CO2 = burned mass x 3.14 t/t. This
    follows from stoichiometry, since olefins, PE and wax are all (CH2)n, giving 44.01/14.027.
  - Flare efficiency of 98%. The unburnt part (mostly ethylene) is not counted as a greenhouse gas.
  - Steam, if the technology has a site boiler.
- **Scope 2 (indirect)**: electricity, purchased steam, cooling water and nitrogen, each x its
  emission factor.
- **Fuel gas** is counted when burned. No credit is given for natural gas it displaces.
- **Excluded:**
  - Upstream ethylene, comonomer and catalyst production.
  - Carbon in sold by-products, because it leaves the gate in a product.
- **Carbon balance check**: carbon in the monomer feed = carbon in PE + in sold by-products + in
  CO2 + vented.

### Data status
- **Physical constants** (molar masses, combustion stoichiometry) are standard values.
- **All other numbers are illustrative placeholders**, marked `Illustrative assumption - to verify`
  in the `source` column of each CSV, and must be replaced with cited public values.

## Possible expansions for the model
- Per-pass conversion, so recycle flow and compressor power are calculated from first principles.
- A real-gas model (compressibility) for LDPE compression.
- Hydrogen and cocatalyst in the mass balance.
- Capital cost and depreciation in the cost model.
- Several technologies per grade, so a datasheet can be matched to the technologies that could
  produce it (Part 2c).
- A test suite with regression results per model version.
- Replacing the illustrative values with cited public data.
