import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import build_db
import detect

ROOT = Path(__file__).resolve().parents[1]
STATES = [f"S{i}" for i in range(10)]


def make(tmp_path, pms, volve_oil=(5000.0, 2000.0, 1500.0)):
    clean = tmp_path / "clean"
    clean.mkdir()
    pd.DataFrame(pms).to_csv(clean / "pms_state_monthly.csv", index=False)
    brent = [("2025-05-%02d" % d, 60.0) for d in range(1, 21)] + [("2025-06-%02d" % d, 80.0) for d in range(1, 21)]
    pd.DataFrame(brent, columns=["date", "value"]).assign(name="brent").to_csv(clean / "eia_prices_daily.csv", index=False)
    pd.DataFrame({"date": ["2014-04-07"] * 3, "well": "F-1", "on_stream_hrs": [10.0, 12.0, 24.0],
                  "oil_sm3": 1, "flow_kind": "production"}).to_csv(clean / "volve_daily.csv", index=False)
    pd.DataFrame({"well": "F-1", "year": 2014, "month": list(range(4, 4 + len(volve_oil))), "oil_sm3": list(volve_oil), "gas_sm3": 1,
                  "water_sm3": 0, "on_stream_hrs": 200}).to_csv(clean / "volve_monthly.csv", index=False)
    pd.DataFrame({"month": ["2025-05-01"], "commodity": "Crude oil, Brent", "unit": "$/bbl",
                  "price": [60.0]}).to_csv(clean / "worldbank_prices_monthly.csv", index=False)
    pd.DataFrame({"month": ["2025-05-01", "2025-06-01"], "oil_bbl": [46_000_000, 40_000_000],
                  "oil_bpd": [1_480_000, 1_330_000], "condensate_bpd": [150_000, 140_000],
                  "oil_condensate_bpd": [1_630_000, 1_470_000], "deferred_bpd": [100_000, 160_000]}
                 ).to_csv(clean / "nuprc_national_monthly.csv", index=False)
    build_db.build(clean, tmp_path / "t.db", tmp_path / "out", ROOT / "sql" / "views.sql")
    return set(map(tuple, detect.detect(tmp_path / "t.db", tmp_path / "out")[["rule", "entity"]].values))


def test_one_state_stands_out(tmp_path):
    pms = [{"state": s, "month": m, "price_ngn_litre": 1500.0 if (s == "S0" and m == "2025-06-01") else 1000.0}
           for s in STATES for m in ("2025-05-01", "2025-06-01")]
    rules = make(tmp_path, pms)
    assert ("state_diverges_from_national", "S0") in rules
    assert ("state_diverges_from_national", "S1") not in rules
    assert not any(r == "national_price_move" for r, _ in rules)
    assert ("monthly_move", "Brent") in rules
    assert ("oil_drop", "F-1") in rules
    assert ("high_downtime", "F-1") in rules


def test_nationwide_move_is_one_flag(tmp_path):
    pms = [{"state": s, "month": m, "price_ngn_litre": 1150.0 if m == "2025-06-01" else 1000.0}
           for s in STATES for m in ("2025-05-01", "2025-06-01")]
    rules = make(tmp_path, pms)
    assert ("national_price_move", "Nigeria") in rules
    assert not any(r == "state_diverges_from_national" for r, _ in rules)
