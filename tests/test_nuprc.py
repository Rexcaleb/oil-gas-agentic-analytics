import calendar
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import clean_nuprc as c

def test_parse_real_looking_text():
    lines = ["Table 13: 2025 Monthly Reconciled Production"]
    for i, name in enumerate(c.MONTHS, 1):
        days = calendar.monthrange(2025, i)[1]
        oil, cond = 3_100_000, 310_000
        lines.append(f"{name} {oil:,} {cond:,} {oil + cond:,} {round(oil / days):,} {round(cond / days):,} {round((oil + cond) / days):,}")
    lines.append(f"Total {12 * 3_100_000:,} {12 * 310_000:,} {12 * 3_410_000:,} 100,000 10,000 110,000")
    deferred = ["Table 14: Annual Deferred Production in 2025", "Deferred", "Month Vol. (Bpd) Reason For Deferment"]
    for abbr in ["JAN", "FEB", "MAR", "APR.", "MAY", "JUN", "JULY", "AUGUST", "SEPT.", "OCT.", "NOV.", "DEC."]:
        deferred.append(f"{abbr} 100,000 pipeline outages")
    deferred.append("Annual Average 100,000")
    table, problems = c.parse_pages(["\n".join(lines), "\n".join(deferred)])
    assert problems == []
    assert len(table) == 12 and table.deferred_bpd.eq(100000).all()
    assert table.loc[0, "month"] == "2025-01-01" and table.loc[0, "oil_bpd"] == round(3_100_000 / 31)


def test_flags_bad_totals():
    lines = ["Table 13: 2025 Monthly Reconciled Production", "January 3,100,000 310,000 3,410,000 100,000 10,000 110,000",
             "Total 9,999,999 310,000 3,410,000 100,000 10,000 110,000"]
    table, problems = c.parse_pages(["\n".join(lines)])
    assert any("found 1 months" in p for p in problems)
    assert any("adds up to" in p for p in problems)


def test_no_pdf(tmp_path):
    assert "no PDF found" in c.clean_nuprc(tmp_path / "none", tmp_path)[0]
