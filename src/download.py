"""Day 1: download every raw source into data/raw and log what was saved.

Run from the project folder:  python src/download.py
"""
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
HEADERS = {"User-Agent": "oil-gas-portfolio-project/0.1"}

ZENODO_API = "https://zenodo.org/api/records/24921750"
NUPRC_PDF = ("https://www.nuprc.gov.ng/wp-content/uploads/2026/05/"
             "JAN-TO-APRIL-2026-PRODUCTION.pdf")
WORLD_BANK_PAGE = "https://www.worldbank.org/en/research/commodity-markets"
EIA_SERIES = {
    "brent": ("petroleum/pri/spt", "RBRTE"),
    "henry_hub": ("natural-gas/pri/fut", "RNGWHHD"),
}


def get(url, **kwargs):
    response = requests.get(url, headers=HEADERS, timeout=120, **kwargs)
    response.raise_for_status()
    return response


def save(path, content, source):
    """Write a file and add one line to the download log."""
    if not content:
        raise ValueError(f"empty download from {source}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    entry = {
        "file": path.relative_to(RAW).as_posix(),
        "source": source,
        "bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
        "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    with open(RAW / "download_log.jsonl", "a", encoding="utf-8") as log:
        log.write(json.dumps(entry) + "\n")
    print(f"  saved {entry['file']} ({len(content):,} bytes)")


def volve():
    for item in get(ZENODO_API).json()["files"]:
        url = item["links"]["self"]
        save(RAW / "volve" / Path(item["key"]).name, get(url).content, url)


def nuprc():
    content = get(NUPRC_PDF).content
    if not content.startswith(b"%PDF"):
        raise ValueError("NUPRC did not return a PDF")
    save(RAW / "nuprc" / NUPRC_PDF.rsplit("/", 1)[1], content, NUPRC_PDF)


def world_bank():
    page = get(WORLD_BANK_PAGE).text
    match = re.search(r'https://[^"\']+CMO-Historical-Data-Monthly\.xlsx', page)
    if not match:
        raise ValueError(f"monthly file link not found; download it by hand from {WORLD_BANK_PAGE}")
    url = match.group(0)
    save(RAW / "world_bank" / "monthly_prices.xlsx", get(url).content, url)


def eia_key():
    key = os.environ.get("EIA_API_KEY", "").strip()
    env_file = ROOT / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "EIA_API_KEY":
                key = value.strip().strip("\"'")
    return key


def eia():
    key = eia_key()
    if not key:
        raise ValueError("EIA_API_KEY is missing; see .env.example")
    for name, (route, series) in EIA_SERIES.items():
        url = f"https://api.eia.gov/v2/{route}/data/"
        rows, offset = [], 0
        while True:
            params = {
                "api_key": key, "frequency": "daily", "data[0]": "value",
                "facets[series][]": series, "start": "2008-01-01",
                "sort[0][column]": "period", "sort[0][direction]": "asc",
                "offset": offset, "length": 5000,
            }
            try:
                page = get(url, params=params).json()["response"]["data"]
            except requests.RequestException as error:
                # the error text contains the request URL, so hide the key
                raise ValueError(str(error).replace(key, "***")) from None
            rows += page
            offset += len(page)
            if len(page) < 5000:
                break
        if not rows:
            raise ValueError(f"EIA returned no rows for {series}")
        save(RAW / "eia" / f"{name}.json", json.dumps(rows).encode(), url)


def main():
    failed = []
    for job in (volve, nuprc, world_bank, eia):
        print(job.__name__)
        try:
            job()
        except Exception as error:  # one broken source must not stop the rest
            print(f"  FAILED: {error}")
            failed.append(job.__name__)
    if not list((RAW / "nbs").glob("*.[zpx]*")):
        print("nbs\n  manual step: put the petrol price files in data/raw/nbs (see README)")
    if failed:
        print("\nFailed: " + ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
