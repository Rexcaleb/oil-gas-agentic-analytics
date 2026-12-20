r"""Day 5: write the briefing.

Run:  .venv\Scripts\python src\report.py
Needs Ollama running with the model pulled (ollama pull llama3.2:3b). Without it, plain templates are used.

The code gathers the facts from the database, grouped in sections. The model only phrases each section in a
few sentences. Every number in a section's text must be one of that section's facts, otherwise it gets one
retry and then that section uses a plain template instead. The headline is written by the code.
"""
import re
import sqlite3
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "oil_gas.db"
REPORTS = ROOT / "reports"
MODEL = "llama3.2:3b"
OLLAMA = "http://localhost:11434/api/generate"


def label(month):
    return pd.Timestamp(month).strftime("%B %Y")


def money(x):
    return f"{x:,.0f}"


# Caveats the model tends to drop. The code adds them after any section the model wrote.
NOTES = {
    "Nigeria's oil output": "Note: the oil value is an estimate of market value at the Brent price. It is not government revenue.",
    "Volve field history": "Note: Volve is a Norwegian field, included only to show well-level analysis. It is not part of Nigeria's output.",
}


def gather_sections(con):
    """Returns (month, headline, sections). A section is (heading, data period, [fact sentences]).
    Directions (rose or fell) are decided here, not by the model."""
    nat = pd.read_sql("SELECT * FROM v_pms_national ORDER BY month", con)
    if nat.empty:
        raise ValueError("no petrol price data in the database")
    now = nat.iloc[-1]
    month = now.month
    had = nat.set_index("month").avg_price_ngn_litre
    petrol, oil, nigeria, volve = [], [], [], []
    headline = f"Petrol averaged {money(now.avg_price_ngn_litre)} naira a litre in {label(month)}"
    text = f"In {label(month)} the average petrol price across {int(now.states_reported)} areas was {money(now.avg_price_ngn_litre)} naira per litre."
    if len(nat) > 1:
        prev = nat.iloc[-2]
        pct = 100 * (now.avg_price_ngn_litre / prev.avg_price_ngn_litre - 1)
        word = "rose" if pct >= 0 else "fell"
        text += f" That {word} {abs(pct):.1f} percent from {label(prev.month)}."
        headline += f", which {word} {abs(pct):.1f} percent on the month"
    year_ago = str((pd.Timestamp(month) - pd.DateOffset(years=1)).date())
    if year_ago in had.index:
        pct = 100 * (now.avg_price_ngn_litre / had[year_ago] - 1)
        text += f" Compared with {label(year_ago)} it {'rose' if pct >= 0 else 'fell'} {abs(pct):.1f} percent."
    petrol.append(text)

    states = pd.read_sql("SELECT state, price_ngn_litre FROM pms_state_monthly WHERE month = ? "
                         "ORDER BY price_ngn_litre DESC", con, params=(month,))
    high, low = states.head(3), states.tail(3).iloc[::-1]
    petrol.append("The highest petrol prices in " + label(month) + " were "
                  + ", ".join(f"{r.state} at {money(r.price_ngn_litre)}" for r in high.itertuples()) + " naira per litre.")
    petrol.append("The lowest were " + ", ".join(f"{r.state} at {money(r.price_ngn_litre)}" for r in low.itertuples())
                  + " naira per litre.")

    try:
        flags = pd.read_sql("SELECT * FROM flags", con)
    except Exception:
        flags = pd.DataFrame(columns=["source", "entity", "month", "rule", "value", "detail"])
    div = flags[(flags.rule == "state_diverges_from_national") & (flags.month == month)]
    if len(div):
        top = div.reindex(div.value.abs().sort_values(ascending=False).index).head(3)
        petrol.append(f"{len(div)} {'state' if len(div) == 1 else 'states'} moved differently from the national average in "
                      f"{label(month)}. The biggest differences: " + " ".join(top.detail.str.rstrip(".") + "."))
    for r in flags[(flags.rule == "national_price_move") & (flags.month == month)].itertuples():
        petrol.append(r.detail.rstrip(".") + ".")

    brent = pd.read_sql("SELECT * FROM v_brent_monthly WHERE days_in_month >= 15 ORDER BY month", con)
    brent_month = None
    if len(brent) > 1:
        last, before = brent.iloc[-1], brent.iloc[-2]
        brent_month = last.month
        pct = 100 * (last.avg_usd_per_barrel / before.avg_usd_per_barrel - 1)
        oil.append(f"Brent crude averaged {last.avg_usd_per_barrel:.2f} dollars a barrel in {label(last.month)}, "
                   f"which {'rose' if pct >= 0 else 'fell'} {abs(pct):.1f} percent from {before.avg_usd_per_barrel:.2f} "
                   f"in {label(before.month)}.")

    try:
        ng = pd.read_sql("SELECT * FROM v_nigeria_output ORDER BY month", con)
    except Exception:
        ng = pd.DataFrame()
    ng_month = None
    if len(ng):
        n = ng.iloc[-1]
        ng_month = n.month
        text = (f"The latest month in the NUPRC production data is {label(n.month)}. Nigeria produced "
                f"{n.oil_condensate_bpd:,.0f} barrels a day of oil and condensate ({n.oil_bpd:,.0f} oil and "
                f"{n.condensate_bpd:,.0f} condensate)")
        if pd.notna(n.oil_condensate_change_pct):
            text += (f", which {'rose' if n.oil_condensate_change_pct >= 0 else 'fell'} "
                     f"{abs(n.oil_condensate_change_pct):.1f} percent from the month before")
        nigeria.append(text + f". Deferred production averaged {n.deferred_bpd:,.0f} barrels a day.")
        if pd.notna(n.est_oil_value_usd_million):
            nigeria.append(f"At that month's Brent average of {n.brent_usd_per_barrel:.2f} dollars a barrel, the oil alone "
                           f"(not condensate) was worth roughly {n.est_oil_value_usd_million:,.0f} million dollars. This is an "
                           "estimate of market value, not government revenue.")

    drops = flags[flags.rule == "oil_drop"]
    if len(drops):
        worst = drops.sort_values("value").head(3)
        volve.append("In the historical Volve field data (a Norwegian field, 2008 to 2016), the biggest monthly oil falls, "
                     "not counting a well's final shutdown, were: "
                     + " ".join(f"{label(r.month)}, {r.detail.rstrip('.')}." for r in worst.itertuples()))

    sections = [("Petrol prices", f"data for {label(month)}", petrol)]
    if oil:
        sections.append(("Oil prices", f"data for {label(brent_month)}", oil))
    if nigeria:
        sections.append(("Nigeria's oil output", f"data for {label(ng_month)}", nigeria))
    if volve:
        sections.append(("Volve field history", "data for 2008 to 2016", volve))
    return month, headline + ".", sections


def gather_facts(con):
    month, _, sections = gather_sections(con)
    return month, [f for _, _, facts in sections for f in facts]


NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text):
    found = []
    for m in NUMBER.finditer(text):
        token = m.group().rstrip(",")
        value = float(token.replace(",", ""))
        small_whole = value == int(value) and value <= 10 and "." not in token
        if small_whole and text[m.end():m.end() + 1] != "%":
            continue  # words like "top 3" are not claims
        found.append((token, value))
    return found


def wrong_numbers(text, facts):
    allowed = {round(v, 4) for _, v in numbers_in(" ".join(facts))}
    allowed |= {float(x) for x in range(0, 11)}
    return [token for token, v in numbers_in(text) if round(v, 4) not in allowed]


def prompt_for(heading, period, facts, retry=None):
    lines = "\n".join(f"{i}. {f}" for i, f in enumerate(facts, 1))
    p = (f"You write one short section of a fuel and oil briefing. The section is \"{heading}\" ({period}).\n"
         "Use ONLY the facts below. Mention every fact. Copy every number exactly as written. Do not add any other "
         "number, calculation, forecast or cause. Write 2 to 4 plain sentences, with no heading and no bullet points.\n\n"
         f"Facts:\n{lines}\n")
    if retry:
        p += f"\nYour last answer used numbers that are not in the facts: {', '.join(retry)}. Rewrite it using only the exact numbers above.\n"
    return p


def ask_llm(prompt):
    reply = requests.post(OLLAMA, json={"model": MODEL, "prompt": prompt, "stream": False,
                                        "options": {"temperature": 0, "num_predict": 400}}, timeout=900)
    reply.raise_for_status()
    return reply.json()["response"].strip()


def bullets(facts):
    return "\n".join(f"- {f}" for f in facts)


def write_section(heading, period, facts, llm):
    """Returns (text, written_by_model, note). note explains a fallback."""
    retry = None
    for attempt in (1, 2):
        try:
            text = llm(prompt_for(heading, period, facts, retry))
        except Exception as error:
            return bullets(facts), False, f"the model could not be reached ({type(error).__name__})"
        bad = wrong_numbers(text, facts)
        if not bad:
            return text, True, ""
        retry = bad
    return bullets(facts), False, f"the model's text contained numbers not in the facts ({', '.join(retry)})"


def build_report(db=DB, reports=REPORTS, llm=ask_llm):
    con = sqlite3.connect(db)
    try:
        month, headline, sections = gather_sections(con)
    finally:
        con.close()
    parts, used_model, notes, unreachable = [], 0, [], False
    for heading, period, facts in sections:
        if unreachable:
            text, ok, note = bullets(facts), False, "the model could not be reached"
        else:
            text, ok, note = write_section(heading, period, facts, llm)
            unreachable = "could not be reached" in note
        used_model += ok
        if ok and heading in NOTES:
            text += "\n\n" + NOTES[heading]
        if note:
            notes.append(f"{heading}: {note}")
        parts.append(f"## {heading} ({period})\n\n{text}")
    if used_model == len(sections):
        method = f"Every section was written by {MODEL} and passed the number check."
    elif used_model:
        method = (f"{used_model} of {len(sections)} sections were written by {MODEL} and passed the number check. "
                  "The rest use plain facts: " + "; ".join(notes) + ".")
    else:
        method = "Template used for every section: " + "; ".join(notes) + "."
    all_facts = [f for _, _, facts in sections for f in facts]
    reports.mkdir(parents=True, exist_ok=True)
    path = reports / f"briefing_{month[:7]}.md"
    path.write_text(f"# Fuel and oil briefing\n\n**{headline}**\n\n" + "\n\n".join(parts)
                    + f"\n\n---\n\n**How this was made:** {method}\n\n**Facts used**\n\n{bullets(all_facts)}\n\n"
                    f"Generated {date.today():%d %B %Y} from data/oil_gas.db. Each section covers the period shown "
                    "in its heading, and the periods differ.\n", encoding="utf-8")
    return path, method


if __name__ == "__main__":
    path, method = build_report()
    print(method)
    print("Saved", path)
    sys.exit(0)
