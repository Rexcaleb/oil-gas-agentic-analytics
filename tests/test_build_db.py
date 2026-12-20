import sqlite3
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import build_db

ROOT = Path(__file__).resolve().parents[1]


def test_build(tmp_path):
    clean = tmp_path / "clean"
    clean.mkdir()
    months = ["2025-04-01", "2025-05-01", "2026-04-01", "2026-05-01"]
    pd.DataFrame([{"state": s, "month": m, "price_ngn_litre": 1000 + i * 10 + j}
                  for j, s in enumerate(["Abia", "Abuja"]) for i, m in enumerate(months)]
                 ).to_csv(clean / "pms_state_monthly.csv", index=False)
    pd.DataFrame({"name": "brent", "date": pd.date_range("2025-05-01", periods=20).strftime("%Y-%m-%d"),
                  "value": 70.0}).to_csv(clean / "eia_prices_daily.csv", index=False)
    pd.DataFrame({"date": ["2014-04-07", "2014-04-08"], "well": "F-1", "on_stream_hrs": [24, 12],
                  "oil_sm3": [10, 5], "flow_kind": "production"}).to_csv(clean / "volve_daily.csv", index=False)
    pd.DataFrame({"well": "F-1", "year": [2014, 2014], "month": [4, 5], "oil_sm3": [100.0, 80.0],
                  "gas_sm3": 1, "water_sm3": 0, "on_stream_hrs": 200}).to_csv(clean / "volve_monthly.csv", index=False)
    pd.DataFrame({"month": ["2025-05-01"], "commodity": "Crude oil, Brent", "unit": "$/bbl",
                  "price": [64.0]}).to_csv(clean / "worldbank_prices_monthly.csv", index=False)
    problems = build_db.build(clean, tmp_path / "t.db", tmp_path / "out", ROOT / "sql" / "views.sql")
    con = sqlite3.connect(tmp_path / "t.db")
    change = con.execute("SELECT change_vs_prev_month_pct, change_vs_year_ago_pct FROM v_pms_state_changes "
                         "WHERE state='Abia' AND month='2026-05-01'").fetchone()
    assert change == (round(100 * (1030 / 1020 - 1), 2), round(100 * (1030 / 1010 - 1), 2))
    assert con.execute("SELECT oil_change_pct FROM v_volve_well_monthly WHERE month='2014-05-01'").fetchone()[0] == -20.0
    assert con.execute("SELECT days_not_full FROM v_volve_downtime").fetchone()[0] == 1
    assert con.execute("SELECT avg_usd_per_barrel FROM v_brent_monthly").fetchone()[0] == 70.0
    assert (tmp_path / "out" / "v_pms_national.csv").exists()
    assert any("2 states" in p or "states instead of 37" in p for p in problems)
