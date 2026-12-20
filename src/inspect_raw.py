r"""Prints what is inside the files I have not seen yet, so the cleaning code can be written for them.

Run:  .venv\Scripts\python src\inspect_raw.py
Then send me the text it prints (or data\clean\inspect.txt).
"""
import io
import zipfile
from pathlib import Path

import pandas as pd
import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
RAW, CLEAN = ROOT / "data" / "raw", ROOT / "data" / "clean"
lines = []


def say(text=""):
    print(text)
    lines.append(str(text))


def show(title, fn):
    say(f"\n===== {title} =====")
    try:
        fn()
    except Exception as error:
        say(f"could not read: {error}")


def volve():
    for z in (RAW / "volve").glob("*.zip"):
        with zipfile.ZipFile(z) as archive:
            for name in archive.namelist():
                say(f"file: {name}")
                if name.endswith(".parquet"):
                    frame = pd.read_parquet(io.BytesIO(archive.read(name)))
                    say(f"  {frame.shape}  columns: {list(frame.columns)}")
                    say(frame.head(3).to_string(max_colwidth=20))


def world_bank():
    path = RAW / "world_bank" / "monthly_prices.xlsx"
    book = pd.ExcelFile(path)
    say(f"sheets: {book.sheet_names}")
    for sheet in book.sheet_names[:3]:
        say(f"-- {sheet}")
        say(pd.read_excel(path, sheet_name=sheet, header=None, nrows=8).iloc[:, :8].to_string(max_colwidth=22))


def nuprc():
    for path in (RAW / "nuprc").glob("*.pdf"):
        with pdfplumber.open(path) as pdf:
            say(f"{path.name}: {len(pdf.pages)} pages")
            for number in (0, len(pdf.pages) - 1):
                say(f"-- page {number + 1}, first 25 lines")
                say("\n".join((pdf.pages[number].extract_text() or "").splitlines()[:25]))


def eia():
    for path in (RAW / "eia").glob("*.json"):
        say(f"{path.name}: {path.read_bytes()[:300].decode('utf-8', 'replace')}")


def main():
    CLEAN.mkdir(parents=True, exist_ok=True)
    for title, fn in (("VOLVE", volve), ("WORLD BANK", world_bank), ("NUPRC", nuprc), ("EIA", eia)):
        show(title, fn)
    (CLEAN / "inspect.txt").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
