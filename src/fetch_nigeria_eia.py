r"""Plan B for Nigerian crude output: the EIA international data (same free key as before).

Run:  .venv\Scripts\python src\fetch_nigeria_eia.py
Saves data\raw\eia\nigeria_production.json when it finds monthly rows. If it finds nothing, it prints
what the EIA service offers, so the query can be corrected.
"""
import json
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from download import RAW, eia_key, get  # noqa: E402

BASE = "https://api.eia.gov/v2/international/"


def call(url, key, params):
    try:
        return get(url, params={"api_key": key, **params}).json()["response"]
    except requests.RequestException as error:
        raise SystemExit("EIA request failed: " + str(error).replace(key, "***")) from None


def main():
    key = eia_key()
    if not key:
        raise SystemExit("EIA_API_KEY is missing; see .env.example")
    params = {"frequency": "monthly", "data[0]": "value", "facets[countryRegionId][]": "NGA",
              "facets[activityId][]": "1", "sort[0][column]": "period", "sort[0][direction]": "asc",
              "start": "2015-01", "length": 5000}
    rows = call(BASE + "data/", key, params).get("data", [])
    if not rows:
        print("No monthly rows for Nigeria. What the service offers:")
        print(" frequencies:", [f["id"] for f in call(BASE, key, {}).get("frequency", [])])
        products = call(BASE + "facet/productId", key, {}).get("facets", [])
        print(" products:", "; ".join(f"{p['id']}={p['name']}" for p in products[:40]))
        return 1
    seen = sorted({(r.get("productName"), r.get("unit")) for r in rows}, key=str)
    print(f"{len(rows)} rows, {rows[0]['period']} to {rows[-1]['period']}")
    print("series found (product, unit):")
    for item in seen:
        print("  ", item)
    (RAW / "eia").mkdir(parents=True, exist_ok=True)
    (RAW / "eia" / "nigeria_production.json").write_text(json.dumps(rows), encoding="utf-8")
    print("Saved data/raw/eia/nigeria_production.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
