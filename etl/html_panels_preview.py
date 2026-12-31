"""Draw the HTML panels on pages 01 and 02 without Power BI, check them against HTML Content
Secure's published rules, and write the DAX that checks the live model.

    python etl/html_panels_preview.py [overview.html attrition.html] [state, such as "2022"]

The figures are worked out in pandas from data/, for every year choice and some cross-filters, then
put through the templates the measures use. etl/checks/verify_html_panels.dax asks the model whether
its measures return exactly that text, so nothing in the check comes from DAX.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

import milestone_html as mh
import milestone_kpi as kpi
from html_panels import CARDS, CARDS_MEASURE, FEWEST, MONTH, STAY_CSS, STAY_MEASURE, STEP, T, TALL
from milestone_html import fill
from milestone_kpi import rounded

ROOT = Path(__file__).resolve().parents[1]
people = pd.read_csv(ROOT / "data" / "dim_employee.csv", parse_dates=["StartDate", "ExitDate"])
heads = pd.read_csv(ROOT / "data" / "fact_headcount.csv", parse_dates=["Date"])
moves = pd.read_csv(ROOT / "data" / "fact_movement.csv", parse_dates=["Date"])
END, FIRST = moves.Date.max(), pd.Timestamp(2018, 8, 1)
snapshots = sorted(heads.Date.unique())


def cards(ids: set, as_at: pd.Timestamp) -> str:
    h, m = heads[heads.EmpID.isin(ids)], moves[moves.EmpID.isin(ids)]
    early = set(people.EmpID[people.EarlyLeaver == "Yes"])

    def value(measure, a, b):
        dates = [d for d in snapshots if a <= d < b]
        n = h[h.Date.isin(dates)].groupby("Date").size().reindex(dates, fill_value=0)
        d = m[(m.Date >= a) & (m.Date < b)]
        left = d[d.Movement == "Leaver"]
        if measure == "Annualised Turnover %":
            return len(left) * 12 / (n.mean() * len(dates)) if len(left) and n.sum() else None
        if measure == "Early Leaver Share %":
            gone = left.EmpID.isin(early).sum()
            return gone / len(left) if gone else None
        return {"Headcount": n.iloc[-1], "Joiners": (d.Movement == "Joiner").sum(), "Leavers": len(left)}[measure]
    return kpi.cards_html(CARDS, as_at, FIRST, value)


def stay(ids: set, a: pd.Timestamp, b: pd.Timestamp, who: str) -> str:
    joined = moves[(moves.Movement == "Joiner") & (moves.Date >= a) & (moves.Date <= b) & moves.EmpID.isin(ids)]
    p = people[people.EmpID.isin(joined.EmpID)]
    days, left = (p.ExitDate.fillna(END) - p.StartDate).dt.days, p.ExitDate.notna()
    after = [int(MONTH * m) for m in range(37)]
    reach = max([m for m in range(37) if (days >= after[m]).sum() >= FEWEST], default=None)
    if reach is None:
        return fill(T["few"], who=who)
    kept = {d: 1 - ((days == d) & left).sum() / (days >= d).sum() for d in sorted(days[left].unique())}
    s = []
    for m in range(reach + 1):
        v = 1.0
        for d, k in kept.items():
            if d <= after[m]:
                v *= k
        s.append(round(v, 9))   # as the measure does, so a tie rounds the same way
    n = [rounded(100 * v) for v in s]
    title = f"Of 100 people hired{who}, " + (
        f"{n[reach]} are still here after {reach} month{'' if reach == 1 else 's'}" if reach < 12
        else f"{n[12]} are still here after a year" + (f" and {n[36]} after three" if reach >= 36 else f" and {n[24]} after two" if reach >= 24 else ""))
    return fill(T["stay"], title=title, short="" if reach == 36 else f" Bars stop at fewer than {FEWEST} people.",
                bars="".join(fill(T["bar"], tone="m" if m % 12 == 0 else "", h=rounded(TALL * v, 1), i=m, n=n[m]) for m, v in enumerate(s)),
                labels="".join(fill(T["label"], x=m * STEP - 1, y=rounded(TALL * s[m] + 3, 1), n=n[m]) for m in (12, 24, 36) if m <= reach))


def main() -> None:
    mh.check_css(kpi.CSS), mh.check_css(STAY_CSS)
    everyone, first_day, last_day = set(people.EmpID), FIRST, pd.Timestamp(2023, 8, 31)
    states = [("No year picked", everyone, first_day, last_day, "", "")]
    for y in range(2018, 2024):
        states.append((str(y), everyone, pd.Timestamp(y, 1, 1), pd.Timestamp(y, 12, 31), f"'Date'[Year] = {y}", f" in {y}"))
    for d in sorted(people.Department.str.strip().unique()):
        ids = set(people.EmpID[people.Department.str.strip() == d])
        states.append((d, ids, first_day, last_day, f"'Employee'[Department] = \"{d}\"", f" into {d}"))
        states.append((f"{d}, 2022", ids, pd.Timestamp(2022, 1, 1), pd.Timestamp(2022, 12, 31),
                       f"'Employee'[Department] = \"{d}\", 'Date'[Year] = 2022", f" into {d} in 2022"))
    states.append(("March 2021", everyone, pd.Timestamp(2021, 3, 1), pd.Timestamp(2021, 3, 31),
                   "'Date'[Month Start] = DATE(2021, 3, 1)", " in March 2021"))
    rows, shown = [], {}
    for label, ids, a, b, where, who in states:
        as_at = pd.Timestamp(max(d for d in snapshots if a <= d <= b))
        for name, text in ((CARDS_MEASURE, cards(ids, as_at)), (STAY_MEASURE, stay(ids, a, b, who))):
            mh.check(text)
            shown[label, name] = text
            rows.append((f"{label}: {name}", f"CALCULATE([{name}]{', ' + where if where else ''})", text))
    # A click on a leaver reason must not turn "still here" into nobody.
    rows.append((f"Voluntary leavers clicked: {STAY_MEASURE}", f"CALCULATE([{STAY_MEASURE}], 'Employee'[Leaver Group] = \"Voluntary\")",
                 shown["No year picked", STAY_MEASURE]))
    (ROOT / "etl" / "checks" / "verify_html_panels.dax").write_text(mh.checks_query(
        "// Pages 01 and 02, the HTML panels: run in Power BI Desktop's DAX query view, after a refresh.\n"
        f"// {len(rows)} checks. Each compares a measure with the text worked out in pandas by etl/html_panels_preview.py,\n"
        "// which wrote this file. Every row should say True.\n", rows), encoding="utf-8", newline="\n")
    print(f"HTML and stylesheets pass the visual's published rules; {len(rows)} checks written")
    if len(sys.argv) > 2:
        import build_report
        text = {n: t for (s, n), t in shown.items() if s == (sys.argv[3] if len(sys.argv) > 3 else "No year picked")}
        for path, page in zip(sys.argv[1:3], (build_report.page_overview, build_report.page_attrition)):
            Path(path).write_text(mh.preview(page()[1], text), encoding="utf-8")


if __name__ == "__main__":
    main()
