# Oil and gas agentic analytics

An end-to-end analytics project on the oil and gas value chain. A Python pipeline cleans five public data sources,
loads them into SQL, flags unusual changes with plain rules, and an agent writes a monthly briefing with a free
local language model. A four-page Power BI report sits on top.

**Scope:** upstream production (Nigeria and the Volve field), markets and prices (Brent, Henry Hub, World Bank),
and downstream (petrol pump prices across Nigeria's 36 states and Abuja).

## What it does

    Public data  ->  download  ->  clean  ->  SQLite (+ PostgreSQL copy)  ->  SQL views  ->  detect (flags)
                                                                  |                              |
                                                                  v                              v
                                                           Power BI report          Agent writes the briefing

```mermaid
flowchart LR
    A[EIA API<br/>World Bank<br/>NBS petrol prices<br/>NUPRC annual report<br/>Equinor Volve] --> B[download.py]
    B --> C[clean.py<br/>checks and tidy tables]
    C --> D[(SQLite<br/>oil_gas.db)]
    D --> E[SQL views]
    D --> P[(PostgreSQL copy)]
    E --> F[detect.py<br/>threshold rules]
    F --> G[flags table]
    E --> H[Power BI<br/>4 pages]
    G --> H
    E --> I[report.py<br/>agent + local model]
    G --> I
    I --> J[Monthly briefing .md]
```

## The agent, and why you can trust its numbers

The model only phrases the text. The code does everything that must be right:

1. The code reads the facts from the database (latest petrol price, Brent move, Nigeria output, Volve wells).
2. The model (Llama 3.2 3B through Ollama, running on a laptop with no GPU) writes one short paragraph per section.
3. A **number check** requires every number in the model's text to appear in that section's facts. A section that fails
   is retried once, then replaced by plain bullets. If Ollama is not running, every section uses the bullets.
4. The code writes the headline and adds fixed caveats the model tends to drop (the oil value is not government revenue;
   Volve is a Norwegian field).
5. The report says how it was made, and lists the facts it used.

## Data sources

| Source | What | Notes |
|---|---|---|
| U.S. EIA Open Data API | Brent and Henry Hub daily spot prices from 2008 | Free API key |
| World Bank Pink Sheet | Monthly commodity prices | Cross-checked against EIA Brent |
| Nigeria National Bureau of Statistics | Monthly petrol (PMS) prices, 37 states, Jul 2024 to May 2026 | Downloaded by hand |
| NUPRC 2025 Annual Report | Nigeria monthly oil and condensate output, deferred production (2025) | NUPRC no longer publishes monthly files |
| Equinor Volve dataset | Daily and monthly well production, 2008 to 2016 | Public licence, see below |

## Checks built into the cleaning

- Each petrol-price month must have 37 states; the report's own national average must match within 5 naira.
- Petrol prices outside 300 to 5,000 naira are rejected to a file for review.
- Spelling variants are normalised (for example Nassarawa to Nasarawa), and the newest report wins for repeated months.
- Volve daily totals must match the monthly totals within 2%.
- EIA and World Bank Brent must agree within 3%; the worst months are listed (differences come from price definitions).
- NUPRC: 12 months, oil plus condensate adds up, barrels per day equals barrels divided by days.

## Detection rules (thresholds at the top of `src/detect.py`)

| Area | Rule |
|---|---|
| Petrol | National price moves 10% or more in a month; a state moves 8 points more than the national move; a state sits 15% or more away from the national average |
| Brent | Monthly average moves 15% or more |
| Nigeria | Monthly output moves 5% or more; deferred production above 150,000 barrels per day |
| Volve | A well's oil drops 30% or more (ignoring a well's final shutdown); a well is below full production for at least half its recorded days |

Rules are deliberately simple and explainable. Results are written to the `flags` table.

## Power BI report (`powerbi/oil_gas_dashboard.pbix`)

Four pages: **Overview** (headline petrol price and Nigeria output, Brent and petrol trends), **Nigeria and Volve**
(production, deferred output, estimated oil value, well history), **Petrol by state** (price, change on last month,
change on last year, petrol against Brent) and **Flags** (every alert, filterable by topic). Power BI reads the CSV
exports in `data/export`.

### Overview
![Overview page](docs/overview.png)

### Nigeria and Volve
![Nigeria and Volve page](docs/nigeria_volve.png)

### Petrol by state
![Petrol by state page](docs/petrol_by_state.png)

### Flags
![Flags page](docs/flags.png)

A sample of the agent's output is in [docs/sample_briefing.md](docs/sample_briefing.md).

## Setup (Windows, PowerShell)

1. Install Python 3, Git, Ollama and (optionally) PostgreSQL.
2. In the project folder:

       py -m venv .venv
       .venv\Scripts\python -m pip install -r requirements.txt
       copy .env.example .env

3. Get a free key at https://www.eia.gov/opendata/ and put it in `.env` as `EIA_API_KEY=...`.
4. Pull the model once: `ollama pull llama3.2:3b`
5. Download the NBS petrol price watch files from https://microdata.nigerianstat.gov.ng/index.php/catalog/157
   into `data\raw\nbs`, and save the NUPRC 2025 Annual Report PDF in `data\raw\nuprc`.
6. For PostgreSQL, create a database named `oil_gas` and add `POSTGRES_PASSWORD=...` to `.env` (never commit `.env`).

## Run

    .venv\Scripts\python src\run_pipeline.py --download --postgres

Options: `--download` fetches fresh EIA, World Bank and Volve data first; `--postgres` copies the database into PostgreSQL;
`--no-report` skips the briefing (it needs Ollama and takes a few minutes). The run stops at the first failing step.
Each step can also be run alone: `download.py`, `clean.py`, `build_db.py`, `detect.py`, `load_postgres.py`, `report.py`.

Output: `data/oil_gas.db`, `data/export/*.csv`, `reports/briefing_YYYY-MM.md`.

## Tests

    .venv\Scripts\python -m pytest -q tests

31 tests cover downloading, cleaning, the database build, each detection rule, the Nigeria calculations, the PDF parser,
the number check, the PostgreSQL copy and the pipeline runner.

## Limits to know

- Nigerian monthly production covers 2025 only, from the annual report. Newer months need a source.
- The estimated oil value is barrels times the Brent monthly average, oil only. It is not government revenue.
- Volve is a Norwegian field from 2008 to 2016, used to show well-level analysis. It is not part of Nigeria's output.
- Petrol prices are survey averages from the NBS, not prices at every pump.
- A small local model can still write a dull sentence. The number check protects the figures, not the style.

## Sources and credit

- Volve production data: Equinor ASA and former Volve partners ExxonMobil Exploration & Production Norway AS and
  Bayerngas Norge AS, under the Equinor Volve data licence. The data must not be sold or presented misleadingly:
  https://cdn.equinor.com/files/h61q9gi9/global/de6532f6134b9a953f6c41bac47a0c055a3712d3.pdf
  Copy used: https://zenodo.org/records/24921750
- Nigerian production: Nigerian Upstream Petroleum Regulatory Commission (NUPRC), 2025 Annual Report.
- Prices: U.S. Energy Information Administration and the World Bank.
- Petrol prices: Nigeria National Bureau of Statistics.

This is a portfolio project, not financial or investment advice.
