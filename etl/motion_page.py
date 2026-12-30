"""Page 06, Turnover in Motion - the report half. Called from build_report.py.

Page 02's turnover, shown as people leaving, by the HTML Content Secure visual from AppSource.
Pages 02 and 05 stay as they are: their tables sort and export, and need no installed visual.
"""

from __future__ import annotations

from milestone_html import html
from milestone_pbir import MUTED, Fields, dynamic_text, page
from motion_templates import CSS

PAGE_NAME = "pgInMotion"
REF = "06 / TURNOVER IN MOTION"
ENTITY = "Motion Metrics"
EMPTY = "Nobody in this selection."

VISUALS = ["Turnover as people in every 100, in a sentence",
           "Of every 100 people, how many left each year, in motion",
           "Joiners and leavers by month",
           "Hiring needed to hold headcount",
           "Leavers by time served"]


def build(masthead, slicer) -> tuple[dict, list[dict]]:
    """masthead and slicer are build_report's own, so the page matches the others."""
    # No title or standfirst: the headline measure is both.
    v = [n for n in masthead("Motion", "", "", REF) if n["name"] not in ("vTitleMotion", "vStandMotion")]

    def panel(name, x, y, w, h, z, measure, alt, card=True):
        return html(name, x, y, w, h, z, ENTITY, measure, CSS, alt, EMPTY, card)

    v += [
        panel("vHeadMotion", 24, 72, 1150, 82, 100, "Motion Headline HTML",
              "Headline: the rate people are leaving at, and what it did to headcount", card=False),
        slicer("vDeptMotion", 1190, 70, 226, 84, 200, "Employee", "Department", "DEPARTMENT"),
        panel("vYearsMotion", 24, 164, 1392, 476, 300, "Motion Years HTML",
              "Five blocks of 100 dots, one for each year from 2019 to 2023. The dots that left turn red and fall into a pile below"),
        panel("vMonthsMotion", 24, 656, 624, 196, 310, "Motion Months HTML",
              "Joiners above the line and leavers below it for each month since January of the year before the latest"),
        panel("vHiringMotion", 664, 656, 368, 196, 320, "Motion Hiring HTML",
              "People hired and leaving a month, and the hiring needed to hold headcount"),
        panel("vTenureMotion", 1048, 656, 368, 196, 330, "Motion Tenure HTML",
              "Leavers by how long they had stayed"),
        dynamic_text("vFootMotion", 18, 858, 1398, 28, 400, Fields(ENTITY).expr("Motion Footnote"), size=9.0, color=MUTED),
    ]
    return page(PAGE_NAME, "Turnover in motion"), v
