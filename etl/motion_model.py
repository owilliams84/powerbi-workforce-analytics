"""The measures behind page 06, Turnover in Motion. Installed by etl/build_model.py.

Four measures return HTML for the HTML Content Secure visual; the markup and stylesheet are in
etl/motion_templates.py. Rates and counts come from Metrics and YoY Metrics, so this page cannot
disagree with pages 02 and 05. Like page 05 it counts whole months only.
"""

from __future__ import annotations

from pathlib import Path

from milestone_html import dax, fmt
from milestone_pbir import add_table_refs, measure as M, measure_table_tmdl, write_lines
from motion_templates import DOWN, T, UP

ENTITY = "Motion Metrics"
Y = "'Date'[Year] = _y"
LATEST = f"""
VAR _y = YEAR([Snapshot Date])
VAR _from = CALCULATE([YoY First Month], {Y})
VAR _to = CALCULATE([YoY Last Month], {Y})
VAR _span = {fmt('DATE(_y, _from, 1)', 'mmmm')} & " to " & {fmt('DATE(_y, _to, 1)', 'mmmm')} & " " & _y
VAR _left = CALCULATE([YoY Leavers], {Y}) + 0
VAR _joined = CALCULATE([YoY Joiners], {Y}) + 0"""


def ready(body: str) -> str:
    return f"IF(NOT ISBLANK([Employees]), {body}, {dax(T['empty'])})"


def monthly(e: str) -> str:
    """People a month: whole numbers, or one decimal where they are small."""
    return f"ROUND(DIVIDE({e}, _to - _from + 1), _places)"


def measures() -> list[dict]:
    return [
        M("Motion Headline HTML", f"""{LATEST}
VAR _rate = CALCULATE([YoY Turnover], {Y})
VAR _average = CALCULATE([YoY Average Headcount], {Y})
VAR _start = CALCULATE([Headcount], 'Date'[Year] = _y - 1) + 0
VAR _end = CALCULATE([YoY Headcount], {Y}) + 0
VAR _team = SELECTEDVALUE('Employee'[Department])
VAR _title = "People" & IF(ISBLANK(_team), "", " in " & _team) & " are leaving at a rate of " & {fmt('INT(100 * _rate + 0.5)')} & " in every 100 a year"
VAR _sub =
    _span & ": " & {fmt('_left', '#,0')} & " left and " & {fmt('_joined', '#,0')} & " joined, so headcount "
        & IF(_end = _start, "held at " & {fmt('_end', '#,0')}, IF(_end < _start, "fell", "rose") & " from " & {fmt('_start', '#,0')} & " to " & {fmt('_end', '#,0')}) & "."
        & IF(_to - _from + 1 < 12, " The " & _y & " rate is annualised.", "")
        & IF(_average < 100, " With about " & {fmt('_average')} & " people, each leaver moves it a lot.", "")
RETURN
    {ready(dax(T['headline'], title='_title', sub='_sub'))}""", None,
          "Page 06's headline as HTML: the latest year's annualised turnover as people in every 100, with the "
          "leavers, joiners and headcount behind it. Says so when the group is under 100 people."),

        M("Motion Years HTML", f"""
VAR _years = FILTER(VALUES('Date'[Year]), [YoY First Month] = 1)
VAR _first = MINX(_years, 'Date'[Year])
VAR _blocks =
    CONCATENATEX(
        _years,
        VAR _year = 'Date'[Year]
        VAR _i = _year - _first
        VAR _n = MIN(100, INT(100 * [YoY Turnover] + 0.5))
        VAR _gone = SELECTCOLUMNS(GENERATESERIES(0, _n - 1), "@Place", MOD([Value] * 37 + 13 * _i, 100))
        VAR _block =
            CONCATENATEX(
                GENERATESERIES(0, 99),
                IF([Value] IN _gone, "<i class='o'></i>", "<i></i>"),
                "",
                [Value], ASC
            )
        VAR _pile =
            CONCATENATEX(
                _gone,
                VAR _a = MOD([@Place], 10)
                VAR _b = INT([@Place] / 10)
                RETURN
                    {dax(T['fallen'], a='_a', b='_b')},
                "",
                [@Place], DESC
            )
        RETURN
            {dax(T['year'], i='_i', year='_year', n='_n', block='_block', pile='_pile')},
        "",
        'Date'[Year], ASC
    )
RETURN
    {ready(dax(T['years'], years='_blocks'))}""", None,
          "Page 06's moving chart as HTML: 100 dots for each year with a January, and as many of them fallen as "
          "people in every 100 left. Which dots fall is arbitrary; only the number means anything."),

        M("Motion Months HTML", f"""
VAR _last = [Snapshot Date]
VAR _y = YEAR(_last)
VAR _start = DATE(_y - 1, 1, 1)
VAR _months =
    ADDCOLUMNS(
        FILTER(ALL('Date'[Month Start]), 'Date'[Month Start] >= _start && 'Date'[Month Start] <= _last),
        "@In", [Joiners] + 0,
        "@Out", [Leavers] + 0
    )
VAR _scale = MIN(DIVIDE({UP}, MAXX(_months, [@In]), {UP}), DIVIDE({DOWN}, MAXX(_months, [@Out]), {DOWN}))
VAR _this = FILTER(_months, YEAR('Date'[Month Start]) = _y)
VAR _all = COUNTROWS(_this)
VAR _worse = COUNTROWS(FILTER(_this, [@Out] > [@In])) + 0
VAR _title =
    IF(_worse = _all, "Leavers have outnumbered joiners every month of " & _y,
        "Leavers outnumbered joiners in " & _worse & " of " & _all & " months of " & _y)
VAR _span = "January " & (_y - 1) & " to " & {fmt('_last', 'mmmm yyyy')}
VAR _bars =
    CONCATENATEX(
        _months,
        VAR _month = {fmt("'Date'[Month Start]", 'mmmm yyyy')}
        VAR _tip = _month & ": " & [@In] & " joined, " & [@Out] & " left"
        VAR _letter = LEFT(_month, 1)
        VAR _up = {fmt('[@In] * _scale', '0.0')}
        VAR _down = {fmt('[@Out] * _scale', '0.0')}
        RETURN
            {dax(T['month'], tip='_tip', up='_up', letter='_letter', down='_down')},
        "",
        'Date'[Month Start], ASC
    )
RETURN
    {ready(dax(T['months'], title='_title', span='_span', bars='_bars'))}""", None,
          "Page 06's monthly chart as HTML: joiners above the line and leavers below, from January of the year "
          "before the latest to the last month-end."),

        M("Motion Hiring HTML", f"""{LATEST}
VAR _places = IF(DIVIDE(_left, _to - _from + 1) < 10, 1, 0)
VAR _pattern = IF(_places = 1, "0.0", "0")
VAR _in = {monthly('_joined')}
VAR _out = {monthly('_left')}
VAR _times = DIVIDE(_left, _joined)
VAR _most = MAX(_in, _out)
VAR _team = CALCULATE([YoY Headcount], {Y}) + 0
VAR _title =
    SWITCH(
        TRUE(),
        _left <= _joined, "Hiring is keeping pace with leavers",
        _joined = 0, "Nobody has been hired to replace the leavers",
        _times >= 1.95 && _times <= 2.05, "Hiring would need to double",
        _times >= 1.7 && _times < 1.95, "Hiring would need to nearly double",
        "Hiring would need to rise by " & {fmt('_times - 1', '0%')}
    )
VAR _say =
    "Holding headcount at " & {fmt('_team', '#,0')} & " at this rate means hiring " & FORMAT(_out, _pattern, "en-US") & " people a month"
        & IF(_out > _in, ", " & FORMAT(_out - _in, _pattern, "en-US") & " more than now.", ".")
VAR _jw = {fmt('DIVIDE(100 * _in, _most) + 0', '0.0')}
VAR _lw = {fmt('DIVIDE(100 * _out, _most) + 0', '0.0')}
VAR _joinedText = FORMAT(_in, _pattern, "en-US")
VAR _leftText = FORMAT(_out, _pattern, "en-US")
RETURN
    {ready(dax(T['hiring'], title='_title', span='_span', jw='_jw', joined='_joinedText', lw='_lw', left='_leftText', say='_say'))}""", None,
          "Page 06's hiring panel as HTML: people hired and leaving a month in the latest year, and the hiring it "
          "would take to hold headcount if people kept leaving at this rate."),

        M("Motion Tenure HTML", f"""
VAR _leavers = [Leavers] + 0
VAR _share = DIVIDE([Early Leavers], _leavers) + 0
VAR _bands =
    ADDCOLUMNS(
        FILTER(SUMMARIZE('Employee', 'Employee'[Tenure Band], 'Employee'[Tenure Band Sort]), [Leavers] > 0),
        "@N", [Leavers]
    )
VAR _most = MAXX(_bands, [@N])
VAR _title = IF(_share >= 0.45 && _share < 0.5, "Nearly half", {fmt('_share', '0%')}) & " go in their first year"
VAR _rows =
    CONCATENATEX(
        _bands,
        VAR _band = SUBSTITUTE('Employee'[Tenure Band], "-", " to ")
        VAR _sort = 'Employee'[Tenure Band Sort]
        VAR _w = {fmt('DIVIDE(100 * [@N], _most)', '0.0')}
        RETURN
            {dax(T['band'], band='_band', sort='_sort', w='_w', n=fmt('[@N]', '#,0'))},
        "",
        'Employee'[Tenure Band Sort], ASC
    )
RETURN
    IF(_leavers > 0, {dax(T['tenure'], title='_title', leavers=fmt('_leavers', '#,0'), rows='_rows')}, {dax(T['empty'])})""", None,
          "Page 06's tenure panel as HTML: everyone who has left, by how long they had stayed."),

        M("Motion Footnote",
          '"Turnover is leavers divided by average month-end headcount, annualised, whole months only. The HR dataset is synthetic: " '
          '& FORMAT(CALCULATE([Employees], REMOVEFILTERS(\'Employee\')), "#,0", "en-US") & " people, August 2018 to August 2023."', None,
          "The line at the foot of page 06: how turnover is worked out, and that the data is synthetic."),
    ]


def install_model(defn: Path, tag) -> None:
    write_lines(defn / "tables" / f"{ENTITY}.tmdl", measure_table_tmdl(
        ENTITY, measures(), tag, "Measures behind page 06, Turnover in Motion. Generated by etl/motion_model.py - edit that, not this."))
    add_table_refs(defn / "model.tmdl", [ENTITY], after="ref table 'Glance Metrics'")
