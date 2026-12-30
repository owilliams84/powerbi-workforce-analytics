"""Draw page 06 without Power BI, check its HTML against HTML Content Secure's published rules, and
write the DAX that checks the live model.

    python etl/motion_preview.py [out.html] [department]

The figures are counted in pandas from data/, for everyone and for each department, then put through
the same templates the DAX measures use. etl/checks/verify_motion.dax holds the finished HTML and
asks the model whether its measures return exactly that, so nothing in the check comes from DAX.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

import milestone_html as mh
from milestone_html import fill, rounded
from motion_templates import CSS, DOWN, T, UP

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def load():
    people = pd.read_csv(DATA / "dim_employee.csv")
    moves = pd.read_csv(DATA / "fact_movement.csv").merge(people, on="EmpID")
    heads = pd.read_csv(DATA / "fact_headcount.csv").merge(people[["EmpID", "Department"]], on="EmpID")
    moves["Month"], heads["Month"] = moves.Date.str[:7], heads.Date.str[:7]
    return people, moves, heads


def panels(moves: pd.DataFrame, heads: pd.DataFrame, calendar: list[str], team: str | None, everyone: int) -> dict[str, str]:
    head = heads.groupby("Month").size().reindex(calendar, fill_value=0)
    move = moves.groupby(["Month", "Movement"]).size().unstack(fill_value=0).reindex(calendar, fill_value=0)
    by_year = {}
    for m in calendar:
        by_year.setdefault(int(m[:4]), []).append(m)
    rate = {y: move.Leaver[ms].sum() * 12 / (head[ms].mean() * len(ms)) for y, ms in by_year.items() if ms[0].endswith("-01")}
    y = max(by_year)
    ms = by_year[y]
    left, joined = int(move.Leaver[ms].sum()), int(move.Joiner[ms].sum())
    start, end, average = int(head[f"{y - 1}-12"]), int(head[ms[-1]]), head[ms].mean()
    assert start + joined - left == end, "the headcount in the headline does not add up"
    span = f"{MONTHS[int(ms[0][5:]) - 1]} to {MONTHS[int(ms[-1][5:]) - 1]} {y}"

    sub = f"{span}: {left:,} left and {joined:,} joined, so headcount "
    sub += f"held at {end:,}." if end == start else f"{'fell' if end < start else 'rose'} from {start:,} to {end:,}."
    if len(ms) < 12:
        sub += f" The {y} rate is annualised."
    if average < 100:
        sub += f" With about {rounded(average)} people, each leaver moves it a lot."
    title = (f"People{f' in {team}' if team else ''} are leaving at a rate of {int(100 * rate[y] + 0.5)} in every 100 a year")

    years = []
    for i, (year, r) in enumerate(rate.items()):
        n = min(100, int(100 * r + 0.5))
        gone = sorted({(k * 37 + 13 * i) % 100 for k in range(n)}, reverse=True)
        assert len(gone) == n
        years.append(fill(T["year"], i=i, year=year, n=n,
                          block="".join("<i class='o'></i>" if k in gone else "<i></i>" for k in range(100)),
                          pile="".join(fill(T["fallen"], a=k % 10, b=k // 10) for k in gone)))

    shown = by_year[y - 1] + ms
    scale = min(UP / (move.Joiner[shown].max() or 1), DOWN / (move.Leaver[shown].max() or 1))
    bars = []
    for m in shown:
        a, b, name = int(move.Joiner[m]), int(move.Leaver[m]), MONTHS[int(m[5:]) - 1]
        bars.append(fill(T["month"], tip=f"{name} {m[:4]}: {a} joined, {b} left", up=rounded(a * scale, 1),
                         letter=name[0], down=rounded(b * scale, 1)))
    worse = int((move.Leaver[ms] > move.Joiner[ms]).sum())

    places = 1 if left / len(ms) < 10 else 0
    into, out = (float(rounded(v / len(ms), places)) for v in (joined, left))
    times = left / joined
    hire = ("Hiring is keeping pace with leavers" if left <= joined
            else "Hiring would need to double" if 1.95 <= times <= 2.05
            else "Hiring would need to nearly double" if 1.7 <= times < 1.95
            else f"Hiring would need to rise by {rounded(100 * (times - 1))}%")
    say = f"Holding headcount at {end:,} at this rate means hiring {out:.{places}f} people a month"
    say += f", {out - into:.{places}f} more than now." if out > into else "."

    gone = moves[moves.Movement == "Leaver"]
    early = (gone.EarlyLeaver == "Yes").mean()
    bands = gone.groupby(["TenureBandSort", "TenureBand"]).size()
    return {
        "Motion Headline HTML": fill(T["headline"], title=title, sub=sub),
        "Motion Years HTML": fill(T["years"], years="".join(years)),
        "Motion Months HTML": fill(
            T["months"], title=f"Leavers have outnumbered joiners every month of {y}" if worse == len(ms)
            else f"Leavers outnumbered joiners in {worse} of {len(ms)} months of {y}",
            span=f"January {y - 1} to {MONTHS[int(ms[-1][5:]) - 1]} {y}", bars="".join(bars)),
        "Motion Hiring HTML": fill(
            T["hiring"], title=hire, span=span, jw=rounded(100 * into / max(into, out), 1), joined=f"{into:.{places}f}",
            lw=rounded(100 * out / max(into, out), 1), left=f"{out:.{places}f}", say=say),
        "Motion Tenure HTML": fill(
            T["tenure"], title=("Nearly half" if 0.45 <= early < 0.5 else f"{rounded(100 * early)}%") + " go in their first year",
            leavers=f"{len(gone):,}", rows="".join(
                fill(T["band"], band=band.replace("-", " to "), sort=sort, w=rounded(100 * n / bands.max(), 1), n=f"{n:,}")
                for (sort, band), n in bands.items())),
        "Motion Footnote": "Turnover is leavers divided by average month-end headcount, annualised, whole months only. The HR "
                           f"dataset is synthetic: {everyone:,} people, August 2018 to August 2023.",
    }


def main() -> None:
    mh.check_css(CSS)
    people, moves, heads = load()
    calendar = sorted(heads.Month.unique())
    states = {None: panels(moves, heads, calendar, None, len(people))}
    for d in sorted(people.Department.unique()):
        states[d] = panels(moves[moves.Department == d], heads[heads.Department == d], calendar, d, len(people))
    rows = []
    for d, built in states.items():
        for name, text in built.items():
            mh.check(text)
            rows.append((f"{d or 'Everyone'}: {name}",
                         f"CALCULATE([{name}], 'Employee'[Department] = \"{d}\")" if d else f"[{name}]", text))
    mh.check(T["empty"])
    (ROOT / "etl" / "checks" / "verify_motion.dax").write_text(mh.checks_query(
        "// Page 06, Turnover in Motion: run in Power BI Desktop's DAX query view, after a refresh.\n"
        f"// {len(rows)} checks. Each compares a measure with the text worked out in pandas by etl/motion_preview.py,\n"
        "// which wrote this file. Every row should say True.\n", rows), encoding="utf-8", newline="\n")
    print(f"HTML and stylesheet pass the visual's published rules; {len(rows)} checks written")
    if len(sys.argv) > 1:
        import build_report
        import motion_page
        nodes = motion_page.build(build_report.masthead, build_report.slicer)[1]
        Path(sys.argv[1]).write_text(mh.preview(nodes, states[sys.argv[2] if len(sys.argv) > 2 else None]), encoding="utf-8")


if __name__ == "__main__":
    main()
