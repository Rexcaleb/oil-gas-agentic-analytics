import io
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import clean


def workbook(prices):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["PREMIUM MOTOR SPIRIT AVERAGE PRICE"])
    ws.append([])
    ws.append(["State ", datetime(2026, 4, 1), datetime(2026, 5, 1), None, "Zone"])
    for name, a, b in prices:
        ws.append([name, a, b])
    ws.append(["AVERAGE", 1000, 1200])
    ws.append(["Year on Year", None, 5.0])
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def test_read_nbs():
    frame, average = clean.read_nbs("t.xlsx", workbook([("Abia", 900, 1100), ("Abuja", 1100, 1300)]))
    assert len(frame) == 4 and set(frame.state) == {"Abia", "Abuja"}
    assert frame.month.max().strftime("%Y-%m") == "2026-05" and len(average) == 2


def test_clean_nbs_full(tmp_path, monkeypatch):
    nbs = tmp_path / "raw" / "nbs"
    nbs.mkdir(parents=True)
    with zipfile.ZipFile(nbs / "r.zip", "w") as z:
        z.writestr("Fuel.xlsx", workbook([("Abia", 900, 1100), ("Abuja", 1100, 1300)]))
    monkeypatch.setattr(clean, "RAW", tmp_path / "raw")
    monkeypatch.setattr(clean, "CLEAN", tmp_path / "clean")
    (tmp_path / "clean").mkdir()
    problems = clean.clean_nbs()
    assert (tmp_path / "clean" / "pms_state_monthly.csv").exists()
    assert any("2 states, missing: none" in p for p in problems)


def test_zones_dropped_and_alias(tmp_path, monkeypatch):
    nbs = tmp_path / "raw" / "nbs"
    nbs.mkdir(parents=True)
    (nbs / "r.xlsx").write_bytes(workbook([("Nassarawa", 900, 1100), ("North West", 950, 1150)]))
    monkeypatch.setattr(clean, "RAW", tmp_path / "raw")
    monkeypatch.setattr(clean, "CLEAN", tmp_path / "clean")
    (tmp_path / "clean").mkdir()
    clean.clean_nbs()
    import pandas as pd
    states = set(pd.read_csv(tmp_path / "clean" / "pms_state_monthly.csv").state)
    assert states == {"Nasarawa"}


def test_blank_in_newer_report_keeps_older_price(tmp_path, monkeypatch):
    nbs = tmp_path / "raw" / "nbs"
    nbs.mkdir(parents=True)

    def report(months, rows):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["State", *months])
        for row in rows:
            ws.append(row)
        ws.append(["STATES WITH THE HIGHEST AVERAGE PRICES"])
        ws.append(["Zone"])
        buffer = io.BytesIO()
        wb.save(buffer)
        return buffer.getvalue()

    (nbs / "a.xlsx").write_bytes(report([datetime(2025, 11, 1), datetime(2025, 12, 1)], [["Abia", 900, 1000]]))
    (nbs / "b.xlsx").write_bytes(report([datetime(2025, 12, 1), datetime(2026, 1, 1)], [["Abia", None, 1100]]))
    monkeypatch.setattr(clean, "RAW", tmp_path / "raw")
    monkeypatch.setattr(clean, "CLEAN", tmp_path / "clean")
    (tmp_path / "clean").mkdir()
    clean.clean_nbs()
    import pandas as pd
    table = pd.read_csv(tmp_path / "clean" / "pms_state_monthly.csv")
    assert set(table.state) == {"Abia"}
    assert table.loc[table.month == "2025-12-01", "price_ngn_litre"].item() == 1000


def test_spelling_variants_are_not_duplicates(tmp_path, monkeypatch):
    nbs = tmp_path / "raw" / "nbs"
    nbs.mkdir(parents=True)

    def report(months, rows):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["State", *months])
        for row in rows:
            ws.append(row)
        buffer = io.BytesIO()
        wb.save(buffer)
        return buffer.getvalue()

    (nbs / "a.xlsx").write_bytes(report([datetime(2025, 7, 1)], [["Nassarawa", 900]]))
    (nbs / "b.xlsx").write_bytes(report([datetime(2025, 7, 1), datetime(2025, 8, 1)], [["Nasarawa", 950, 1000]]))
    monkeypatch.setattr(clean, "RAW", tmp_path / "raw")
    monkeypatch.setattr(clean, "CLEAN", tmp_path / "clean")
    (tmp_path / "clean").mkdir()
    clean.clean_nbs()
    import pandas as pd
    table = pd.read_csv(tmp_path / "clean" / "pms_state_monthly.csv")
    assert len(table[table.month == "2025-07-01"]) == 1
