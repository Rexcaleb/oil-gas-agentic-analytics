r"""Day 2: turn raw files into tidy tables in data/clean.

Run:  .venv\Scripts\python src\clean.py
Cleans the NBS petrol prices, EIA prices, World Bank monthly prices and Volve production.
Nigerian crude production (NUPRC PDF) comes next.
"""
import io
import json
import sys
import zipfile
from pathlib import Path

import pandas as pd
from clean_nuprc import clean_nuprc

ROOT = Path(__file__).resolve().parents[1]
RAW, CLEAN = ROOT / "data" / "raw", ROOT / "data" / "clean"
ZONES = {"north central", "north east", "north west", "south east", "south south", "south west"}
SKIP = {"average", "year on year", "month on month", "yoy", "mom"} | ZONES
ALIASES = {"Nassarawa": "Nasarawa"}


def nbs_workbooks():
    """Yield (name, bytes) for every Excel file in data/raw/nbs, inside ZIPs or not."""
    for path in sorted((RAW / "nbs").glob("*")):
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as z:
                for name in z.namelist():
                    if name.lower().endswith((".xlsx", ".xlsm")) and not name.startswith("__MACOSX"):
                        yield f"{path.name}/{name}", z.read(name)
        elif path.suffix.lower() in (".xlsx", ".xlsm"):
            yield path.name, path.read_bytes()


def read_nbs(name, data):
    """One report -> rows of state, month, price (naira per litre), plus its national average."""
    sheet = pd.read_excel(io.BytesIO(data), header=None)
    first = sheet.iloc[:, 0].astype(str).str.strip().str.lower()
    hits = first[first == "state"]
    if hits.empty:
        raise ValueError("no 'State' header row found")
    head = hits.index[0]
    months = {}
    for col in range(1, sheet.shape[1]):
        stamp = pd.to_datetime(sheet.iat[head, col], errors="coerce")
        if pd.notna(stamp):
            months[col] = stamp.to_period("M").to_timestamp()
    if not months:
        raise ValueError("no month columns found in the header row")
    rows, average = [], {}
    for r in range(head + 1, len(sheet)):
        label = str(sheet.iat[r, 0]).strip()
        if label in ("", "nan"):
            continue
        if label.lower() == "average":
            average = {m: sheet.iat[r, c] for c, m in months.items()}
        low = label.lower()
        if low in SKIP or low == "zone" or low.startswith("states with"):
            continue
        for col, month in months.items():
            rows.append({"state": label, "month": month, "price_ngn_litre": sheet.iat[r, col],
                         "report": max(months.values()), "source_file": name})
    return pd.DataFrame(rows), average


def clean_nbs():
    frames, problems = [], []
    for name, data in nbs_workbooks():
        try:
            frame, average = read_nbs(name, data)
        except Exception as error:
            problems.append(f"{name}: {error}")
            continue
        frame["price_ngn_litre"] = pd.to_numeric(frame["price_ngn_litre"], errors="coerce")
        # check: the report's own national average should match the mean of its states
        for month, stated in average.items():
            mean = frame.loc[frame.month == month, "price_ngn_litre"].mean()
            if pd.notna(stated) and abs(mean - float(stated)) > 5:
                problems.append(f"{name}: {month:%Y-%m} average {float(stated):.1f} vs states {mean:.1f}")
        frames.append(frame)
    if not frames:
        raise SystemExit("No NBS Excel files could be read:\n" + "\n".join(problems))
    table = pd.concat(frames)
    # a blank in a newer report must not hide a real price from an older one
    table = table.dropna(subset=["price_ngn_litre"])
    # fix names before removing duplicates, so Nassarawa and Nasarawa count as one state
    table["state"] = table["state"].str.replace(r"\s+", " ", regex=True).str.strip().replace(ALIASES)
    # a month appears in several reports (the newest report's value wins)
    table = table.sort_values(["report", "state", "month"]).drop_duplicates(["state", "month"], keep="last")
    table["state"] = table["state"].str.replace(r"\s+", " ", regex=True).str.strip().replace(ALIASES)
    bad = table[~table.price_ngn_litre.between(300, 5000)]
    if len(bad):
        bad.to_csv(CLEAN / "pms_rejected.csv", index=False)
        problems.append(f"{len(bad)} prices outside 300-5000 naira were removed (see data/clean/pms_rejected.csv)")
        table = table.drop(bad.index)
    # the newest report's names are the reference list
    newest = table.loc[table.report == table.report.max(), "state"].unique()
    odd = table[~table.state.isin(newest)]
    if len(odd):
        names = odd.groupby("state").source_file.agg(lambda f: ", ".join(sorted(set(f)))[:70])
        problems += [f"name not in the newest report: '{n}' ({f})" for n, f in names.items()]
    counts = table.groupby("month").state.nunique()
    for month, n in counts.items():
        have = set(table.loc[table.month == month, "state"])
        missing = sorted(set(newest) - have)
        if n != 37 or missing:
            problems.append(f"{month:%Y-%m}: {n} states, missing: {', '.join(missing) or 'none'}")
    table.sort_values(["month", "state"]).to_csv(CLEAN / "pms_state_monthly.csv", index=False)
    print(f"nbs: {len(table)} rows, {counts.index.min():%b %Y} to {counts.index.max():%b %Y}, "
          f"{table.state.nunique()} states")
    return problems


def clean_eia():
    out = []
    for path in sorted((RAW / "eia").glob("*.json")):
        rows = json.loads(path.read_text(encoding="utf-8"))
        frame = pd.DataFrame(rows)
        frame["date"] = pd.to_datetime(frame["period"])
        frame["value"] = pd.to_numeric(frame["value"], errors="coerce")
        frame = frame.dropna(subset=["value"]).drop_duplicates("date")
        frame.insert(0, "name", path.stem)
        out.append(frame[["name", "date", "value"] + [c for c in ("units",) if c in frame]])
        print(f"eia {path.stem}: {len(frame)} rows, {frame.date.min():%Y-%m-%d} to {frame.date.max():%Y-%m-%d}")
    if out:
        pd.concat(out).to_csv(CLEAN / "eia_prices_daily.csv", index=False)


def clean_volve():
    problems = []
    archive = next(iter((RAW / "volve").glob("*.zip")), None)
    if archive is None:
        return ["volve: zip not found in data/raw/volve"]
    with zipfile.ZipFile(archive) as z:
        def load(suffix):
            name = next(n for n in z.namelist() if n.endswith(suffix))
            return pd.read_parquet(io.BytesIO(z.read(name))).drop(columns="row")

        # the real column names sit in the first data row of each file
        d = load("Daily_Production_Data.parquet")
        d.columns = d.iloc[0].astype(str).str.strip()
        d = d.iloc[1:].replace("NULL", pd.NA)
        daily = pd.DataFrame({
            "date": pd.to_datetime(d["DATEPRD"], errors="coerce"),
            "well": d["NPD_WELL_BORE_NAME"].astype(str).str.strip(),
            "on_stream_hrs": pd.to_numeric(d["ON_STREAM_HRS"], errors="coerce"),
            "oil_sm3": pd.to_numeric(d["BORE_OIL_VOL"], errors="coerce"),
            "gas_sm3": pd.to_numeric(d["BORE_GAS_VOL"], errors="coerce"),
            "water_sm3": pd.to_numeric(d["BORE_WAT_VOL"], errors="coerce"),
            "water_injected_sm3": pd.to_numeric(d["BORE_WI_VOL"], errors="coerce"),
            "flow_kind": d["FLOW_KIND"], "well_type": d["WELL_TYPE"],
        }).dropna(subset=["date"])
        before = len(daily)
        daily = daily.drop_duplicates(["date", "well", "flow_kind"])
        if len(daily) < before:
            problems.append(f"volve daily: {before - len(daily)} duplicate rows removed")
        daily.sort_values(["well", "date"]).to_csv(CLEAN / "volve_daily.csv", index=False)

        m = load("Monthly_Production_Data.parquet").iloc[2:].replace("NULL", pd.NA)
        m.columns = ["well", "npd_code", "year", "month", "on_stream_hrs", "oil_sm3", "gas_sm3",
                     "water_sm3", "gas_injected_sm3", "water_injected_sm3"]
        for col in m.columns[1:]:
            m[col] = pd.to_numeric(m[col], errors="coerce")
        m["well"] = m["well"].astype(str).str.strip()
        m = m.dropna(subset=["year", "month"])
        m.to_csv(CLEAN / "volve_monthly.csv", index=False)

    wells = daily.well.nunique()
    print(f"volve: {len(daily)} daily rows, {len(m)} monthly rows, {wells} wells, "
          f"{daily.date.min():%Y-%m-%d} to {daily.date.max():%Y-%m-%d}")
    # check: daily and monthly oil should tell the same story
    a, b = daily.oil_sm3.sum(), m.oil_sm3.sum()
    if b and abs(a - b) / b > 0.02:
        problems.append(f"volve: total oil differs, daily {a:,.0f} vs monthly {b:,.0f} Sm3")
    return problems


def clean_world_bank():
    path = RAW / "world_bank" / "monthly_prices.xlsx"
    if not path.exists():
        return ["world bank: monthly_prices.xlsx not found"]
    sheet = pd.read_excel(path, sheet_name="Monthly Prices", header=None)
    names, units = sheet.iloc[4], sheet.iloc[5]
    keep = [c for c in range(1, sheet.shape[1])
            if isinstance(names[c], str) and (names[c].lower().startswith("crude oil")
                                              or "natural gas" in names[c].lower())]
    body = sheet.iloc[6:]
    period = body[0].astype(str).str.extract(r"^(\d{4})M(\d{2})$")
    ok = period.notna().all(axis=1)
    month = pd.to_datetime(period[ok][0] + "-" + period[ok][1] + "-01")
    long = []
    for c in keep:
        values = pd.to_numeric(body.loc[ok, c], errors="coerce")  # the file marks gaps with a dash or dots
        long.append(pd.DataFrame({"month": month, "commodity": names[c].strip(),
                                  "unit": str(units[c]).strip("() "), "price": values}).dropna())
    table = pd.concat(long).sort_values(["commodity", "month"])
    table.to_csv(CLEAN / "worldbank_prices_monthly.csv", index=False)
    print(f"world bank: {len(table)} rows, {table.commodity.nunique()} series "
          f"({', '.join(sorted(table.commodity.unique()))}), {table.month.min():%Y-%m} to {table.month.max():%Y-%m}")
    problems = []
    # check: World Bank Brent should match the average of EIA daily Brent
    eia_file = CLEAN / "eia_prices_daily.csv"
    if eia_file.exists():
        e = pd.read_csv(eia_file, parse_dates=["date"])
        e = e[e.name == "brent"]
        monthly = e.groupby(e.date.dt.to_period("M").dt.to_timestamp()).value.agg(["mean", "count"])
        wb = table[table.commodity == "Crude oil, Brent"].set_index("month").price
        both = monthly[monthly["count"] >= 15].join(wb, how="inner")
        diff = ((both["mean"] - both["price"]).abs() / both["price"]) if len(both) else both["price"]
        gap = diff.max() if len(both) else 0
        print(f"check: Brent, EIA daily average vs World Bank, largest monthly gap {gap:.1%} over {len(both)} months")
        if len(both) and gap > 0.03:
            worst = diff.sort_values(ascending=False).head(5)
            problems.append(f"Brent: {(diff > 0.03).sum()} of {len(both)} months differ by more than 3%; median gap {diff.median():.1%}")
            for month, value in worst.items():
                problems.append(f"  Brent {month:%Y-%m}: EIA average {both.loc[month, 'mean']:.2f} vs World Bank {both.loc[month, 'price']:.2f} ({value:.1%})")
    return problems


def main():
    CLEAN.mkdir(parents=True, exist_ok=True)
    problems = []
    for step in (clean_nbs, clean_eia, clean_volve, clean_world_bank, clean_nuprc):
        try:
            problems += step() or []
        except Exception as error:  # one broken source must not stop the others
            problems.append(f"{step.__name__} failed: {error}")
    (CLEAN / "clean_report.txt").write_text("\n".join(problems) or "no problems", encoding="utf-8")
    print("\nProblems:" if problems else "\nNo problems found.")
    for line in problems:
        print(" -", line)


if __name__ == "__main__":
    sys.exit(main())
