import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import report
from test_detect import STATES, make


def pms():
    return [{"state": s, "month": m, "price_ngn_litre": 1000.0} for s in STATES for m in ("2025-05-01", "2025-06-01")]


def test_flags(tmp_path):
    rules = make(tmp_path, pms())
    assert ("output_move", "Nigeria") in rules and ("high_deferment", "Nigeria") in rules


def test_view_and_report(tmp_path):
    make(tmp_path, pms())
    con = sqlite3.connect(tmp_path / "t.db")
    row = con.execute("SELECT oil_condensate_change_pct, est_oil_value_usd_million FROM v_nigeria_output "
                      "WHERE month = '2025-06-01'").fetchone()
    con.close()
    assert row == (round(100 * (1_470_000 / 1_630_000 - 1), 2), 3200.0)
    path, _ = report.build_report(tmp_path / "t.db", tmp_path / "r", llm=lambda p: (_ for _ in ()).throw(ConnectionError()))
    text = path.read_text(encoding="utf-8")
    assert "1,470,000 barrels a day" in text and "fell 9.8 percent" in text and "3,200 million dollars" in text


def test_final_shutdown_is_not_an_oil_drop(tmp_path):
    rules = make(tmp_path, pms(), volve_oil=(5000.0, 0.0))
    assert ("oil_drop", "F-1") not in rules
