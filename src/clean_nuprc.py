r"""Nigerian production from the NUPRC annual report PDF(s) in data\raw\nuprc.

Reads "Table 13: <year> Monthly Reconciled Production" (oil and condensate, barrels and barrels a day) and
"Table 14: Annual Deferred Production in <year>" and writes data\clean\nuprc_national_monthly.csv.
Run on its own:  .venv\Scripts\python src\clean_nuprc.py   (clean.py also runs it)
"""
import calendar
import re
import sys
from pathlib import Path

import pandas as pd
import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
RAW, CLEAN = ROOT / "data" / "raw" / "nuprc", ROOT / "data" / "clean"
MONTHS = list(calendar.month_name)[1:]
NUM = r"\d{1,3}(?:,\d{3})+"
PRODUCTION = re.compile(rf"^({'|'.join(MONTHS)})\s+((?:{NUM}\s+){{5}}{NUM})\s*$")
TOTAL = re.compile(rf"^Total\s+((?:{NUM}\s+){{5}}{NUM})\s*$")
DEFERRED = re.compile(rf"^(JAN|FEB|MAR|APR|MAY|JUN|JULY|AUGUST|SEPT|OCT|NOV|DEC)\.?\s+({NUM})\b")
ABBR = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6, "JULY": 7, "AUGUST": 8,
        "SEPT": 9, "OCT": 10, "NOV": 11, "DEC": 12}
COLS = ["oil_bbl", "condensate_bbl", "oil_condensate_bbl", "oil_bpd", "condensate_bpd", "oil_condensate_bpd"]


def to_int(text):
    return int(text.replace(",", ""))


def parse_pages(texts):
    """texts: the text of each page. Returns (table, problems)."""
    problems, rows = [], {}
    for i, text in enumerate(texts):
        head = re.search(r"(\d{4}) Monthly Reconciled Production", text)
        if not head:
            continue
        year, totals = int(head.group(1)), None
        for line in text.splitlines():
            line = line.strip()
            m = PRODUCTION.match(line)
            if m:
                values = [to_int(v) for v in m.group(2).split()]
                rows[(year, MONTHS.index(m.group(1)) + 1)] = dict(zip(COLS, values))
            t = TOTAL.match(line)
            if t:
                totals = [to_int(v) for v in t.group(1).split()]
        found = [k for k in rows if k[0] == year]
        if len(found) != 12:
            problems.append(f"{year}: found {len(found)} months of production instead of 12")
        if totals:
            for col, stated in list(zip(COLS, totals))[:3]:
                actual = sum(rows[k][col] for k in found)
                if abs(actual - stated) > max(50, stated * 0.0001):
                    problems.append(f"{year}: monthly {col} adds up to {actual:,} but the table total says {stated:,}")
        # deferred production: this page and the next two
        stated_avg, deferred = None, {}
        for later in texts[i + 1:i + 4]:
            if "Deferred" not in later:
                continue
            for line in later.splitlines():
                d = DEFERRED.match(line.strip())
                if d:
                    deferred.setdefault((year, ABBR[d.group(1)]), to_int(d.group(2)))
                a = re.match(rf"^Annual Average\s+({NUM})", line.strip())
                if a:
                    stated_avg = to_int(a.group(1))
        for key, value in deferred.items():
            if key in rows:
                rows[key]["deferred_bpd"] = value
        if len(deferred) != 12:
            problems.append(f"{year}: found deferred production for {len(deferred)} months instead of 12")
        elif stated_avg and abs(sum(deferred.values()) / 12 - stated_avg) / stated_avg > 0.01:
            problems.append(f"{year}: deferred months average {sum(deferred.values()) / 12:,.0f} vs stated {stated_avg:,}")
    table = pd.DataFrame([{"month": f"{y:04d}-{m:02d}-01", **v} for (y, m), v in sorted(rows.items())])
    for r in table.itertuples():
        y, m = int(r.month[:4]), int(r.month[5:7])
        days = calendar.monthrange(y, m)[1]
        if abs(r.oil_bbl + r.condensate_bbl - r.oil_condensate_bbl) > 5:
            problems.append(f"{r.month[:7]}: oil plus condensate barrels do not add up")
        if abs(r.oil_bbl / days - r.oil_bpd) > 2 or abs(r.oil_condensate_bbl / days - r.oil_condensate_bpd) > 2:
            problems.append(f"{r.month[:7]}: barrels a day do not match barrels divided by {days} days")
    return table, problems


def clean_nuprc(raw=RAW, clean=CLEAN):
    pdfs = sorted(raw.glob("*.pdf")) if raw.exists() else []
    if not pdfs:
        return [f"nuprc: no PDF found in {raw}"]
    tables, problems = [], []
    for path in pdfs:
        with pdfplumber.open(path) as pdf:
            texts = [page.extract_text() or "" for page in pdf.pages]
        table, found = parse_pages(texts)
        problems += [f"{path.name}: {p}" for p in found]
        if table.empty:
            problems.append(f"{path.name}: no production table found")
            continue
        table["source_file"] = path.name
        tables.append(table)
    if not tables:
        return problems
    out = pd.concat(tables).drop_duplicates("month", keep="last").sort_values("month")
    clean.mkdir(parents=True, exist_ok=True)
    out.to_csv(clean / "nuprc_national_monthly.csv", index=False)
    print(f"nuprc: {len(out)} months, {out.month.min()[:7]} to {out.month.max()[:7]}")
    return problems


if __name__ == "__main__":
    issues = clean_nuprc()
    print("\nProblems:" if issues else "\nNo problems found.")
    for line in issues:
        print(" -", line)
    sys.exit(0)
