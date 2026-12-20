r"""Day 3: load the clean tables into one SQLite file, add the views and run checks.

Run:  .venv\Scripts\python src\build_db.py
Makes data\oil_gas.db and exports every view to data\export\*.csv for Power BI.
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
DB = ROOT / "data" / "oil_gas.db"
EXPORT = ROOT / "data" / "export"
VIEWS = ROOT / "sql" / "views.sql"
TABLES = {  # table name -> clean csv
    "pms_state_monthly": "pms_state_monthly.csv",
    "eia_prices_daily": "eia_prices_daily.csv",
    "volve_daily": "volve_daily.csv",
    "volve_monthly": "volve_monthly.csv",
    "worldbank_prices_monthly": "worldbank_prices_monthly.csv",
    "nuprc_national_monthly": "nuprc_national_monthly.csv",
}


def build(clean=CLEAN, db=DB, export=EXPORT, views=VIEWS):
    problems = []
    db.parent.mkdir(parents=True, exist_ok=True)
    export.mkdir(parents=True, exist_ok=True)
    if db.exists():
        db.unlink()
    con = sqlite3.connect(db)
    try:
        for table, name in TABLES.items():
            path = clean / name
            if not path.exists():
                problems.append(f"{name} not found; run clean.py first")
                continue
            frame = pd.read_csv(path)
            frame.to_sql(table, con, index=False)
            stored = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            if stored != len(frame):
                problems.append(f"{table}: {len(frame)} rows in the csv but {stored} in the database")
            print(f"{table}: {stored} rows")
        con.executescript(views.read_text(encoding="utf-8"))
        names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='view' ORDER BY name")]
        for view in names:
            try:
                frame = pd.read_sql(f"SELECT * FROM {view}", con)
            except Exception as error:  # a view whose table is missing
                problems.append(f"{view}: {error}")
                continue
            if frame.empty:
                problems.append(f"{view} returned no rows")
            frame.to_csv(export / f"{view}.csv", index=False)
            print(f"view {view}: {len(frame)} rows")
        # checks that mean something
        if "pms_state_monthly" in TABLES:
            try:
                wrong = con.execute("SELECT month, states_reported FROM v_pms_national "
                                    "WHERE states_reported <> 37").fetchall()
                problems += [f"petrol prices {m}: {n} states instead of 37" for m, n in wrong]
            except sqlite3.Error as error:
                problems.append(f"petrol check failed: {error}")
    finally:
        con.close()
    print("\nProblems:" if problems else "\nNo problems found.")
    for line in problems:
        print(" -", line)
    return problems


if __name__ == "__main__":
    sys.exit(1 if build() else 0)
