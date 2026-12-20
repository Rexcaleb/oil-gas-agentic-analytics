import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pandas as pd
import report
from test_detect import STATES, make


def setup(tmp_path):
    pms = [{"state": s, "month": m, "price_ngn_litre": 1500.0 if (s == "S0" and m == "2025-06-01") else 1000.0}
           for s in STATES for m in ("2025-05-01", "2025-06-01")]
    make(tmp_path, pms)
    return tmp_path / "t.db"


def facts_of(db):
    import sqlite3
    con = sqlite3.connect(db)
    try:
        return report.gather_facts(con)
    finally:
        con.close()


def test_facts(tmp_path):
    month, facts = facts_of(setup(tmp_path))
    text = " ".join(facts)
    assert month == "2025-06-01" and "June 2025" in text
    assert "1,050 naira per litre" in text and "rose 5.0 percent from May 2025" in text
    assert "S0 at 1,500" in text and "Brent crude averaged 80.00" in text


def test_number_check(tmp_path):
    _, facts = facts_of(setup(tmp_path))
    assert report.wrong_numbers("Prices averaged 1,050 naira, up 5.0%", facts) == []
    assert report.wrong_numbers("Prices averaged 9,999 naira", facts) == ["9,999"]


def echo_facts(prompt):
    return prompt.split("Facts:\n", 1)[1].split("\n\n")[0]


def test_accepts_faithful_text(tmp_path):
    db = setup(tmp_path)
    path, method = report.build_report(db, tmp_path / "r", llm=echo_facts)
    assert method.startswith("Every section was written by") and path.exists()
    assert "## Petrol prices (data for June 2025)" in path.read_text(encoding="utf-8")
    text = path.read_text(encoding="utf-8")
    assert "It is not government revenue." in text and "not part of Nigeria's output" in text


def test_rejects_invented_numbers_then_falls_back(tmp_path):
    db = setup(tmp_path)
    calls = []
    path, method = report.build_report(db, tmp_path / "r", llm=lambda p: calls.append(p) or "Petrol hit 12,345 naira")
    assert len(calls) % 2 == 0 and any("12,345" in c for c in calls[1::2])
    assert method.startswith("Template used for every section")
    assert "- In June 2025" in path.read_text(encoding="utf-8")


def test_one_bad_section_does_not_spoil_the_rest(tmp_path):
    db = setup(tmp_path)

    def mixed(prompt):
        return "Brent hit 12,345" if '"Oil prices"' in prompt else echo_facts(prompt)

    path, method = report.build_report(db, tmp_path / "r", llm=mixed)
    assert "sections were written by" in method and "Oil prices: the model's text contained numbers" in method
    assert "- Brent crude averaged 80.00" in path.read_text(encoding="utf-8")


def test_falls_back_when_model_unreachable(tmp_path):
    db = setup(tmp_path)
    calls = []

    def broken(prompt):
        calls.append(prompt)
        raise ConnectionError("no ollama")

    path, method = report.build_report(db, tmp_path / "r", llm=broken)
    assert "could not be reached" in method and path.exists() and len(calls) == 1
