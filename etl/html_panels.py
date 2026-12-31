"""HTML panels on pages 01, Overview (the headline cards) and 02, Attrition (who is still here).
Templates, stylesheet and the measures that fill them. Installed by etl/build_model.py, placed by
etl/build_report.py, and worked out a second time in pandas by etl/html_panels_preview.py.
"""

from __future__ import annotations

from pathlib import Path

import milestone_kpi as kpi
from milestone_html import BASE_CSS, STILL, dax, fmt
from milestone_pbir import add_table_refs, measure as M, measure_table_tmdl, write_lines

ENTITY = "Panel Metrics"
CARDS_MEASURE, STAY_MEASURE = "Overview Cards HTML", "Still Here HTML"
HELP = {"vKpiOvr": "Headline cards against the year before",
        "vStay": "How many of every 100 people hired are still here, month by month"}

CARDS = [kpi.card("Headcount", "Headcount", "count", "none", at=True), kpi.card("Joiners", "Joiners", "count", "none"),
         kpi.card("Leavers", "Leavers", "count", "down"), kpi.card("Turnover", "Annualised Turnover %", "share", "down"),
         kpi.card("Left in year one", "Early Leaver Share %", "share", "down")]

MONTH = 30.4375      # days
TALL, STEP = 174, 23   # px for 100 people; px from one month to the next
FEWEST = 10          # a bar needs this many people who have been here that long
STAY_CSS = BASE_CSS + """
.tl { position: relative; height: 200px; }
.tl i { position: absolute; bottom: 0; left: calc(var(--i) * 23px); width: 19px; background: #C7C7CC; transform-origin: bottom; animation: up .5s ease-out calc(var(--i) * .035s) backwards; }
.tl .m { background: #000000; }
@keyframes up { from { transform: scaleY(0); } } @keyframes show { from { opacity: 0; } }
.tl p { position: absolute; font-size: 18px; line-height: 1.3; font-weight: 600; color: #000000; animation: show .4s 1.6s backwards; }
.xs { position: relative; height: 22px; font-size: 13px; color: #636366; } .xs span { position: absolute; top: 4px; white-space: nowrap; }
""" + STILL

T = {
    "stay": "<div class='panel'><h2>{title}</h2><p class='note'>Each bar is one month after joining. People still employed "
            "count only for the months they have served.{short}</p><div class='tl'>{bars}{labels}</div><div class='xs'>"
            f"<span style='left:0px'>Hired</span><span style='left:{12 * STEP}px'>1 year</span>"
            f"<span style='left:{24 * STEP}px'>2 years</span><span style='left:{35 * STEP}px'>3 years</span></div></div>",
    "bar": "<i class='{tone}' style='height:{h}px;--i:{i}' title='Month {i}: {n} of 100 still here'></i>",
    "label": "<p style='left:{x}px;bottom:{y}px'>{n}</p>",
    "few": "<div class='panel'><h2>Too few people to follow</h2><p class='note'>Fewer than 10 people were hired{who}.</p></div>",
}
# What a click elsewhere on the page can filter that is only known once somebody has left. Kept, it
# would leave no one still here.
LEFT_ONLY = ", ".join(f"'Employee'[{c}]" for c in (
    "Leaver Group", "Leaver Reason", "Early Leaver", "Tenure Band", "Tenure Band Sort", "Tenure Years", "Status",
    "Source Status", "Status Check", "Exit Date"))


def stay_dax() -> str:
    marks = "\n        & ".join(
        f"IF(_reach >= {m}, {dax(T['label'], x=str(m * STEP - 1), y=fmt(f'{TALL} * _s{m} + 3', '0.0'), n=fmt(f'100 * _s{m}'))}, \"\")"
        for m in (12, 24, 36))
    at = "\n".join(f"VAR _s{m} = MAXX(FILTER(_curve, [Value] = {m}), [@S])" for m in (12, 24, 36))
    return f"""
VAR _end = CALCULATE(MAX('Movement'[Date]), REMOVEFILTERS())
VAR _hired =
    CALCULATETABLE(
        SUMMARIZE('Movement', 'Employee'[Employee], 'Employee'[Start Date], 'Employee'[Exit Date]),
        REMOVEFILTERS({LEFT_ONLY}),
        KEEPFILTERS('Movement'[Movement] = "Joiner")
    )
VAR _people =
    SELECTCOLUMNS(
        _hired,
        "@Days", INT(IF(ISBLANK('Employee'[Exit Date]), _end, 'Employee'[Exit Date]) - 'Employee'[Start Date]),
        "@Left", IF(ISBLANK('Employee'[Exit Date]), 0, 1)
    )
VAR _exits =
    ADDCOLUMNS(
        GROUPBY(FILTER(_people, [@Left] = 1), [@Days], "@Gone", SUMX(CURRENTGROUP(), 1)),
        "@Kept", VAR _d = [@Days] RETURN 1 - DIVIDE([@Gone], COUNTROWS(FILTER(_people, [@Days] >= _d)))
    )
VAR _reach =
    MAXX(
        FILTER(GENERATESERIES(0, 36), VAR _d = INT({MONTH} * [Value]) RETURN COUNTROWS(FILTER(_people, [@Days] >= _d)) >= {FEWEST}),
        [Value]
    )
VAR _curve =
    ADDCOLUMNS(
        GENERATESERIES(0, _reach + 0),
        "@S", VAR _d = INT({MONTH} * [Value]) RETURN PRODUCTX(FILTER(_exits, [@Days] <= _d), [@Kept])
    )
VAR _full = ADDCOLUMNS(_curve, "@K", ROUND(IF(ISBLANK([@S]), 1, [@S]), 9))
{at.replace('_curve', '_full').replace('[@S]', '[@K]')}
VAR _all = CALCULATE(COUNTROWS('Date'), REMOVEFILTERS('Date'))
VAR _when =
    SWITCH(
        TRUE(),
        COUNTROWS('Date') = _all, "",
        COUNTROWS(VALUES('Date'[Month Start])) = 1, " in " & {fmt("MIN('Date'[Date])", 'mmmm yyyy')},
        COUNTROWS(VALUES('Date'[Year])) = 1, " in " & MIN('Date'[Year]),
        " in the periods picked")
VAR _team = IF(ISFILTERED('Employee'[Department]), SELECTEDVALUE('Employee'[Department]))
VAR _who = IF(ISBLANK(_team), "", " into " & _team) & _when
VAR _title =
    "Of 100 people hired" & _who & ", "
        & IF(_reach < 12,
            {fmt('100 * MAXX(FILTER(_full, [Value] = _reach), [@K])')} & " are still here after " & _reach & IF(_reach = 1, " month", " months"),
            {fmt('100 * _s12')} & " are still here after a year"
                & IF(_reach >= 36, " and " & {fmt('100 * _s36')} & " after three", IF(_reach >= 24, " and " & {fmt('100 * _s24')} & " after two", "")))
VAR _short = IF(_reach < 36, " Bars stop at fewer than {FEWEST} people.", "")
VAR _bars =
    CONCATENATEX(
        _full,
        {dax(T['bar'], tone='IF([Value] IN {0, 12, 24, 36}, "m", "")', h=fmt(f'{TALL} * [@K]', '0.0'), i='[Value]', n=fmt('100 * [@K]'))},
        "",
        [Value], ASC
    )
VAR _labels =
    {marks}
RETURN
    IF(ISBLANK(_reach), {dax(T['few'], who='_who')}, {dax(T['stay'], title='_title', short='_short', bars='_bars', labels='_labels')})"""


def measures() -> list[dict]:
    return [
        M(CARDS_MEASURE, kpi.cards_dax(CARDS, "[Snapshot Date]"), None,
          "Page 01's headline cards as HTML: headcount, joiners, leavers, turnover and the share who left in year one, "
          "for the twelve months to the last month-end in view, with the change on the twelve months before."),
        M(STAY_MEASURE, stay_dax(), None,
          "Page 02's moving chart as HTML: of every 100 people hired in the period, how many are still employed each "
          "month after joining. A Kaplan-Meier estimate: people still employed count only for the time they have served."),
    ]


def install_model(defn: Path, tag) -> None:
    write_lines(defn / "tables" / f"{ENTITY}.tmdl", measure_table_tmdl(
        ENTITY, measures(), tag, "HTML panels on pages 01 and 02. Generated by etl/html_panels.py - edit that, not this."))
    add_table_refs(defn / "model.tmdl", [ENTITY], after="ref table 'Motion Metrics'")
