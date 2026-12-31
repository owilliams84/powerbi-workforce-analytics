"""Generate the PBIR report definition - five pages, the Milestone theme and every visual.

Pages 01-04 use the helpers below. Page 05 (Year on Year) lives in etl/yoy_page.py, built on the
milestone_pbir library, and adds the filter panel's bookmarks.

PBIR stores one JSON file per visual and wraps every property in the same
{"expr": {"Literal": {"Value": ...}}} envelope. Hand-editing that is how typos get in, so the
report is generated from this file: the helpers own the envelope and the page functions read as
layout.

    python etl/build_report.py

Rewrites <report>/definition/pages from scratch every run. That matters - a renamed visual left
behind on disk still renders, as an empty box.
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

import milestone_dictionary
from dictionary_config import DICTIONARY

import milestone_icons
import milestone_pbir
import glance_page
import html_panels
import milestone_html
import milestone_kpi
import motion_page
import report_help as rh
import yoy_page

ROOT = Path(__file__).resolve().parents[1]
NAME = "Workforce Analytics"
REPORT = ROOT / f"{NAME}.Report"
PAGES = REPORT / "definition" / "pages"
RESOURCES = REPORT / "StaticResources" / "RegisteredResources"
ASSETS = ROOT / "etl" / "assets"

CANVAS_W, CANVAS_H = 1440, 900

# --------------------------------------------------------------------------------------------
# Palette: milestonebi.com's own tokens.
# --------------------------------------------------------------------------------------------
PAPER = "#F5F5F7"
CARD = "#FFFFFF"
RULE = "#E5E5EA"
INK = "#000000"
BODY = "#3A3A3C"
MUTED = "#636366"
ACCENT = "#FF6A00"
ACCENT_TEXT = "#C2410C"
INK_FILL = "#000000"
SLATE = "#8E8E93"
LIGHT = "#C7C7CC"
WORDMARK = "#999AA1"   # the "BI" in the wordmark; the logo's dot is the only gold left
GOOD = "#1E7A4C"
BAD = "#B3261E"

THEME_NAME = "MilestoneTheme.json"
MARK_NAME = "MilestoneMark.svg"

# --------------------------------------------------------------------------------------------
# Expression envelope helpers
# --------------------------------------------------------------------------------------------


def lit(value) -> dict:
    """Wrap a literal in the expression envelope PBIR expects.

    The suffix is load-bearing: 'D' for a double, 'L' for an integer, quotes for text. Getting
    it wrong makes Desktop drop the property silently rather than complain.
    """
    if isinstance(value, bool):
        v = "true" if value else "false"
    elif isinstance(value, int):
        v = f"{value}L"
    elif isinstance(value, float):
        v = f"{value}D"
    else:
        v = f"'{value}'"
    return {"expr": {"Literal": {"Value": v}}}


def colour(hex_code: str) -> dict:
    return {"solid": {"color": lit(hex_code)}}


def obj(**props) -> list:
    return [{"properties": props}]


def obj_for(metadata: str, **props) -> dict:
    return {"properties": props, "selector": {"metadata": metadata}}


def obj_for_value(table: str, col: str, value, **props) -> dict:
    """A property block scoped to one category value."""
    return {"properties": props, "selector": {"data": [{"scopeId": {"Comparison": {
        "ComparisonKind": 0,
        "Left": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": col}},
        "Right": lit(value)["expr"],
    }}}]}}


def measure(table: str, name: str, display: str | None = None) -> dict:
    field = {
        "field": {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}},
        "queryRef": f"{table}.{name}",
        "nativeQueryRef": name,
    }
    if display:
        field["displayName"] = display
    return field


def column(table: str, name: str, display: str | None = None, active: bool = True) -> dict:
    field = {
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}},
        "queryRef": f"{table}.{name}",
        "nativeQueryRef": name,
    }
    if active:
        field["active"] = True
    if display:
        field["displayName"] = display
    return field


def m(name: str, display: str | None = None) -> dict:
    return measure("Metrics", name, display)


def sort_by(field: dict, direction: str = "Descending") -> dict:
    return {"sort": [{"field": field["field"], "direction": direction}], "isDefaultSort": True}


def categorical_filter(name: str, table: str, col: str, values: list, alias: str = "t") -> dict:
    """A visual-level 'this column is one of these values' filter."""
    return {
        "name": name,
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": col}},
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": alias, "Entity": table, "Type": 0}],
            "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": alias}},
                                            "Property": col}}],
                "Values": [[lit(v)["expr"]] for v in values],
            }}}],
        },
    }


# --------------------------------------------------------------------------------------------
# Container chrome
# --------------------------------------------------------------------------------------------


def chrome(title: str | None = None, subtitle: str | None = None, *,
           transparent: bool = False) -> dict:
    """Card background, hairline border and the small bold title every panel shares.

    subtitle is the second positional parameter and transparent is keyword-only: with them the
    other way round, chrome("Title", "Subtitle") put the caption into transparent and dropped it.
    """
    show = not transparent
    out = {
        "padding": obj(top=lit(8.0), bottom=lit(8.0), left=lit(10.0), right=lit(10.0)),
        "dropShadow": obj(show=lit(False)),
        "background": obj(show=lit(show), color=colour(CARD), transparency=lit(0.0)),
        "border": obj(show=lit(show), color=colour(RULE), radius=lit(4)),
    }
    if title:
        out["title"] = obj(show=lit(True), text=lit(title), fontSize=lit(10.5), bold=lit(True),
                           fontColor=colour(INK), heading=lit("Heading3"))
        if subtitle:
            out["subTitle"] = obj(show=lit(True), text=lit(subtitle), fontSize=lit(8.5),
                                  fontColor=colour(MUTED))
    else:
        out["title"] = obj(show=lit(False))
    return out


def visual(name: str, vtype: str, x: int, y: int, w: int, h: int, z: int,
           query: dict | None = None, objects: dict | None = None,
           container: dict | None = None, filters: list | None = None) -> dict:
    node: dict = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.5.0/schema.json",
        "name": name,
        "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z},
        "visual": {"visualType": vtype},
    }
    if query is not None:
        node["visual"]["query"] = query
    if objects:
        node["visual"]["objects"] = objects
    node["visual"]["visualContainerObjects"] = container or chrome()
    if filters:
        # filterConfig is a sibling of "visual" at the root, not a child of it.
        node["filterConfig"] = {"filters": filters}
    return node


# --------------------------------------------------------------------------------------------
# Reusable formatting blocks
# --------------------------------------------------------------------------------------------


def axis(show_title: bool = False, gridlines: bool = False, size: float = 8.5, **extra) -> list:
    return [{"properties": {
        "show": lit(True), "showAxisTitle": lit(show_title), "fontSize": lit(size),
        "labelColor": colour(MUTED), "gridlineShow": lit(gridlines),
        **({"gridlineColor": colour(RULE)} if gridlines else {}),
        **extra,
    }}]


def legend(show: bool = True, position: str = "Top") -> list:
    return [{"properties": {
        "show": lit(show), "position": lit(position), "showTitle": lit(False),
        "fontSize": lit(8.5), "labelColor": colour(MUTED),
    }}]


def no_labels() -> list:
    return [{"properties": {"show": lit(False)}}]


def data_labels(size: float = 8.5, units: str = "1", colour_hex: str = BODY) -> list:
    return [{"properties": {
        "show": lit(True), "fontSize": lit(size), "color": colour(colour_hex),
        "labelDisplayUnits": lit(units),
    }}]


def series_colour(mapping: dict[str, str]) -> list:
    return [obj_for(k, fill=colour(v)) for k, v in mapping.items()]


def value_colours(table: str, col: str, mapping: dict) -> list:
    return [obj_for_value(table, col, k, fill=colour(v)) for k, v in mapping.items()]


def line_style() -> list:
    return [{"properties": {
        "strokeWidth": lit(2), "lineStyle": lit("solid"), "showMarker": lit(False),
    }}]


def no_chrome() -> dict:
    return {
        "padding": obj(top=lit(0.0), bottom=lit(0.0), left=lit(0.0), right=lit(0.0)),
        "dropShadow": obj(show=lit(False)),
        "background": obj(show=lit(False)),
        "border": obj(show=lit(False)),
        "title": obj(show=lit(False)),
    }


def textbox(name: str, x: int, y: int, w: int, h: int, z: int, paragraphs: list,
            background: str | None = None) -> dict:
    """paragraphs: each is a list of runs, or a single run dict for a one-run paragraph."""
    out = []
    for para in paragraphs:
        runs = para if isinstance(para, list) else [para]
        text_runs = []
        for run in runs:
            style = {"fontSize": f"{run.get('size', 11)}pt", "color": run.get("color", BODY)}
            if run.get("bold"):
                style["fontWeight"] = "bold"
            if run.get("family"):
                style["fontFamily"] = run["family"]
            if run.get("spacing"):
                style["letterSpacing"] = run["spacing"]
            text_runs.append({"value": run["text"], "textStyle": style})
        node = {"textRuns": text_runs}
        if runs[0].get("align"):
            node["horizontalTextAlignment"] = runs[0]["align"]
        out.append(node)
    container = no_chrome()
    if background:
        container["background"] = obj(show=lit(True), color=colour(background),
                                      transparency=lit(0.0))
        container["padding"] = obj(top=lit(4.0), bottom=lit(4.0), left=lit(10.0),
                                   right=lit(10.0))
    node = visual(name, "textbox", x, y, w, h, z, container=container)
    node["visual"]["objects"] = {"general": [{"properties": {"paragraphs": out}}]}
    return node


def note(name: str, x: int, y: int, w: int, h: int, z: int, heading: str,
         lines: list[str]) -> dict:
    """A card of prose - used where the honest caveat needs more room than a subtitle."""
    paras: list = [[{"text": heading, "size": 10.5, "color": INK, "bold": True}]]
    for line in lines:
        paras.append([{"text": "", "size": 4, "color": BODY}])
        paras.append([{"text": line, "size": 9, "color": BODY}])
    node = textbox(name, x, y, w, h, z, paras)
    node["visual"]["visualContainerObjects"] = chrome()
    return node


def image(name: str, x: int, y: int, w: int, h: int, z: int, resource: str) -> dict:
    node = visual(name, "image", x, y, w, h, z, container=no_chrome())
    node["visual"]["objects"] = {
        "general": [{"properties": {"imageUrl": {"expr": {"ResourcePackageItem": {
            "PackageName": "RegisteredResources", "PackageType": 1, "ItemName": resource}}}}}],
        "imageScaling": [{"properties": {"imageScalingType": lit("Fit")}}],
    }
    return node


# Icons the KPI strips ask for; main() registers exactly these as report resources.
USED_ICONS: set[str] = set()


def kpi_card(name: str, x: int, y: int, w: int, h: int, z: int, measures: list[dict],
             filters: list | None = None, value_size: float = 17.0, icons: list[str] | None = None) -> dict:
    node = visual(
        name, "cardVisual", x, y, w, h, z,
        query={"queryState": {"Data": {"projections": measures}}},
        objects={
            "general": [{"properties": {}}],
            "value": [{"properties": {
                "fontSize": lit(value_size), "bold": lit(True), "fontColor": colour(INK),
                "fontFamily": lit("Segoe UI"), "horizontalAlignment": lit("Left"),
                # Without this the auto units turn 1,480 into "1K".
                "labelDisplayUnits": lit("1"),
            }, "selector": {"id": "default"}}],
            "label": [{"properties": {
                "show": lit(True), "fontSize": lit(8.5), "fontColor": colour(MUTED),
                "bold": lit(False), "position": lit("belowValue"),
                "horizontalAlignment": lit("Left"),
            }, "selector": {"id": "default"}}],
            "accentBar": [{"properties": {
                "show": lit(True), "color": colour(ACCENT), "width": lit(3),
            }, "selector": {"id": "default"}}],
        },
        filters=filters,
    )
    if icons:
        # One icon to the left of each value, from etl/milestone_icons.py.
        node["visual"]["objects"]["image"] = milestone_icons.card_images(measures, icons, w)
        USED_ICONS.update(icons)
    return node


def slicer(name: str, x: int, y: int, w: int, h: int, z: int, table: str, col: str,
           header: str, mode: str = "Dropdown") -> dict:
    return visual(
        name, "slicer", x, y, w, h, z,
        query={"queryState": {"Values": {"projections": [column(table, col)]}}},
        objects={
            "general": [{"properties": {"orientation": lit(0)}}],
            "data": [{"properties": {"mode": lit(mode)}}],
            "header": [{"properties": {
                "show": lit(True), "text": lit(header), "textSize": lit(8.5),
                "fontColor": colour(MUTED), "bold": lit(True),
            }}],
            "items": [{"properties": {
                "fontColor": colour(BODY), "textSize": lit(9.5), "background": colour(CARD),
            }}],
        },
    )


def table_visual(name: str, x: int, y: int, w: int, h: int, z: int, fields: list[dict],
                 sort: dict | None, title: str, subtitle: str | None = None,
                 filters: list | None = None, totals: bool = False,
                 columns: list[dict] | None = None) -> dict:
    """A flat ranked table, or with columns= a cross-tab. Built as a matrix: on Desktop 2.157 a
    tableEx generated this way rendered the column fields and silently dropped every measure."""
    rows = [f for f in fields if "Column" in f["field"]]
    values = [f for f in fields if "Measure" in f["field"]]
    state = {"Rows": {"projections": rows}, "Values": {"projections": values}}
    if columns:
        state["Columns"] = {"projections": columns}
    query: dict = {"queryState": state}
    if sort:
        query["sortDefinition"] = sort
    return visual(
        name, "pivotTable", x, y, w, h, z,
        query=query,
        objects={
            "grid": [{"properties": {
                "gridVertical": lit(False), "gridHorizontal": lit(True),
                "gridHorizontalColor": colour(RULE), "rowPadding": lit(3),
            }}],
            "columnHeaders": [{"properties": {
                "fontSize": lit(9.0), "bold": lit(True), "fontColor": colour(INK),
                "backColor": colour(CARD), "alignment": lit("Right"),
            }}],
            "rowHeaders": [{"properties": {
                "fontSize": lit(9.0), "fontColor": colour(BODY), "backColor": colour(CARD),
            }}],
            "values": [{"properties": {
                "fontSize": lit(9.0), "fontColorPrimary": colour(BODY),
                "backColorPrimary": colour(CARD), "backColorSecondary": colour(CARD),
            }}],
            "subTotals": [{"properties": {"rowSubtotals": lit(totals),
                                          "columnSubtotals": lit(totals)}}],
        },
        container=chrome(title, subtitle=subtitle),
        filters=filters,
    )


def chart(name: str, vtype: str, x: int, y: int, w: int, h: int, z: int, category: dict,
          values: list[dict], title: str, subtitle: str | None = None, *,
          series: dict | None = None, tooltips: list[dict] | None = None,
          sort: dict | None = None, colours: list | None = None, labels: list | None = None,
          show_legend: bool = False, filters: list | None = None) -> dict:
    state: dict = {"Category": {"projections": [category]}, "Y": {"projections": values}}
    if series:
        state["Series"] = {"projections": [series]}
    if tooltips:
        state["Tooltips"] = {"projections": tooltips}
    objects: dict = {
        "categoryAxis": axis(), "valueAxis": axis(gridlines=True),
        "legend": legend(show_legend), "labels": labels or no_labels(),
    }
    if vtype == "lineChart":
        objects["lineStyles"] = line_style()
    if colours:
        objects["dataPoint"] = colours
    query: dict = {"queryState": state}
    if sort:
        query["sortDefinition"] = sort
    return visual(name, vtype, x, y, w, h, z, query=query, objects=objects,
                  container=chrome(title, subtitle), filters=filters)


# --------------------------------------------------------------------------------------------
# Masthead
# --------------------------------------------------------------------------------------------


def masthead(slug: str, title: str, standfirst: str, ref: str) -> list[dict]:
    return [
        textbox(f"vBand{slug}", 0, 0, CANVAS_W, 60, 50, [
            [{"text": "", "size": 6, "color": INK}],
        ], background=INK),
        image(f"vMark{slug}", 24, 15, 60, 30, 60, MARK_NAME),
        textbox(f"vWordmark{slug}", 84, 15, 260, 32, 70, [
            [{"text": "Milestone ", "size": 15, "color": CARD, "bold": True},
             {"text": "BI", "size": 15, "color": WORDMARK, "bold": True}],
        ]),
        textbox(f"vRef{slug}", 1016, 22, 400, 22, 80, [
            [{"text": ref, "size": 8, "color": ACCENT, "bold": True, "family": "Consolas",
              "spacing": "2px", "align": "right"}],
        ]),
        textbox(f"vTitle{slug}", 24, 74, 1000, 40, 90, [
            [{"text": title, "size": 22, "color": INK, "bold": True}],
        ]),
        textbox(f"vStand{slug}", 24, 114, 1030, 46, 95, [
            [{"text": standfirst, "size": 10, "color": BODY}],
        ]),
    ]


def page(name: str, display: str) -> dict:
    return {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.0.0/schema.json",
        "name": name,
        "displayName": display,
        "displayOption": "FitToPage",
        "height": CANVAS_H,
        "width": CANVAS_W,
        "objects": {
            "background": obj(color=colour(PAPER), transparency=lit(0.0)),
            "displayArea": obj(verticalAlignment=lit("Top")),
        },
    }


GROUP_COLOURS = {"Voluntary": ACCENT, "Involuntary": INK_FILL, "Retirement": LIGHT}
STATUS_COLOURS = {"Employed": INK_FILL, "Left": ACCENT}

SL_Y, SL_H = 74, 84
# The period card is the wider of the pair: 'Aug 2018 to Aug 2023' needs about 160px of text
# and the card's own padding takes 70 more.
SL1_X, SL1_W, SL2_X, SL2_W = 1064, 112, 1176, 240


def year_controls(slug: str) -> list[dict]:
    return [
        slicer(f"vYear{slug}", SL1_X, SL_Y, SL1_W, SL_H, 400, "Date", "Year", "YEAR"),
        kpi_card(f"vPeriod{slug}", SL2_X, SL_Y, SL2_W, SL_H, 410,
                 [m("Report Period", "Figures for")], value_size=11.0),
    ]


# --------------------------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------------------------


def page_overview() -> tuple[dict, list[dict]]:
    v: list[dict] = []
    v += masthead(
        "Ovr",
        "Workforce, August 2018 to August 2023",
        "3,000 people over five years, 1,533 of whom have left. Employed or left is decided by "
        "each person's own start and exit dates - the HR system's status field contradicts "
        "them for 1,146 people. The cards show the last twelve months in view.",
        "01 / OVERVIEW",
    )
    v += year_controls("Ovr")

    # Markup and measures in html_panels.py.
    v.append(milestone_html.html(
        "vKpiOvr", 24, 176, 1392, milestone_kpi.HEIGHT, 500, html_panels.ENTITY, html_panels.CARDS_MEASURE,
        milestone_kpi.CSS, "Cards: headcount, joiners, leavers, turnover and the share who left in year one, each with the change on the year before and both years by month.", "Nothing matches these choices."))

    v.append(chart(
        "vHeadcount", "lineChart", 24, 364, 900, 248, 600,
        column("Date", "Month Start", "Month"), [m("Headcount")],
        "Headcount at each month-end",
        "Builds for four years, peaks at the end of 2022, and falls through 2023 as leavers "
        "outrun joiners",
        sort=sort_by(column("Date", "Month Start"), "Ascending"),
        colours=series_colour({"Metrics.Headcount": INK_FILL}),
    ))

    v.append(table_visual(
        "vYears", 940, 364, 476, 248, 610,
        [
            column("Date", "Year"),
            m("Joiners", "Joiners"),
            m("Leavers", "Leavers"),
            m("Net Change", "Net"),
            m("Average Headcount", "Avg headcount"),
            m("Annualised Turnover %", "Turnover"),
        ],
        sort_by(column("Date", "Year"), "Ascending"),
        "Year by year",
        "2018 holds five months and 2023 seven; turnover is annualised over the months present",
    ))

    v.append(chart(
        "vFlows", "clusteredColumnChart", 24, 628, 452, 248, 620,
        column("Date", "Year"), [m("Joiners"), m("Leavers")],
        "Joiners and leavers by year",
        "Leavers rise every year; in 2023 they overtake joiners",
        sort=sort_by(column("Date", "Year"), "Ascending"),
        colours=series_colour({"Metrics.Joiners": INK_FILL, "Metrics.Leavers": ACCENT}),
        show_legend=True,
    ))

    v.append(table_visual(
        "vDepts", 492, 628, 924, 248, 630,
        [
            column("Employee", "Department"),
            m("Headcount", "Headcount"),
            m("Joiners", "Joiners"),
            m("Leavers", "Leavers"),
            m("Annualised Turnover %", "Turnover"),
            m("Early Leaver Share %", "Year-one leavers"),
            m("Engagement Score", "Engagement"),
        ],
        sort_by(m("Headcount")),
        "By department",
        "Production is two thirds of the workforce, so it sets every company-wide rate",
    ))

    return page("pgOverview", "Overview"), v


def page_attrition() -> tuple[dict, list[dict]]:
    v: list[dict] = []
    v += masthead(
        "Att",
        "Who leaves, and when",
        "Nearly half of everyone who leaves goes inside their first year, so attrition here is "
        "a hiring and onboarding question before it is a retention one. Leavers are counted "
        "on their exit date, including the 991 people the HR system still lists as Active.",
        "02 / ATTRITION",
    )
    v += year_controls("Att")

    v.append(kpi_card("vKpiAtt", 24, 176, 1392, 92, 500, [
        m("Leavers", "Leavers"),
        m("Turnover 12M %", "Turnover, last 12 months"),
        m("Early Leaver Share %", "Left in year one"),
        m("Median Tenure at Exit", "Median years at exit"),
        m("Voluntary Share %", "Voluntary"),
    ], icons=["exit", "repeat", "stopwatch", "hourglass", "percent"]))

    # Of every 100 people hired, how many are still here: markup and measure in html_panels.py.
    v.append(milestone_html.html(
        "vStay", 24, 284, 900, 300, 600, html_panels.ENTITY, html_panels.STAY_MEASURE, html_panels.STAY_CSS,
        "Bars: of every 100 people hired, how many are still employed each month for three years after joining.",
        "Nobody was hired in this period."))

    v.append(chart(
        "vRolling", "lineChart", 940, 284, 476, 300, 610,
        column("Date", "Month Start", "Month"), [m("Turnover 12M %", "Turnover, rolling 12 months")],
        "Rolling twelve-month turnover",
        "Leavers in the twelve months to each month-end, over average headcount",
        sort=sort_by(column("Date", "Month Start"), "Ascending"),
        colours=series_colour({"Metrics.Turnover 12M %": ACCENT}),
    ))

    v.append(chart(
        "vReasons", "columnChart", 24, 600, 452, 276, 620,
        column("Date", "Year"), [m("Leavers")],
        "Leavers by reason and year",
        "Voluntary merges the source's 'Voluntary' and 'Resignation'",
        series=column("Employee", "Leaver Group", active=False),
        sort=sort_by(column("Date", "Year"), "Ascending"),
        colours=value_colours("Employee", "Leaver Group", GROUP_COLOURS), show_legend=True,
    ))

    v.append(chart(
        "vDeptTurnover", "barChart", 492, 600, 452, 276, 630,
        column("Employee", "Department"), [m("Annualised Turnover %", "Turnover")],
        "Annualised turnover by department",
        tooltips=[m("Leavers"), m("Average Headcount", "Avg headcount")],
        sort=sort_by(m("Annualised Turnover %")),
        colours=series_colour({"Metrics.Annualised Turnover %": INK_FILL}), labels=data_labels(),
    ))

    v.append(note(
        "vReasonNote", 960, 600, 456, 276, 640,
        "Four reasons, in equal measure",
        ["The source's four termination types arrive in almost exactly equal numbers - 388, "
         "388, 380 and 377 - and a quarter of all exits are retirements, from a workforce whose "
         "median service at exit is about a year.",
         "That is the signature of generated data. The split is shown because it is in the "
         "file; nothing on this page is built on it.",
         "Tenure and timing are the parts of this dataset that behave like a real workforce, "
         "and they are what the page leads with."],
    ))

    return page("pgAttrition", "Attrition"), v


def page_engagement() -> tuple[dict, list[dict]]:
    v: list[dict] = []
    v += masthead(
        "Eng",
        "Engagement and learning",
        "One survey response and one training record per person, August 2022 to August 2023. "
        "Over four in ten are dated when the person did not work here. Headline figures count "
        "in-employment records only; the rest are shown beside them, not quietly dropped.",
        "03 / ENGAGEMENT & LEARNING",
    )
    v += year_controls("Eng")

    v.append(kpi_card("vKpiEng", 24, 176, 1392, 92, 500, [
        m("Engagement Score", "Engagement, 1-5"),
        m("Satisfaction Score", "Satisfaction, 1-5"),
        m("Work-Life Balance Score", "Work-life balance, 1-5"),
        m("Completion Rate %", "Training completed or passed"),
        m("Training Cost", "Training cost, in employment"),
    ], icons=["heart-pulse", "smile", "scales", "cap", "coin"]))

    v.append(chart(
        "vEngDept", "clusteredBarChart", 24, 284, 452, 300, 600,
        column("Employee", "Department"),
        [m("Engagement Score", "In employment"),
         m("Engagement Score (all responses)", "All responses")],
        "Engagement by department",
        "The two means barely differ - the problem is that the rows exist at all",
        sort=sort_by(m("Engagement Score")),
        colours=series_colour({"Metrics.Engagement Score": INK_FILL,
                               "Metrics.Engagement Score (all responses)": LIGHT}),
        show_legend=True,
    ))

    v.append(table_visual(
        "vPrograms", 492, 284, 924, 300, 610,
        [
            column("Program", "Program"),
            m("Training Records", "Records"),
            m("Completion Rate %", "Completed"),
            m("Training Days", "Days"),
            m("Training Cost", "Cost"),
            m("Cost per Record", "Per record"),
            m("Training Cost Outside Employment", "Cost, not employed"),
        ],
        sort_by(m("Training Cost")),
        "Training by programme",
        "The last column is spend booked against people who had not started or had already left",
    ))

    v.append(chart(
        "vCostSplit", "clusteredColumnChart", 24, 600, 700, 276, 620,
        column("Program", "Program"),
        [m("Training Cost", "In employment"),
         m("Training Cost Outside Employment", "Not employed at the time")],
        "Training cost by programme, and who it was spent on",
        sort=sort_by(m("Training Cost")),
        colours=series_colour({"Metrics.Training Cost": INK_FILL,
                               "Metrics.Training Cost Outside Employment": ACCENT}),
        show_legend=True,
    ))

    v.append(note(
        "vCostNote", 740, 600, 676, 276, 630,
        "$735,145 of training nobody can place",
        ["1,317 of the 3,000 training records are dated outside the person's employment - 288 "
         "before they started and 1,029 after they left. They carry 44% of the recorded cost.",
         "The engagement survey has the same shape: 1,338 responses from people who did not "
         "work here on the survey date.",
         "In a real HR estate this is a join problem - training and survey systems keyed on an "
         "ID that was reused, or never closed when someone left. Either way the fix belongs "
         "upstream; the report's job is to count it rather than average it in."],
    ))

    return page("pgEngagement", "Engagement & learning"), v


def page_quality() -> tuple[dict, list[dict]]:
    v: list[dict] = []
    v += masthead(
        "Dq",
        "What the source gets wrong",
        "Every figure in this report rests on four decisions about the data. This page shows "
        "the evidence for each, so a reviewer can disagree with a decision rather than having "
        "to find it.",
        "04 / DATA QUALITY",
    )

    v.append(kpi_card("vKpiDq", 24, 176, 1392, 92, 500, [
        m("Employees", "Employee records"),
        m("Status Conflicts", "Status contradicts dates"),
        m("Status Conflict Rate %", "Share of records"),
        m("Surveys Outside Employment", "Surveys, not employed"),
        m("Training Records Outside Employment", "Training, not employed"),
    ], icons=["database", "warning", "percent", "clipboard-x", "cap"]))

    v.append(table_visual(
        "vStatusMatrix", 24, 284, 700, 300, 600,
        [column("Employee", "Source Status", "HR system says"), m("Employees", "People")],
        None,
        "HR-system status against the dates",
        "Rows are what the system says; columns are what the start and exit dates say",
        totals=True,
        columns=[column("Employee", "Status", "Dates say")],
    ))

    v.append(note(
        "vStatusNote", 740, 284, 676, 300, 610,
        "Status is taken from the dates",
        ["991 people are 'Active' with an exit date that has already passed. All 69 'Future "
         "Start' employees started years ago, and every one of them has since left. All 86 on "
         "'Leave of Absence' have an exit date too.",
         "A status field is a label someone has to remember to update; an exit date is an "
         "event. Where they disagree the report believes the event, and keeps the label beside "
         "it as 'Source Status' so the disagreement stays visible.",
         "Counted the other way - Active, on leave or starting - headcount at August 2023 "
         "would read 2,613 against 1,480 from the dates: 77% too high."],
    ))

    v.append(note(
        "vRecruitNote", 24, 600, 452, 276, 620,
        "Recruitment is not this company's",
        ["The applicant file's IDs run 1001 to 4000, exactly like employee IDs, so it joins "
         "perfectly - to the wrong people. On a shared ID, 0 of 3,000 names match.",
         "None of the 3,000 applicants applied for a job title that exists in the company, and "
         "every one pairs a US state with a country that is not the US.",
         "It is tested in the build and left out of the model. A funnel built on it would be a "
         "funnel of someone else's vacancies."],
    ))

    v.append(note(
        "vEventsNote", 492, 600, 452, 276, 630,
        "Events outside employment",
        ["Surveys and training are linked to employees by ID, and the link holds for all "
         "3,000. The dates do not: 1,338 surveys and 1,317 training records fall before the "
         "person started or after they left.",
         "Each carries an 'In Employment' flag. Headline measures use in-employment records; "
         "the naive figure sits beside them on page 3."],
    ))

    v.append(note(
        "vSmallNote", 960, 600, 456, 276, 640,
        "Smaller fixes, all in the ETL",
        ["Department has a trailing space on all 2,020 Production rows - trimmed, or Production "
         "becomes two departments the day a clean source joins it.",
         "Two date formats: dd-Mon-yy for most fields, dd-mm-yyyy for birth and survey dates - "
         "proven day-first because the first number exceeds 12 in 1,823 rows and the second "
         "never does.",
         "Names, emails, supervisor names and dates of birth are dropped before the model sees "
         "them. Age survives only as a band."],
    ))

    return page("pgQuality", "Data quality"), v


# --------------------------------------------------------------------------------------------
# Theme and writers
# --------------------------------------------------------------------------------------------


def theme() -> dict:
    return {
        # Desktop caches themes by name, and the name must match the filename exactly.
        "name": THEME_NAME,
        "dataColors": [INK_FILL, ACCENT, SLATE, LIGHT, GOOD, BAD, ACCENT_TEXT, MUTED],
        "background": PAPER,
        "foreground": BODY,
        "tableAccent": INK,
        "good": GOOD,
        "neutral": MUTED,
        "bad": BAD,
        "textClasses": {
            "title": {"fontFace": "Segoe UI Semibold", "fontSize": 14, "color": INK},
            "header": {"fontFace": "Segoe UI Semibold", "fontSize": 11, "color": INK},
            "label": {"fontFace": "Segoe UI", "fontSize": 9, "color": BODY},
            "callout": {"fontFace": "Segoe UI", "fontSize": 20, "color": INK},
        },
        "visualStyles": {
            "*": {
                "*": {
                    "background": [{"show": True, "color": {"solid": {"color": CARD}}}],
                    "border": [{"show": True, "color": {"solid": {"color": RULE}}, "radius": 4}],
                    "padding": [{"top": 8, "bottom": 8, "left": 10, "right": 10}],
                    "dropShadow": [{"show": False}],
                }
            }
        },
    }


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # No BOM: a BOM breaks .platform and PBIR parsing. newline="\n" because write_text otherwise
    # uses the platform ending, and the repo is normalised to LF.
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")


def rmtree_retry(path: Path) -> None:
    """OneDrive intermittently holds a directory handle open; the files are gone by then."""
    for attempt in range(4):
        try:
            shutil.rmtree(path)
            return
        except FileNotFoundError:
            return
        except PermissionError:
            if attempt == 3:
                shutil.rmtree(path, ignore_errors=True)
                return
            time.sleep(0.4)


def page_definitions() -> tuple[dict, list[dict]]:
    """The model's own data dictionary, generated by etl/milestone_dictionary.py."""
    return milestone_dictionary.build_page(DICTIONARY)


# --------------------------------------------------------------------------------------------
# About and How to use (etl/report_help.py)
# --------------------------------------------------------------------------------------------
# What each page's interactions are, written here beside the pages that create them: when an
# interaction changes, change its line in the same edit.

HELP_PAGES = ("pgAbout", "pgGuide")

# (question, audience, how to use it) for every visible page except Definitions.
PAGE_HELP = {
    "pgGlance": (
        "How does one year look against the year before?",
        "A people team, as the page it opens first",
        ["Pick a year with the buttons. Department, Business unit and Job role narrow every tile, "
         "chart and title.",
         "Tiles compare with the same months of the year before; 2019 has none.",
         "The rail on the left opens the five analysis pages."]),
    "pgOverview": (
        "How has the workforce changed from 2018 to 2023?",
        "A people team wanting the five-year picture",
        ["Year dropdown, top right: all years until you pick one. Figures for names the period.",
         "Click a year or department row to filter the other visuals."]),
    "pgAttrition": (
        "Who leaves, and how long had they stayed?",
        "Whoever owns hiring, onboarding and retention",
        ["Year dropdown filters the page.",
         "The bars follow the people hired in the year picked. Hover one for its figure."]),
    "pgEngagement": (
        "How engaged are people, and where does training go?",
        "Owners of the survey and of training spend",
        ["Year dropdown filters the page. Surveys and training run Aug 2022 to Aug 2023 only.",
         "Headline figures count records dated in employment; the rest sit beside them."]),
    "pgQuality": (
        "What does the source get wrong, and what was done?",
        "Reviewers checking the data decisions",
        ["No slicers: the page always shows the whole file.",
         "Click a cell in the status matrix to filter the cards above it."]),
    "pgYearOnYear": (
        "How does a year compare with the same months before?",
        "A people team comparing one year with another",
        ["Pick a year, then Prior year or Two years back. Only whole months both years have are "
         "compared.",
         "Filters opens Business unit and Employee type; close it with Done or a click on the "
         "dimmed page.",
         "Headcount, Joiners, Leavers switch the monthly charts; Top, Bottom flips the division "
         "table."]),
    motion_page.PAGE_NAME: (
        "What does the turnover rate look like in people?",
        "Anyone new to the report",
        ["Pick a department, top right, and the dots fall again.",
         "Point at a month on the lower left for its joiners and leavers."]),
}

# Data visuals whose title is a measure, so rh.chart_titles cannot read it: name -> label.
DYNAMIC_TITLES = {
    "vDeptGlance2": "Headcount by department", "vGenderGlance": "Headcount by gender",
    "vUnitGlance2": "Headcount by business unit", "vLineGlance": "Month-end headcount against the year before",
    "vTypeGlance": "Headcount by employee type", "vRolesGlance": "Top five job roles",
    "vTurnGlance": "Turnover by department", "vPerfGlance": "Headcount by performance rating",
    "vLineYoy": "Headcount, joiners or leavers by month", "vVarYoy": "Change on the comparison, by month",
    "vDeptYoy": "Turnover by department, both years", "vDivYoy": "Top or bottom 8 divisions by change in leavers",
}

HELP_THEME = rh.Theme(text=INK, muted=MUTED, rule=RULE, card=CARD, primary=INK, on_primary=CARD,
                      soft=PAPER, good=GOOD, neutral=MUTED, bad=BAD)

HELP_INFO = rh.ReportInfo(
    purpose="Headcount, joiners and leavers, turnover, engagement and training over five years of "
            "HR records, with the source's faults shown.",
    audience="A people team, and anyone reviewing the model and how it was built.",
    data_notes=[
        "Employee/HR Dataset (All in One) on Kaggle, CC0 1.0. The data is synthetic: the four leaver "
        "reasons arrive in near-equal numbers.",
        "3,000 people, August 2018 to August 2023. 2018 holds five months and 2023 seven; the last "
        "event is 6 August 2023.",
        "Employed or left comes from start and exit dates, not the HR system's status, which "
        "contradicts them for 1,146 people.",
        "Headcount is read at month-ends, never summed. Turnover is leavers over average headcount, "
        "annualised over the months present.",
        "Surveys and training run Aug 2022 to Aug 2023. Headline figures use records dated in "
        "employment; the rest sit beside them.",
        "Costs are in dollars. Names, emails and dates of birth are dropped; the recruitment file "
        "is not this company's and is left out.",
    ],
    built_from="Everything is text generated by Python in etl/: the star schema, the TMDL model and "
               "these PBIR pages. Scripts recompute the figures in pandas and compare them with the "
               "live model.",
    links=[("Read the case study", "https://www.milestonebi.com/workforce-analytics/"),
           ("Read the source", "https://github.com/owilliams84/powerbi-workforce-analytics")],
    coverage_measure="About Data Coverage",
    getting_around=[
        "Use the page tabs, the Open page buttons on About, or the rail on At a glance.",
        "Buttons need Ctrl+click in Power BI Desktop and a plain click in the Service.",
        "Definitions lists every measure: its description, formula and what depends on it.",
        "Hover a bar, point or cell for its values.",
    ],
    filtering=[
        "Slicers are not synced: a page's year applies to that page only.",
        "At a glance and Year on year open on 2023 and always have one year picked.",
        "Overview, Attrition and Engagement show all years until you pick one.",
        "Turnover in motion filters by department; Data quality has no slicers.",
        "Click a bar or row to filter the rest of the page; click it again to clear.",
    ],
    colour_notes=[
        "Black and orange tell two series apart, such as joiners (black) and leavers (orange).",
        "On At a glance and Year on year, green is better and red worse, so rising turnover is red.",
        "A dashed slate line is the comparison year.",
        "On Engagement, grey is all responses and orange is cost booked to people not employed then.",
    ],
)


def help_masthead(slug: str, title: str, ref: str, period_measure: str | None = None,
                  period_width: int = 420) -> list[dict]:
    """The report's own masthead for report_help's pages: no standfirst, the title raised a
    little (as on At a glance) and the coverage line under it."""
    v = [n for n in masthead(slug, title, "", ref) if n["name"] != f"vStand{slug}"]
    for n in v:
        if n["name"] == f"vTitle{slug}":
            n["position"]["y"] = 64
    if period_measure:
        v.append(milestone_pbir.dynamic_text(f"vPeriod{slug}", 18, 103, period_width, 24, 92,
                                             milestone_pbir.Fields("Metrics").expr(period_measure),
                                             size=10.0, color=MUTED))
    return v


def visual_titles(visuals: list[dict]) -> list[str]:
    """rh.chart_titles, widened: it skips clustered charts and titles that are measures."""
    rows = []
    for v in milestone_kpi.titled(visuals, html_panels.HELP):
        vt = v["visual"]["visualType"]
        if not (vt.endswith("Chart") or vt in ("pivotTable", "tableEx")):
            continue
        t = v["visual"].get("visualContainerObjects", {}).get("title", [{}])[0].get("properties", {}).get("text", {})
        text = t.get("expr", {}).get("Literal", {}).get("Value")
        label = DYNAMIC_TITLES.get(v["name"]) or (text.strip("'") if text else None)
        if label:
            rows.append((v["position"]["y"] // 40, v["position"]["x"], label))
    return [r[2] for r in sorted(rows)]


def help_pages(built: list[tuple[dict, list[dict]]]) -> list[tuple[dict, list[dict]]]:
    pages = []
    for pg, visuals in built:
        if pg["name"] not in PAGE_HELP:
            continue
        question, audience, how_to = PAGE_HELP[pg["name"]]
        ref = next(n for n in visuals if n["name"].startswith("vRef"))
        ref = ref["visual"]["objects"]["general"][0]["properties"]["paragraphs"][0]["textRuns"][0]["value"][:2]
        pages.append(rh.PageInfo(name=pg["name"], title=pg["displayName"], ref=ref, question=question,
                                 audience=audience, how_to=how_to, visuals=motion_page.VISUALS if pg["name"] == motion_page.PAGE_NAME
                                 else visual_titles(visuals)))
    definitions = next(pg["name"] for pg, _ in built if pg["name"] == "pgDefinitions")
    tables = ROOT / f"{NAME}.SemanticModel" / "definition" / "tables"
    measures = rh.measure_docs([tables / f"{t}.tmdl" for t in ("Metrics", "Glance Metrics", "YoY Metrics")])
    about = rh.about_page(milestone_pbir, HELP_THEME, help_masthead, HELP_PAGES[0], HELP_PAGES[1], HELP_INFO,
                          pages, definitions_page=definitions)
    guide = rh.guide_page(milestone_pbir, HELP_THEME, help_masthead, HELP_PAGES[1], HELP_INFO, pages, measures,
                          definitions_page=definitions)
    return [about, guide]


def main() -> None:
    if PAGES.exists():
        rmtree_retry(PAGES)

    bookmarks_dir = REPORT / "definition" / "bookmarks"
    if bookmarks_dir.exists():
        rmtree_retry(bookmarks_dir)

    # Page 05 is built on the milestone_pbir library and brings its filter-panel bookmarks.
    bookmarks: list[dict] = []

    def page_year_on_year() -> tuple[dict, list[dict]]:
        pg, visuals, marks = yoy_page.build()
        bookmarks.extend(marks)
        return pg, visuals

    def page_glance() -> tuple[dict, list[dict]]:
        pg, visuals, marks = glance_page.build()
        bookmarks.extend(marks)
        return pg, visuals

    # The landing page goes first; pages 01-06 keep their numbers. About and How to use go in
    # front of it, built last because they read the other pages' visuals.
    builders = [page_glance, page_overview, page_attrition, page_engagement, page_quality, page_year_on_year,
                lambda: motion_page.build(masthead, slicer), page_definitions]
    built = [build() for build in builders]
    order: list[str] = []
    total_visuals = 0

    for pg, visuals in help_pages(built) + built:
        page_dir = PAGES / pg["name"]
        write_json(page_dir / "page.json", pg)
        names = set()
        for node in visuals:
            if node["name"] in names:
                print(f"ERROR: duplicate visual name {node['name']} on {pg['name']}",
                      file=sys.stderr)
                sys.exit(1)
            names.add(node["name"])
            write_json(page_dir / "visuals" / node["name"] / "visual.json", node)
        order.append(pg["name"])
        total_visuals += len(visuals)
        print(f"  {pg['name']:14s} {len(visuals):2d} visuals  ({pg['displayName']})")

    stale = [d for d in PAGES.rglob("visuals/*")
             if d.is_dir() and not (d / "visual.json").exists()]
    for d in stale:
        rmtree_retry(d)
        if d.exists():
            print(f"ERROR: could not remove stale visual directory {d}. "
                  f"Close Power BI Desktop and run again.", file=sys.stderr)
            sys.exit(1)
        print(f"  swept stale visual directory {d.name}")

    write_json(PAGES / "pages.json", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.0.0/schema.json",
        "pageOrder": order,
        "activePageName": order[0],
    })

    for mark in bookmarks:
        write_json(bookmarks_dir / f"{mark['name']}.bookmark.json", mark)
    write_json(bookmarks_dir / "bookmarks.json", milestone_pbir.bookmarks_metadata(bookmarks))

    write_json(REPORT / "definition" / "version.json", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json",
        "version": "2.0.0",
    })

    write_json(REPORT / "definition" / "report.json", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.3.0/schema.json",
        "themeCollection": {
            "baseTheme": {
                "name": "CY25SU12",
                "reportVersionAtImport": {"visual": "2.12.0", "report": "3.4.0",
                                          "page": "2.3.1"},
                "type": "SharedResources",
            },
            "customTheme": {
                "name": THEME_NAME,
                "reportVersionAtImport": {"visual": "2.12.0", "report": "3.4.0",
                                          "page": "2.3.1"},
                "type": "RegisteredResources",
            },
        },
        "objects": {
            "section": [{"properties": {"verticalAlignment": lit("Top")}}],
            "outspacePane": [{"properties": {"expanded": lit(False)}}],
        },
        # The AppSource visual page 06 uses. Desktop and the Service download it when the report opens.
        "publicCustomVisuals": [milestone_html.HTML_VISUAL],
        "resourcePackages": [
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": THEME_NAME, "path": THEME_NAME, "type": "CustomTheme"},
                       {"name": MARK_NAME, "path": MARK_NAME, "type": "Image"}]
                      + [{"name": n, "path": n, "type": "Image"} for n in glance_page.resources()]
                      + [{"name": n, "path": n, "type": "Image"}
                         for n in milestone_icons.resources(USED_ICONS)]},
            {"name": "SharedResources", "type": "SharedResources",
             "items": [{"name": "CY25SU12", "path": "BaseThemes/CY25SU12.json",
                        "type": "BaseTheme"}]},
        ],
        "settings": {"useStylableVisualContainerHeader": True, "useEnhancedTooltips": False},
    })

    RESOURCES.mkdir(parents=True, exist_ok=True)
    write_json(RESOURCES / THEME_NAME, theme())
    shutil.copyfile(ASSETS / "milestone-mark.svg", RESOURCES / MARK_NAME)
    for icon_file, svg in milestone_icons.resources(USED_ICONS).items():
        (RESOURCES / icon_file).write_text(svg, encoding="utf-8", newline="\n")
    for name, svg in glance_page.resources().items():
        (RESOURCES / name).write_text(svg, encoding="utf-8", newline="\n")

    write_json(REPORT / "definition.pbir", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0",
        "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}},
    })

    write_json(REPORT / ".platform", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Report", "displayName": NAME},
        "config": {"version": "2.0", "logicalId": "5e2a9c47-8d13-4f6b-b0e5-3a7c1d9f2e68"},
    })

    write_json(ROOT / f"{NAME}.pbip", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0",
        "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True},
    })

    print(f"\n{len(order)} pages, {total_visuals} visuals written")


if __name__ == "__main__":
    main()
