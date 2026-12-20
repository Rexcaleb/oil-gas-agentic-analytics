r"""Day 6: copy the SQLite database into PostgreSQL.

Run:  .venv\Scripts\python src\load_postgres.py
Reads data\oil_gas.db (tables, flags and the view results) and writes the same
names into the PostgreSQL database. The password is read from .env and is never printed.
"""
import os
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "oil_gas.db"


def settings():
    """Connection settings from the environment or the .env file (not printed)."""
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    return {
        "host": os.environ.get("POSTGRES_HOST", "localhost"),
        "port": os.environ.get("POSTGRES_PORT", "5432"),
        "user": os.environ.get("POSTGRES_USER", "postgres"),
        "dbname": os.environ.get("POSTGRES_DB", "oil_gas"),
        "password": os.environ.get("POSTGRES_PASSWORD", ""),
    }


def sql_type(series):
    if pd.api.types.is_bool_dtype(series):
        return "BOOLEAN"
    if pd.api.types.is_integer_dtype(series):
        return "BIGINT"
    if pd.api.types.is_float_dtype(series):
        return "DOUBLE PRECISION"
    return "TEXT"


def clean_value(value):
    if pd.isna(value):
        return None
    return value.item() if hasattr(value, "item") else value


def copy_all(source, target, placeholder="%s"):
    """Copy every table and view result from `source` (sqlite3) into `target` (any DB-API connection).

    Returns a list of (name, rows copied, rows now in the target). Existing tables of the same name are replaced."""
    names = [r[0] for r in source.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    report = []
    cursor = target.cursor()
    for name in names:
        frame = pd.read_sql(f'SELECT * FROM "{name}"', source)
        columns = ", ".join(f'"{c}" {sql_type(frame[c])}' for c in frame.columns)
        cursor.execute(f'DROP TABLE IF EXISTS "{name}"')
        cursor.execute(f'CREATE TABLE "{name}" ({columns})')
        if len(frame):
            marks = ", ".join([placeholder] * len(frame.columns))
            names_sql = ", ".join(f'"{c}"' for c in frame.columns)
            rows = [tuple(clean_value(v) for v in row) for row in frame.itertuples(index=False, name=None)]
            cursor.executemany(f'INSERT INTO "{name}" ({names_sql}) VALUES ({marks})', rows)
        cursor.execute(f'SELECT COUNT(*) FROM "{name}"')
        report.append((name, len(frame), cursor.fetchone()[0]))
    target.commit()
    return report


def main(db=DB):
    if not db.exists():
        print(f"{db} not found. Run build_db.py and detect.py first.")
        return 1
    try:
        import psycopg
    except ImportError:
        print("The psycopg package is missing. Run: .venv\\Scripts\\python -m pip install \"psycopg[binary]\"")
        return 1
    cfg = settings()
    if not cfg["password"]:
        print("POSTGRES_PASSWORD is empty. Add a line POSTGRES_PASSWORD=... to the .env file.")
        return 1
    try:
        target = psycopg.connect(**cfg, connect_timeout=10)
    except Exception as error:
        first = str(error).strip().splitlines()[0] if str(error).strip() else type(error).__name__
        print(f"Could not connect to PostgreSQL at {cfg['host']}:{cfg['port']} as {cfg['user']}, database {cfg['dbname']}.")
        print(f"Reason: {first}")
        print("Check that PostgreSQL is running, the database exists, and the password in .env is right.")
        return 1
    source = sqlite3.connect(db)
    try:
        report = copy_all(source, target)
    finally:
        source.close()
        target.close()
    problems = []
    for name, expected, found in report:
        print(f"{name}: {found} rows")
        if expected != found:
            problems.append(f"{name}: {expected} rows in SQLite but {found} in PostgreSQL")
    print("\nProblems found:" if problems else f"\nNo problems found. {len(report)} tables copied to database {cfg['dbname']}.")
    for p in problems:
        print(" -", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
