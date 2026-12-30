"""The HTML and CSS behind page 06, Turnover in Motion. See etl/milestone_html.py for how it is used.

Each year is a block of 100 dots, one for each person in every 100. The dots that left sit in a pile
below, and the animation starts each one, black, in the place it left. The measures write only which
places emptied (a = column, b = row); where a dot lands is its order in the pile, so the stylesheet
works out every path.
"""

from __future__ import annotations

from milestone_html import BASE_CSS, STILL

PITCH, DROP = 16, 184                       # px between dots, px from the top of a block to its pile
UP, DOWN = 36, 58                           # px for the tallest joiner and leaver bars

_RULES = []
for _n in range(10):
    _RULES.append(f".a{_n} {{ --a: {_n}; }} .b{_n} {{ --b: {_n}; }}")
    _RULES.append(f".pile i:nth-child(10n+{_n + 1}) {{ --c: {_n}; }}")
    _RULES.append(f".pile i:nth-child(n+{10 * _n + 1}) {{ --d: {_n}; }}")
for _n in range(5):
    _RULES.append(f".y{_n} {{ left: {44 + 274 * _n}px; --t: {0.4 + 0.7 * _n:.1f}s; }}")

CSS = BASE_CSS + """
.year { position: absolute; top: 72px; width: 230px; }
.year p { font-size: 17px; line-height: 28px; font-weight: 600; color: #000000; }
.year p b { margin-left: 10px; font-size: 24px; font-weight: 600; color: #B3261E; animation: show .4s ease-out calc(var(--t) + .5s) backwards; }
.block, .pile { position: absolute; left: 0; display: grid; grid-template-columns: repeat(10, 12px); gap: 4px; }
.block { top: 40px; }
.pile { top: """ + str(40 + DROP) + """px; }
.block i, .pile i { display: block; width: 12px; height: 12px; border-radius: 50%; background: #000000; }
.block .o { background: transparent; border: 1.5px solid #D1D1D6; }
.pile i { background: #B3261E; animation: drop .6s cubic-bezier(.5,0,.8,.6) calc(var(--t) + var(--c) * .014s + var(--d) * .14s) backwards; }
@keyframes drop { from { background: #000000; transform: translate(calc((var(--a) - var(--c)) * """ + str(PITCH) + """px), calc((var(--b) - var(--d)) * """ + str(PITCH) + """px - """ + str(DROP) + """px)); } }
@keyframes show { from { opacity: 0; } }
@keyframes grow { from { transform: scaleY(0); } }
.in { color: #000000; font-weight: 600; } .out { color: #B3261E; font-weight: 600; }
.months { position: relative; height: 114px; display: flex; gap: 4px; }
.months div { position: relative; width: 26px; }
.months div:nth-child(13) { margin-left: 12px; }
.months b { position: absolute; left: 0; right: 0; top: 36px; text-align: center; font-size: 12px; line-height: 20px; font-weight: 400; color: #636366; }
.months i { position: absolute; left: 0; right: 0; animation: grow .5s ease-out .4s backwards; }
.months .u { bottom: 78px; background: #000000; transform-origin: bottom; }
.months .d { top: 56px; background: #B3261E; transform-origin: top; }
.hire .row div { width: 56px; } .hire .row b { width: 44px; }
.hire .row .j { background: #000000; } .hire .row .l, .stay .row .t0 { background: #B3261E; }
.stay .row div { width: 94px; } .stay .row b { width: 44px; }
.say { margin-top: 10px; font-size: 14px; line-height: 1.45; }
""" + "\n".join(_RULES) + "\n" + STILL

T = {
    "headline": "<h1>{title}</h1><p class='sub'>{sub}</p>",
    "years": ("<div class='panel'><h2>Of every 100 people, how many left that year</h2>"
              "<p class='note'>Each dot is one person in 100. Red dots left.</p></div>{years}"),
    "year": ("<div class='year y{i}'><p>{year}<b>{n} left</b></p><div class='block'>{block}</div>"
             "<div class='pile'>{pile}</div></div>"),
    "fallen": "<i class='a{a} b{b}'></i>",
    "months": ("<div class='panel'><h2>{title}</h2><p class='note'><span class='in'>Joiners</span> above, "
               "<span class='out'>leavers</span> below, {span}. Point at a month for its numbers.</p>"
               "<div class='months'>{bars}</div></div>"),
    "month": ("<div title='{tip}'><i class='u' style='height:{up}px'></i><b>{letter}</b>"
              "<i class='d' style='height:{down}px'></i></div>"),
    "hiring": ("<div class='panel hire'><h2>{title}</h2><p class='note'>People a month, {span}</p>"
               "<div class='row'><div>Hired</div><span><i class='j' style='width:{jw}%'></i></span><b>{joined}</b></div>"
               "<div class='row'><div>Left</div><span><i class='l' style='width:{lw}%'></i></span><b>{left}</b></div>"
               "<p class='say'>{say}</p></div>"),
    "tenure": "<div class='panel stay'><h2>{title}</h2><p class='note'>{leavers} leavers since 2018, by time served</p>{rows}</div>",
    "band": "<div class='row'><div>{band}</div><span><i class='t{sort}' style='width:{w}%'></i></span><b>{n}</b></div>",
    "empty": "<div class='panel'><p class='note'>Nobody in this selection.</p></div>",
}
