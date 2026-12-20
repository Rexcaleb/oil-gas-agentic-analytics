r"""Day 4: flag unusual changes. The rules are plain thresholds so every flag can be explained.

Run:  .venv\Scripts\python src\detect.py
Reads data\oil_gas.db, writes the table `flags` and data\export\flags.csv.
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "oil_gas.db"
EXPORT = ROOT / "data" / "export"

PETROL_NATIONAL_PCT = 10    # the national average price moves this much in one month
PETROL_DIVERGE_PTS = 8      # a state moves this many percentage points differently from the national average
PETROL_GAP_PCT = 15         # a state is this far above or below the national average
BRENT_MOVE_PCT = 15         # Brent monthly average moves this much
BRENT_MIN_DAYS = 15         # ignore part-months
NIGERIA_MOVE_PCT = 5        # Nigeria oil plus condensate (barrels a day) moves this much in a month
NIGERIA_DEFERRED_BPD = 150000  # deferred production (barrels a day) reaches this level
OIL_DROP_PCT = -30          # a well's monthly oil falls this much
OIL_MIN_PREVIOUS_SM3 = 1000  # ...from at least this much, to skip noise from tiny volumes
DOWNTIME_SHARE = 0.5        # share of days a well was not on stream for the full 24 hours

COLUMNS = ["source", "entity", "month", "rule", "value", "threshold", "detail"]


def rows(source, frame, entity, rule, value, threshold, detail):
    out = pd.DataFrame({"source": source, "entity": frame[entity], "month": frame["month"], "rule": rule,
                        "value": frame[value].round(2), "threshold": threshold,
                        "detail": frame.apply(detail, axis=1)})
    return out[COLUMNS]


def detect(db=DB, export=EXPORT):
    con = sqlite3.connect(db)
    found = []
    try:
        ch = pd.read_sql("SELECT * FROM v_pms_state_changes", con)
        nat = pd.read_sql("SELECT month, avg_price_ngn_litre FROM v_pms_national", con)

        nat = nat.sort_values("month")
        nat["prev"] = nat.avg_price_ngn_litre.shift()
        nat["national_change_pct"] = 100 * (nat.avg_price_ngn_litre / nat.prev - 1)
        move = nat[nat.national_change_pct.abs() >= PETROL_NATIONAL_PCT].copy()
        move["entity"] = "Nigeria"
        found.append(rows("petrol", move, "entity", "national_price_move", "national_change_pct", PETROL_NATIONAL_PCT,
                          lambda r: f"Nigeria's average petrol price moved {r.national_change_pct:+.1f}% to "
                                    f"{r.avg_price_ngn_litre:,.0f} naira per litre (was {r.prev:,.0f})"))

        div = ch.merge(nat[["month", "national_change_pct"]], on="month")
        div["diverge_pts"] = div.change_vs_prev_month_pct - div.national_change_pct
        div = div[div.diverge_pts.abs() >= PETROL_DIVERGE_PTS]
        found.append(rows("petrol", div, "state", "state_diverges_from_national", "diverge_pts", PETROL_DIVERGE_PTS,
                          lambda r: f"{r.state} petrol moved {r.change_vs_prev_month_pct:+.1f}% while the national "
                                    f"average moved {r.national_change_pct:+.1f}%"))

        gap = ch.merge(nat, on="month")
        gap["gap_pct"] = 100 * (gap.price_ngn_litre / gap.avg_price_ngn_litre - 1)
        gap = gap[gap.gap_pct.abs() >= PETROL_GAP_PCT]
        found.append(rows("petrol", gap, "state", "gap_to_national_average", "gap_pct", PETROL_GAP_PCT,
                          lambda r: f"{r.state} at {r.price_ngn_litre:,.0f} naira per litre is {r.gap_pct:+.1f}% "
                                    f"against the national average of {r.avg_price_ngn_litre:,.0f}"))

        b = pd.read_sql("SELECT * FROM v_brent_monthly WHERE days_in_month >= ? ORDER BY month", con,
                        params=(BRENT_MIN_DAYS,))
        b["prev"] = b.avg_usd_per_barrel.shift()
        b["change_pct"] = 100 * (b.avg_usd_per_barrel / b.prev - 1)
        b = b[b.change_pct.abs() >= BRENT_MOVE_PCT]
        b["entity"] = "Brent"
        found.append(rows("brent", b, "entity", "monthly_move", "change_pct", BRENT_MOVE_PCT,
                          lambda r: f"Brent averaged {r.avg_usd_per_barrel:.2f} dollars a barrel, "
                                    f"{r.change_pct:+.1f}% vs the month before ({r.prev:.2f})"))

        try:
            ng = pd.read_sql("SELECT * FROM v_nigeria_output ORDER BY month", con)
        except Exception:  # the NUPRC table is not loaded yet
            ng = pd.DataFrame()
        if len(ng):
            ng["entity"] = "Nigeria"
            move = ng[ng.oil_condensate_change_pct.abs() >= NIGERIA_MOVE_PCT]
            found.append(rows("nigeria", move, "entity", "output_move", "oil_condensate_change_pct", NIGERIA_MOVE_PCT,
                              lambda r: f"Nigeria's oil and condensate output moved {r.oil_condensate_change_pct:+.1f}% to "
                                        f"{r.oil_condensate_bpd:,.0f} barrels a day"))
            defer = ng[ng.deferred_bpd >= NIGERIA_DEFERRED_BPD]
            found.append(rows("nigeria", defer, "entity", "high_deferment", "deferred_bpd", NIGERIA_DEFERRED_BPD,
                              lambda r: f"Deferred production reached {r.deferred_bpd:,.0f} barrels a day "
                                        f"against output of {r.oil_condensate_bpd:,.0f}"))

        w = pd.read_sql("SELECT * FROM v_volve_well_monthly ORDER BY well, month", con)
        w["prev_oil"] = w.groupby("well").oil_sm3.shift()
        # a well's final shutdown is not an anomaly: only count falls that are followed by more production
        w["later_max"] = w.groupby("well").oil_sm3.transform(lambda x: x[::-1].cummax()[::-1].shift(-1))
        drop = w[(w.oil_change_pct <= OIL_DROP_PCT) & (w.prev_oil >= OIL_MIN_PREVIOUS_SM3) & (w.later_max > 0)]
        found.append(rows("volve", drop, "well", "oil_drop", "oil_change_pct", OIL_DROP_PCT,
                          lambda r: f"Well {r.well} oil fell {abs(r.oil_change_pct):.1f}% to {r.oil_sm3:,.0f} Sm3 "
                                    f"from {r.prev_oil:,.0f}"))

        d = pd.read_sql("SELECT * FROM v_volve_downtime WHERE days_recorded > 0", con)
        d["share"] = d.days_not_full / d.days_recorded
        d = d[d.share >= DOWNTIME_SHARE]
        found.append(rows("volve", d, "well", "high_downtime", "share", DOWNTIME_SHARE,
                          lambda r: f"Well {r.well} was off full production on {r.days_not_full:.0f} of "
                                    f"{r.days_recorded:.0f} recorded days (average {r.avg_hours_on_stream} hours on stream)"))

        flags = pd.concat(found, ignore_index=True).sort_values(["month", "source", "entity"], ascending=[False, True, True])
        flags.insert(0, "flag_id", range(1, len(flags) + 1))
        flags.to_sql("flags", con, index=False, if_exists="replace")
        con.commit()
    finally:
        con.close()
    export.mkdir(parents=True, exist_ok=True)
    flags.to_csv(export / "flags.csv", index=False)
    return flags


if __name__ == "__main__":
    flags = detect()
    print(f"{len(flags)} flags")
    print(flags.groupby(["source", "rule"]).size().to_string())
    print("\nNewest 10:")
    print(flags.head(10)[["month", "source", "entity", "rule", "value"]].to_string(index=False))
    sys.exit(0)
