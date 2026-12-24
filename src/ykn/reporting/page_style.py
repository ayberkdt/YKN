"""How the pages look, :mod:`ykn.reporting.page` and :mod:`ykn.reporting.graph_page`.

Claims are set in an old-style serif, since they are the sentences of the project; what YKN says
about them is set in a plain face. A state is never told by its colour alone: green and red of
this darkness are one colour to many readers. Each state has an outline of its own, and words.
The page loads no font, so each list names faces that the common systems have.
"""

from __future__ import annotations

from typing import Final

__all__ = ["BASE", "MARKS", "STYLE"]

#: The mark of a state, drawn in a square of 20: a full circle, a broken one, a square, a
#: triangle, a diamond, a dot, a ring and a circle that is half full.
MARKS: Final = {
    "shown": '<circle class="body" cx="10" cy="10" r="9"/><path d="M5.6 10.4l3 3 5.8-6.6"/>',
    "hole": '<circle cx="10" cy="10" r="8"/>',
    "fails": (
        '<rect class="body" x="1.6" y="1.6" width="16.8" height="16.8" rx="2.4"/>'
        '<path d="M6.4 6.4l7.2 7.2M13.6 6.4l-7.2 7.2"/>'
    ),
    "asks": '<path class="body" d="M10 1.4l9.2 16.4H.8z"/><path d="M10 7v5.2M10 15v.3"/>',
    "given": '<path d="M10 2l8 8-8 8-8-8z"/>',
    "quiet": '<circle class="body" cx="10" cy="10" r="3.2"/>',
    "bare": '<circle cx="10" cy="10" r="3.4"/>',
    "part": '<path class="body" d="M10 2a8 8 0 0 0 0 16z"/><circle cx="10" cy="10" r="8"/>',
}


def _sideways(tree: str) -> str:
    """The clauses of ``tree`` beside its claim, the first of them on the line of the claim."""
    first = f"{tree} > ul > li:first-child"
    return f"""
  {tree} {{ display: grid }}
  {tree} > ul {{ margin-left: 1.9rem }}
  {first} {{ padding-top: 0 }}
  {first} > .mark {{ top: calc(var(--level) - .66rem) }}
  {first} > .why {{ top: calc(var(--level) - 1.62rem) }}
  {first}::before {{
    left: -1.1rem; width: calc(var(--arm) + .75rem); height: var(--level);
    border-left: 0; border-radius: 0;
  }}
  {first}::after {{ top: calc(var(--level) - 1px) }}"""


#: Where there is room the tree runs from left to right and its first line reads as a sentence.
#: The parts of a composition need more of it: they stand between the whole and their evidence.
_WIDE: Final = f"""
@media (min-width: 68rem) {{
  .two {{ max-width: 92rem; --arm: 6.6rem }}{_sideways(".two > ul > li")}
  .two > ul > li {{ grid-template-columns: minmax(0, 8fr) minmax(0, 11fr) }}
  .two > ul > li > ul {{ margin-top: .22rem }}
}}
@media (min-width: 80rem) {{
  .three {{ max-width: 92rem; --arm: 6.6rem }}{_sideways(".three > ul > li")}
  .three > ul > li {{ grid-template-columns: minmax(0, 5fr) minmax(0, 14fr) }}
  .three > ul > li > ul {{ margin-top: .22rem }}
  .three h1.claim {{ font-size: 1.45rem }}{_sideways(".three > ul > li > ul > .main")}
  .three > ul > li > ul > .main {{
    --gap: 2.1rem; grid-template-columns: minmax(0, 6fr) minmax(0, 8fr);
  }}
  .three > ul > li > ul > .main > ul > li {{ --gap: 1.35rem }}
}}
"""

#: The faces, the colours and what every page starts from.
BASE: Final = """
:root {
  --paper: #fff; --ink: #17263c; --soft: #55647a; --rule: #9fadbc; --wash: #e4f1e9;
  --line: #7b8b9e;
  --shown: #0b7643; --hole: #9a5505; --fails: #ad0f42; --given: #3c5a99;
  --words: Seravek, "Gill Sans Nova", Ubuntu, Calibri, Carlito, "DejaVu Sans", sans-serif;
  --claims: "Iowan Old Style", "Palatino Linotype", "TeX Gyre Pagella", P052, Palatino, serif;
  --code: ui-monospace, "Cascadia Mono", Menlo, Consolas, "DejaVu Sans Mono", monospace;
  --arm: 7.4rem; --gap: 1.35rem; --level: .8rem;
}
@media (prefers-color-scheme: dark) {
  :root {
    --paper: #131b26; --ink: #e8edf3; --soft: #a3b0c0; --rule: #56677b; --wash: #1c3a2b;
    --line: #64778d;
    --shown: #4fc98a; --hole: #e8b23a; --fails: #ff7d95; --given: #93aee6;
  }
}
* { box-sizing: border-box }
body {
  margin: 0; padding: clamp(1.4rem, 4vw, 3.4rem); background: var(--paper); color: var(--ink);
  font: 1rem/1.5 var(--words); overflow-wrap: anywhere; -webkit-text-size-adjust: 100%;
}
main { max-width: 60rem; margin: 0 auto }
p, h1, h2 { margin: 0; text-wrap: pretty }
ul { list-style: none; margin: 0; padding: 0 }
sup { line-height: 0; font-size: .7em }
q { quotes: "\\201c" "\\201d"; font-family: var(--claims) }
code { font: .88em var(--code) }
a { color: inherit }
"""

_SHEET: Final = """
li { position: relative }
.what { padding-left: 2rem; max-width: 46rem; display: flow-root }
.mark {
  position: absolute; left: 0; top: calc(var(--level) - .66rem); width: 1.32rem; height: 1.32rem;
  overflow: visible; fill: none; stroke: var(--paper); stroke-width: 2.2;
  stroke-linecap: round; stroke-linejoin: round;
}
.mark .body { stroke: none }
.shown > .mark .body { fill: var(--shown) }
.fails > .mark .body { fill: var(--fails) }
.asks > .mark .body { fill: var(--hole) }
.quiet > .mark .body { fill: var(--rule) }
.hole > .mark circle { stroke: var(--hole); stroke-width: 2; stroke-dasharray: 3.3 2.95 }
.given > .mark path { stroke: var(--given); stroke-width: 1.8 }

.claim { font: 1.16rem/1.38 var(--claims) }
.state { margin-top: .25rem; font-weight: 600 }
.shown > .what > .state, .shown > .what > summary > .state { color: var(--shown) }
.hole > .what > .state, .hole > .what > summary > .state { color: var(--hole) }
.asks > .what > .state, .asks > .what > summary > .state { color: var(--hole) }
.fails > .what > .state, .fails > .what > summary > .state { color: var(--fails) }
.note, .about, .quiet > .what { color: var(--soft) }
.note, .about { font-size: .93rem; margin-top: .15rem }
h1.claim { font-size: 1.6rem; line-height: 1.3 }
.one > ul > li > .mark { top: .27rem; width: 1.5rem; height: 1.5rem }
.one > ul > li > .what { padding-left: 2.4rem }

/* the lines: an arm to each clause, and a spine down to the last */
li ul { margin-left: .66rem }
li li { padding: var(--gap) 0 0 var(--arm) }
li li > .mark { left: var(--arm); top: calc(var(--gap) + var(--level) - .66rem) }
li li::before {
  content: ""; position: absolute; left: 0; top: 0; width: calc(var(--arm) - .35rem);
  height: calc(var(--gap) + var(--level)); border: solid var(--rule); border-width: 0 0 2px 2px;
  border-bottom-left-radius: .6rem;
}
li li:not(:last-child)::after {
  content: ""; position: absolute; left: 0; top: 0; bottom: -1px;
  border-left: 2px solid var(--rule);
}
li li.hole:not(.main)::before { border-bottom: 2px dashed var(--hole) }
.why {
  position: absolute; left: .9rem; top: calc(var(--gap) + var(--level) - 1.62rem);
  font: italic 1.02rem/1.4 var(--claims); color: var(--soft); white-space: nowrap;
}
.hole:not(.main) > .what > .clause {
  width: fit-content; margin: -.4rem 0 .1rem; padding: .35rem .8rem;
  border: 2px dashed var(--hole);
}

/* the cases of a claim side by side */
.cases { overflow-x: auto; margin: .6rem 0 .3rem -.28rem }
table { border-collapse: separate; border-spacing: .28rem; overflow-wrap: normal }
th { font-weight: 400; color: var(--soft); text-align: left; padding: .1rem .5rem .1rem .28rem }
thead th { text-align: center }
tbody td { min-width: 5rem; padding: .3rem .7rem; border: 2px solid transparent }
tbody td { text-align: center }
td.yes { background: var(--wash); color: var(--shown) }
td.gap { border: 2px dashed var(--hole); color: var(--hole) }
td.no { border-color: var(--fails); color: var(--fails) }

/* a sentence that something is behind; its sign is a background, so no line break parts them */
summary { list-style: none; cursor: pointer; width: fit-content }
summary::-webkit-details-marker { display: none }
.opens {
  --sign: var(--soft); padding-right: 1em; background-repeat: no-repeat;
  background-position: right .3em top .54em, right 0 top .54em; background-size: .33em .33em;
  background-image: linear-gradient(45deg, transparent 50%, var(--sign) 50%),
    linear-gradient(135deg, var(--sign) 50%, transparent 50%);
}
details[open] > summary .opens {
  background-image: linear-gradient(135deg, transparent 50%, var(--sign) 50%),
    linear-gradient(45deg, var(--sign) 50%, transparent 50%);
}
summary:focus-visible, a:focus-visible { outline: 2px solid var(--given); outline-offset: 3px }
dl { margin: .4rem 0 .5rem; font-size: .93rem; color: var(--soft) }
dt { font-weight: 600 }
dd { margin: 0 0 .4rem }
footer { margin-top: 3.2rem; font-size: .9rem; color: var(--soft); max-width: 46rem }
footer li { margin-bottom: .4rem }

/* several subjects: sentences that open to their trees */
.list { max-width: 64rem }
.list h1 { font-size: 1.9rem; line-height: 1.25; margin-bottom: .6rem }
.list h2 { font: 600 1.02rem/1.4 var(--words); color: var(--soft); margin: 2.4rem 0 .9rem }
.list > ul > li + li { margin-top: 1.1rem }
.list .claim, .list .state { display: block }
.list details[open].what { padding-bottom: 1.6rem }
.list .what > ul { margin-left: -1.34rem }
"""
_NARROW: Final = """
@media (max-width: 44rem) {
  :root { --arm: 1.5rem }
  .why { position: static; display: block; margin: 0 0 .3rem .75rem }
  li li > .mark { top: calc(var(--gap) + var(--level) + 1.07rem) }
  li li::before { height: calc(var(--gap) + var(--level) + 1.73rem) }
  li li > .what { padding-left: 1.8rem }
  h1.claim { font-size: 1.35rem }
}
@media print { body { padding: 0 } .what { break-inside: avoid } }
"""

STYLE: Final = BASE + _SHEET + _WIDE + _NARROW
