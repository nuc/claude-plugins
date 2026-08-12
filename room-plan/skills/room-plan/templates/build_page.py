#!/usr/bin/env python3
"""TEMPLATE: build the floor-plan sheet as one self-contained HTML page.

Copy into <room>-scan/, fill in the REPLACE block, run it, then publish the html.

The page inlines the SVG rather than linking it, so the drawing on the page can
never disagree with floorplan.py's output, and base64-inlines the two photographs,
because a published artifact is blocked from loading anything off another host.

Everything below the REPLACE block is chrome that has been checked in both light and
dark themes and on a phone. Change it if you mean to, but re-check both themes after:
the usual failure is a colour whose only definition sits inside a media query, which
renders one theme's text on the other theme's background.

Usage: build_page.py [floorplan.svg] [out.html] [target.jpg] [current.jpg]
"""
import base64
import re
import sys

# ================================================ REPLACE: what this sheet says ==
# The browser-tab and gallery name. A short noun phrase, specific to the room.
TITLE = "Room Floor Plan"

# Small caps line above the headline, and the headline itself.
EYEBROW = "an apartment · a room"
HEADLINE = "The floor plan and what it changes"

# The title block: label / value pairs, in order. Six fits one row comfortably.
FACTS = [
    ("Room", "4.50 × 5.60 m"),
    ("Ceiling", "3.32 m"),
    ("Floor", "25.2 m²"),
    ("Surveyed", "00.00.0000"),
    ("Source", "LiDAR scan"),
    ("Tolerance", "±5 cm"),
]

# Captions for the before/after pair. Say which is a photograph and which is not:
# a render read as a photograph of the room is the one misunderstanding that matters.
NOW_CAPTION = """The room as it stands, shot from the door wall. Note what the
    survey and the photograph agree on, and say so; that agreement is the only
    independent check the measurements get."""
TARGET_CAPTION = """A reference render, not a photograph. Same walls, same openings,
    which is what the plan below sets out to scale."""

# The body. Sections in order; the examples show the three shapes worth using.
# Number the notes N1, N2, ... and keep each one a single decision with its
# consequence. Wrap every table in <div class="scroll"> so a phone scrolls it
# instead of the page.
SECTIONS = """
<section>
  <h2>The four walls</h2>
  <p>
    Furniture does not care about floor area. It cares whether one wall offers an
    uninterrupted straight run long enough to take it, which is what this measures.
  </p>
  <div class="scroll">
  <table>
    <thead>
      <tr><th>Wall</th><th class="n">Length</th><th class="n">Clear run</th><th>What is on it</th></tr>
    </thead>
    <tbody>
      <tr><td>Wall A, left</td><td class="n">5.60</td><td class="n">4.57</td><td>Nothing. Sofa goes here.</td></tr>
      <tr><td>Wall B, right</td><td class="n">5.60</td><td class="n">3.52</td><td>Existing media wall</td></tr>
      <tr><td>Door wall, bottom</td><td class="n">4.50</td><td class="n">3.47</td><td>Door in the corner</td></tr>
      <tr class="row-flag"><td>Window wall, top</td><td class="n">4.50</td><td class="n">0.94</td><td>Glazing, in 20-30 cm reveals</td></tr>
    </tbody>
  </table>
  </div>
</section>

<section>
  <h2>Drawing notes</h2>
  <div class="notes">
    <div class="note">
      <span class="note-id">N1</span>
      <div>
        <h3>One decision, stated as a decision</h3>
        <p>
          Then the reason, then the number that settles it. Put the decisive figure in
          <span class="fig">an accent span</span> and everything else in
          <span class="m">a plain mono span</span>, so one number per note carries the
          weight.
        </p>
      </div>
    </div>
    <div class="note">
      <span class="note-id">N2</span>
      <div>
        <h3>What the existing furniture forces</h3>
        <p>
          Anything measured and staying is a constraint, not a preference. Give its
          size, what it claims of the room, and the knock-on effect on everything else.
        </p>
      </div>
    </div>
  </div>
</section>

<section>
  <h2>Open items</h2>
  <ul class="items">
    <li><span class="box"></span><div><strong>One wall measured by hand.</strong>
      Absolute scale is inherited from the capture app, and every figure on this sheet
      scales linearly from it, so one tape measurement validates the lot.</div></li>
    <li><span class="box done"></span><div class="done-txt"><s>Something resolved.</s>
      Strike it through and say how it was settled, rather than deleting it.</div></li>
  </ul>
</section>
"""

FOOTER = """Measured from a LiDAR scan carrying no room metadata, so every figure was
derived from geometry. Record the traps here: the raw bounding box overstates the
room, glTF handedness will mirror a plan if you let it, and a height peak is not an
object until you split it into connected blobs."""
# ==============================================================================

CSS = """  /* Light is the base palette; the two dark blocks below only redefine tokens,
     so the un-stamped "system" state resolves as a complete set either way.
     The drawing sheet itself stays paper in both themes: a plan is a physical
     sheet, and the inlined SVG carries a fixed ink-on-paper palette. */
  :root {
    --ink: #2b2622;
    --paper: #fdfbf7;
    --desk: #f2eee6;
    --rule: #ddd6c9;
    --soft: #7d766b;
    --dim: #a8442b;
    --teak: #b8945f;
    --sheet-shadow: 0 1px 2px rgba(43,38,34,.09), 0 12px 32px rgba(43,38,34,.10);
    --display: Futura, "Avenir Next", "Century Gothic", system-ui, sans-serif;
    --body: Charter, "Iowan Old Style", Georgia, "Times New Roman", serif;
    --data: Menlo, "SF Mono", ui-monospace, "Courier New", monospace;
  }
  @media (prefers-color-scheme: dark) {
    :root:not([data-theme="light"]) {
      --ink: #ece5d9;
      --desk: #191612;
      --paper: #211d18;
      --rule: #3b342c;
      --soft: #9a9184;
      --dim: #d9714f;
      --teak: #c8a678;
      --sheet-shadow: 0 1px 2px rgba(0,0,0,.5), 0 16px 40px rgba(0,0,0,.45);
    }
  }
  :root[data-theme="dark"] {
    --ink: #ece5d9;
    --desk: #191612;
    --paper: #211d18;
    --rule: #3b342c;
    --soft: #9a9184;
    --dim: #d9714f;
    --teak: #c8a678;
    --sheet-shadow: 0 1px 2px rgba(0,0,0,.5), 0 16px 40px rgba(0,0,0,.45);
  }

  body {
    background: var(--desk);
    color: var(--ink);
    font-family: var(--body);
    font-size: 17px;
    line-height: 1.62;
    margin: 0;
    padding: clamp(20px, 4vw, 56px) clamp(16px, 4vw, 40px) 96px;
    -webkit-font-smoothing: antialiased;
  }
  .wrap { max-width: 860px; margin: 0 auto; display: flex; flex-direction: column; gap: 52px; }
  h1, h2, h3, .lbl, .note-id, th { font-family: var(--display); }
  h1 {
    font-size: clamp(30px, 6vw, 46px);
    line-height: 1.04; margin: 0; font-weight: 500;
    letter-spacing: .01em; text-wrap: balance;
  }
  h1 .sub {
    display: block; font-size: clamp(13px, 2.2vw, 15px); letter-spacing: .16em;
    text-transform: uppercase; color: var(--soft); margin-bottom: 14px; font-weight: 400;
  }
  h2 {
    font-size: 13px; letter-spacing: .17em; text-transform: uppercase;
    color: var(--soft); font-weight: 500; margin: 0 0 18px;
    padding-bottom: 9px; border-bottom: 1px solid var(--rule);
  }
  h3 { font-size: 17px; margin: 0; font-weight: 500; letter-spacing: .01em; }
  p { margin: 0 0 14px; max-width: 66ch; }
  p:last-child { margin-bottom: 0; }
  section > p:first-of-type { margin-top: 0; }
  strong { font-weight: 600; }
  .m { font-family: var(--data); font-variant-numeric: tabular-nums; font-size: .92em; }
  .fig { color: var(--dim); font-family: var(--data); font-variant-numeric: tabular-nums; }

  /* title block: label / value pairs, as on a drawing sheet */
  .titleblock {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(132px, 1fr));
    gap: 1px; background: var(--rule); border: 1px solid var(--rule);
  }
  .titleblock div { background: var(--paper); padding: 11px 13px; }
  .lbl {
    display: block; font-size: 10px; letter-spacing: .13em; text-transform: uppercase;
    color: var(--soft); margin-bottom: 3px;
  }
  .val { font-family: var(--data); font-size: 14px; font-variant-numeric: tabular-nums; }

  .sheet {
    background: #fdfbf7; border: 1px solid var(--rule);
    box-shadow: var(--sheet-shadow); padding: 10px; overflow-x: auto;
  }
  .sheet svg { display: block; width: 100%; height: auto; min-width: 460px; }
  figcaption { margin-top: 12px; font-size: 14px; color: var(--soft); max-width: 66ch; }
  figure { margin: 0; }
  .compare { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }
  .compare .zoomable { aspect-ratio: 3 / 2; }
  .compare img {
    display: block; width: 100%; height: 100%;
    object-fit: cover; border: 1px solid var(--rule); box-shadow: var(--sheet-shadow);
  }

  /* click to enlarge, CSS only: a hidden checkbox drives a fixed overlay, so the
     image is never duplicated and the label keeps its space (no reflow). */
  .zoomer { position: absolute; width: 1px; height: 1px; opacity: 0; }
  .zoomable { position: relative; display: block; cursor: zoom-in; }
  .zoomable::before {
    content: "⤡ enlarge"; position: absolute; top: 9px; right: 9px; z-index: 2;
    font-family: var(--display); font-size: 10px; letter-spacing: .1em;
    text-transform: uppercase; line-height: 1; padding: 5px 7px; border-radius: 2px;
    background: rgba(253,251,247,.88); color: #2b2622;
    border: 1px solid rgba(43,38,34,.16);
  }
  .zoomer:focus-visible + .zoomable { outline: 2px solid var(--dim); outline-offset: 3px; }
  .zoomer:checked + .zoomable { cursor: zoom-out; overflow: visible; }
  .zoomer:checked + .zoomable::before { display: none; }
  .zoomer:checked + .zoomable::after {
    content: ""; position: fixed; inset: 0; z-index: 40;
    background: rgba(18,15,12,.93);
  }
  .zoomer:checked + .zoomable > img,
  .zoomer:checked + .zoomable > svg {
    position: fixed; inset: 0; margin: auto; z-index: 50;
    width: auto; height: auto; min-width: 0;
    max-width: 96vw; max-height: 94vh; object-fit: contain;
    border-color: transparent; box-shadow: none; background: #fdfbf7;
  }
  .compare figcaption { font-size: 13.5px; }
  @media (max-width: 640px) { .compare { grid-template-columns: 1fr; } }
  .eyebrow {
    display: block; font-family: var(--display); font-size: 10.5px;
    letter-spacing: .15em; text-transform: uppercase; color: var(--ink);
    margin-bottom: 4px;
  }

  .scroll { overflow-x: auto; }
  table { border-collapse: collapse; width: 100%; font-size: 15px; min-width: 440px; }
  th, td { text-align: left; padding: 9px 12px 9px 0; border-bottom: 1px solid var(--rule); }
  th {
    font-size: 10.5px; letter-spacing: .11em; text-transform: uppercase;
    color: var(--soft); font-weight: 500; white-space: nowrap;
  }
  td.n, th.n { text-align: right; font-family: var(--data); font-variant-numeric: tabular-nums; }
  tbody tr:last-child td { border-bottom: none; }
  .row-flag td { color: var(--dim); }

  .notes { display: flex; flex-direction: column; gap: 26px; }
  .note { display: grid; grid-template-columns: 40px 1fr; gap: 16px; align-items: start; }
  .note-id {
    font-size: 12px; letter-spacing: .08em; color: var(--dim);
    border: 1px solid var(--dim); border-radius: 2px;
    text-align: center; padding: 3px 0; margin-top: 2px;
  }
  .note p { margin: 7px 0 0; }

  ul.items { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 13px; }
  ul.items li { display: grid; grid-template-columns: 20px 1fr; gap: 12px; max-width: 66ch; }
  .box { width: 12px; height: 12px; border: 1.5px solid var(--soft); border-radius: 2px; margin-top: 6px; }
  .box.done { border-color: var(--dim); background: var(--dim); }
  .done-txt { color: var(--soft); }
  .done-txt s { text-decoration-thickness: 1px; }

  footer {
    border-top: 1px solid var(--rule); padding-top: 16px;
    font-size: 13.5px; color: var(--soft);
  }
  footer code { font-family: var(--data); font-size: 12.5px; color: var(--ink); }"""

HEAD = """<title>__TITLE__</title>
<style>
__CSS_BODY__
</style>

<div class="wrap">

<header>
  <h1><span class="sub">__EYEBROW__</span>
  __HEADLINE__</h1>
</header>

<div class="titleblock">
__FACTS__
</div>

<div class="compare">
  <figure>
    <input class="zoomer" type="checkbox" id="zoom-now">
    <label class="zoomable" for="zoom-now">
      <img src="data:image/jpeg;base64,__CURRENT__" alt="Photograph of the room as it is.">
    </label>
    <figcaption><span class="eyebrow">Now</span>
      __NOW_CAPTION__
    </figcaption>
  </figure>
  <figure>
    <input class="zoomer" type="checkbox" id="zoom-target">
    <label class="zoomable" for="zoom-target">
      <img src="data:image/jpeg;base64,__TARGET__" alt="Reference render of the finished room.">
    </label>
    <figcaption><span class="eyebrow">Target</span>
      __TARGET_CAPTION__
    </figcaption>
  </figure>
</div>

<figure>
  <input class="zoomer" type="checkbox" id="zoom-plan">
  <label class="zoomable sheet" for="zoom-plan">
__SVG__
  </label>
  <figcaption>
    Solid ink is the measured shell. Teak outline is furniture to buy. Dashed is what
    is already there and stays. Drawn to scale from the survey, not sketched.
  </figcaption>
</figure>
__SECTIONS__
<footer>
  __FOOTER__
</footer>

</div>
"""


def b64(path):
    return base64.b64encode(open(path, "rb").read()).decode()


def facts_html():
    return "\n".join(
        f'  <div><span class="lbl">{k}</span><span class="val">{v}</span></div>'
        for k, v in FACTS)


def main(svg_path="floorplan.svg", out="plan.html", target="target-design.jpg",
         current="current-room.jpg"):
    svg = open(svg_path).read()
    # let CSS size it: drop the fixed width/height, keep the viewBox
    svg = re.sub(r'\s(width|height)="\d+"', "", svg, count=2)
    svg = "\n".join("    " + ln for ln in svg.splitlines())
    page = (HEAD.replace("__CSS_BODY__", CSS)
            .replace("__TITLE__", TITLE)
            .replace("__EYEBROW__", EYEBROW)
            .replace("__HEADLINE__", HEADLINE)
            .replace("__FACTS__", facts_html())
            .replace("__NOW_CAPTION__", NOW_CAPTION)
            .replace("__TARGET_CAPTION__", TARGET_CAPTION)
            .replace("__SECTIONS__", SECTIONS)
            .replace("__FOOTER__", FOOTER)
            .replace("__SVG__", svg)
            .replace("__CURRENT__", b64(current))
            .replace("__TARGET__", b64(target)))
    with open(out, "w") as f:
        f.write(page)
    print(f"wrote {out} ({len(page):,} bytes)")


if __name__ == "__main__":
    main(*sys.argv[1:])
