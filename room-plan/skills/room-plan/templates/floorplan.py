#!/usr/bin/env python3
"""Draw a scaled floor plan of a room: measured shell plus layout.

This file is both the template and, once its two REPLACE blocks carry a real room's
numbers, that room's drawing. Copy it into <room>-scan/ and replace those blocks.
Keep the copy identical to this one apart from those blocks: one implementation, and
the room-specific part is data.

The defaults are an example room, taken from a real survey and stripped of anything
identifying. They render out of the box, so you can check the pipeline works before
touching a number.

Every label is derived from the constants, so the drawing cannot disagree with its
own dimensions: change a size and its label follows.

HANDEDNESS, the thing that is easy to get wrong: glTF is right-handed with +Y up,
so a genuine view from above (looking along -Y) with +X drawn to the right must
have +Z pointing DOWN the page. Drawing +Z up mirrors the room, which is the view
from below the floor. Here the window wall (high z) is at the top of the page, so
+Z points up, and +X must therefore point LEFT:

    sx = (X1 - x) * S        +x to the left
    sy = (Z1 - z) * S        +z to the top

Confirm the resulting orientation against the user's own description of the room
(which corner is the door) before believing it.

Usage: floorplan.py [out.svg]
"""
import math
import sys

# ============================================================ REPLACE: shell ==
# From measure.py (wall-to-wall, height) and walls.py (wall planes, openings).
X0, X1 = -2.20, +2.30      # the two long-wall planes, in the room's own frame
Z0, Z1 = -2.20, +3.40      # the two short-wall planes: Z0 door end, Z1 window end
T = 0.25                   # drawn wall thickness, cosmetic

ROOM_NAME = "example room"
CEILING = 3.32             # measure.py
SURVEYED = "LiDAR scan, example"

# openings.py: spans along the window wall, and which reaches the floor
BALCONY = (-1.64, -0.47)   # a door: geometry behind the wall plane from 0.00 m
BALCONY_LEAVES = 2         # 2 halves the swept floor; ASK, do not assume
WINDOW = (+0.47, +1.62)    # a window: nothing behind the plane below the sill
SILL = 0.60
DOOR = (-2.03, -1.28)      # the room door, on the Z0 wall

# walls.py longest flush run, plus the role you and the user agreed
WALL_A = (4.57, "sofa")    # the X1 wall, drawn left
WALL_B = (3.52, "TV")      # the X0 wall, drawn right

# =========================================================== REPLACE: layout ==
GC = +1.25                 # group centre along z, shifted off centre to clear
                           # whatever furniture.py found and the user is keeping
CONSOLE = dict(x=(X0, X0 + 0.45), z=(GC - 1.05, GC + 1.05))
TV_W = 1.07                # screen width, from the model's spec sheet
SOFA = dict(x=(X1 - 0.90, X1), z=(GC - 1.05, GC + 1.05))
TABLE = dict(x=(+0.40, +1.00), z=(GC - 0.575, GC + 0.575))
RUG = dict(x=(-0.50, +1.50), z=(GC - 1.50, GC + 1.50))
CHAIRS = [(+0.25, GC - 1.30, -20), (+0.25, GC + 1.45, +20)]   # cx, cz, angle
CHAIR = (0.85, 0.80)       # one chair, (across, deep)
SPEAKERS = [GC - 1.275, GC + 1.275]     # z centres, flanking the console
SPEAKER = (0.204, 0.288)   # (wide, deep) from the spec sheet
SPEAKER_LABEL = "spkr"
TURNTABLE = dict(x=(X0 + 0.03, X0 + 0.43), z=(GC + 0.60, GC + 1.05))
PLANTS = [(-1.95, +3.05), (+2.05, +3.05), (+0.90, +3.05), (-1.90, +2.80)]
EYE_X = X1 - 0.55          # seated eye, ~55 cm off the wall behind the sofa

# existing and staying, from furniture.py. Set to None if there is none.
TABLE_KEEP = dict(x=(-0.50, +2.05), z=(Z0, -1.10))
TABLE_CHAIRS = 0.75        # pull-out space in front of it

# ================================================================ derived =====
S = 100.0                  # px per metre
PAD_L, PAD_T, PAD_R, PAD_B = 118, 118, 150, 188
L, R = 0.0, (X1 - X0) * S
TOP, BOT = 0.0, (Z1 - Z0) * S


def span(d, key):
    return abs(d[key][1] - d[key][0])


def cm(v):
    return f"{v * 100:.0f}"


def m2(v):
    """Metres to 2 dp, rounding half away from zero.

    Plain :.2f rounds an exact .xx5 down, because the binary double for 0.585
    (a halved 1.17 m door leaf) sits a hair below it. On a drawing that reads as
    a bug rather than as rounding, and it made the plan disagree with its own
    documentation."""
    return f"{math.floor(v * 100 + 0.5 + 1e-9) / 100:.2f}"


VIEW = EYE_X - X0                                   # screen to eye
_ang = math.radians(abs(CHAIRS[0][2]))
_chair_half = (CHAIR[0] * math.cos(_ang) + CHAIR[1] * math.sin(_ang)) / 2
CIRC = (CHAIRS[0][0] - _chair_half) - CONSOLE["x"][1]   # console front to chair

INK = "#2b2622"
PAPER = "#fdfbf7"
DIM = "#a8442b"
SOFT = "#8a8378"
WOOD = "#c8a678"
RUGC = "#a8453a"
GLASS = "#7fa8b8"
GREEN = "#6f8f5f"


def sx(x):
    return (X1 - x) * S


def sy(z):
    return (Z1 - z) * S


def box(xa, xb, za, zb):
    """Room-space span to page-space (left, top, width, height), sign-safe."""
    a, b = sorted((sx(xa), sx(xb)))
    c, d = sorted((sy(za), sy(zb)))
    return a, c, b - a, d - c


class Draw:
    def __init__(self):
        self.o = []

    def add(self, s):
        self.o.append(s)

    def raw_rect(self, a, b, w, h, **kw):
        attrs = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in kw.items())
        self.add(f'<rect x="{a:.1f}" y="{b:.1f}" width="{w:.1f}" '
                 f'height="{h:.1f}" {attrs}/>')

    def rect(self, x, z, **kw):
        self.raw_rect(*box(x[0], x[1], z[0], z[1]), **kw)

    def line(self, p, q, **kw):
        attrs = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in kw.items())
        self.add(f'<line x1="{p[0]:.1f}" y1="{p[1]:.1f}" x2="{q[0]:.1f}" '
                 f'y2="{q[1]:.1f}" {attrs}/>')

    def text(self, p, s, size=12, fill=INK, anchor="middle", rot=0, spacing=0,
             halo=False):
        tr = f' transform="rotate({rot},{p[0]:.1f},{p[1]:.1f})"' if rot else ""
        h = (f' stroke="{PAPER}" stroke-width="3.5" '
             'style="paint-order:stroke fill"') if halo else ""
        self.add(f'<text x="{p[0]:.1f}" y="{p[1]:.1f}" font-size="{size}" '
                 f'fill="{fill}" text-anchor="{anchor}" '
                 f'letter-spacing="{spacing}"{h}{tr}>{s}</text>')

    def dim(self, p, q, label, off=0, size=11, side=1):
        """Dimension line with end ticks, offset perpendicular to its run.
        Positive off pushes down for a horizontal run, left for a vertical one,
        so the sign flips with the axis directions above. Check the render."""
        dx, dy = q[0] - p[0], q[1] - p[1]
        ln = math.hypot(dx, dy) or 1
        a = (p[0] - dy / ln * off, p[1] + dx / ln * off)
        b = (q[0] - dy / ln * off, q[1] + dx / ln * off)
        self.line(a, b, stroke=DIM, stroke_width=0.8)
        for pt in (a, b):
            self.line((pt[0] - dy / ln * 4, pt[1] + dx / ln * 4),
                      (pt[0] + dy / ln * 4, pt[1] - dx / ln * 4),
                      stroke=DIM, stroke_width=1.2)
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        vert = abs(dy) > abs(dx)
        self.text((mx - (7 * side if vert else 0), my - (0 if vert else 5)),
                  label, size=size, fill=DIM, rot=-90 if vert else 0, halo=True)

    def svg(self, w, h):
        return "\n".join([
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}" '
            f'width="{w:.0f}" height="{h:.0f}" '
            'font-family="ui-sans-serif, system-ui, -apple-system, sans-serif">',
            f'<rect width="{w:.0f}" height="{h:.0f}" fill="{PAPER}"/>',
            f'<g transform="translate({PAD_L},{PAD_T})">',
        ] + self.o + ["</g>", "</svg>"])


def draw():
    d = Draw()
    t = T * S

    # ---- wall band: outer rect with the room as an even-odd hole -----------
    d.add(f'<path d="M{L - t:.1f},{TOP - t:.1f}h{R - L + 2 * t:.1f}'
          f'v{BOT - TOP + 2 * t:.1f}h{-(R - L + 2 * t):.1f}Z '
          f'M{L:.1f},{TOP:.1f}h{R - L:.1f}v{BOT - TOP:.1f}h{-(R - L):.1f}Z" '
          f'fill="{INK}" fill-rule="evenodd"/>')
    d.raw_rect(L, TOP, R - L, BOT - TOP, fill="#000000", opacity="0.022")

    # ---- window, with its measured sill height -----------------------------
    x, _, w, _ = box(WINDOW[0], WINDOW[1], Z1, Z1)
    d.raw_rect(x, TOP - t, w, t, fill=PAPER)
    for f in (0.30, 0.5, 0.70):
        y = TOP - t + t * f
        d.line((x, y), (x + w, y), stroke=GLASS,
               stroke_width=1.6 if f == 0.5 else 1.0)
    d.dim((x, TOP - t), (x + w, TOP - t), f"{WINDOW[1] - WINDOW[0]:.2f}", off=-32)
    d.text((x + w / 2, TOP + 22), f"window · sill {SILL:.2f}", size=9.5,
           fill=SOFT, halo=True)

    # ---- the door in the window wall, one leaf per jamb --------------------
    bx, _, bw, _ = box(BALCONY[0], BALCONY[1], Z1, Z1)
    d.raw_rect(bx, TOP - t, bw, t, fill=PAPER)
    for f in (0.36, 0.64):
        y = TOP - t + t * f
        d.line((bx, y), (bx + bw, y), stroke=GLASS, stroke_width=1.0)
    leaf = bw / BALCONY_LEAVES
    hinges = ((bx + bw, 1, -1), (bx, 0, +1)) if BALCONY_LEAVES == 2 \
        else ((bx + bw, 1, -1),)
    for hx, sweep, sign in hinges:
        d.line((hx, TOP), (hx, TOP + leaf), stroke=INK, stroke_width=3)
        d.add(f'<path d="M{hx:.1f},{TOP + leaf:.1f} a{leaf:.1f},{leaf:.1f} 0 0 '
              f'{sweep} {sign * leaf:.1f},{-leaf:.1f}" fill="none" '
              f'stroke="{SOFT}" stroke-width="1" stroke-dasharray="3 3"/>')
    d.dim((bx, TOP - t), (bx + bw, TOP - t), f"{BALCONY[1] - BALCONY[0]:.2f}",
          off=-32)
    d.text((bx + bw / 2, TOP - t - 50),
           f"balcony door, {BALCONY_LEAVES} leaves" if BALCONY_LEAVES > 1
           else "balcony door", size=10.5, fill=SOFT)
    d.text((bx + bw / 2, TOP + leaf + 16), f"{m2(leaf / S)} each", size=8.5,
           fill=SOFT, halo=True)
    px, _, pw, _ = box(BALCONY[1], WINDOW[0], Z1, Z1)
    d.dim((px, TOP - t), (px + pw, TOP - t),
          f"{WINDOW[0] - BALCONY[1]:.2f} pier", off=-32, size=9.5)

    # ---- room door ---------------------------------------------------------
    x, _, w, _ = box(DOOR[0], DOOR[1], Z0, Z0)
    d.raw_rect(x, BOT, w, t, fill=PAPER)
    hinge = x + w
    d.line((hinge, BOT), (hinge, BOT - w), stroke=INK, stroke_width=3)
    d.add(f'<path d="M{hinge:.1f},{BOT - w:.1f} a{w:.1f},{w:.1f} 0 0 1 '
          f'{-w:.1f},{w:.1f}" fill="none" stroke="{SOFT}" stroke-width="1" '
          'stroke-dasharray="3 3"/>')
    d.dim((x, BOT + t), (x + w, BOT + t), f"{DOOR[1] - DOOR[0]:.2f} door", off=26)
    d.dim((x + w, BOT + t), (R, BOT + t), f"{DOOR[0] - X0:.2f}", off=26, size=9)

    # ---- existing furniture that stays, and its clearance ------------------
    if TABLE_KEEP:
        d.rect(TABLE_KEEP["x"], TABLE_KEEP["z"], fill="none", stroke=INK,
               stroke_width="1.2", stroke_dasharray="7 3")
        mid = sx(sum(TABLE_KEEP["x"]) / 2)
        lab = sy(TABLE_KEEP["z"][1] - 0.62)
        d.text((mid, lab), f"existing table {span(TABLE_KEEP, 'x'):.2f} × "
               f"{span(TABLE_KEEP, 'z'):.2f}", size=10.5, halo=True)
        d.text((mid, lab + 15), "stays", size=9, fill=SOFT, halo=True)
        d.rect(TABLE_KEEP["x"],
               (TABLE_KEEP["z"][1], TABLE_KEEP["z"][1] + TABLE_CHAIRS),
               fill="none", stroke=SOFT, stroke_width="0.8",
               stroke_dasharray="2 4")
        d.text((sx(TABLE_KEEP["x"][1] - 0.60), sy(TABLE_KEEP["z"][1] + 0.48)),
               f"chair pull-out {TABLE_CHAIRS:.2f}", size=9, fill=SOFT, halo=True)

    # ---- rug ---------------------------------------------------------------
    d.rect(RUG["x"], RUG["z"], fill=RUGC, opacity="0.13", stroke=RUGC,
           stroke_width="1", stroke_dasharray="6 4")
    d.text((sx(RUG["x"][1] - 0.40), sy(RUG["z"][0]) - 14),
           f"rug {cm(span(RUG, 'x'))} × {cm(span(RUG, 'z'))}", size=10,
           fill=RUGC, halo=True)

    # ---- console, TV, turntable, speakers on the X0 wall -------------------
    d.rect(CONSOLE["x"], CONSOLE["z"], fill=WOOD, opacity="0.55", stroke=INK,
           stroke_width="1.2")
    d.text((sx(X0 + span(CONSOLE, "x") / 2), sy(GC)),
           f"console {cm(span(CONSOLE, 'z'))} × {cm(span(CONSOLE, 'x'))}",
           size=11, rot=-90)
    d.rect(TURNTABLE["x"], TURNTABLE["z"], fill="none", stroke=INK,
           stroke_width="0.8", stroke_dasharray="3 2")
    d.text((sx(X0 + 0.23), sy(sum(TURNTABLE["z"]) / 2)), "turntable", size=8.5,
           rot=-90)

    d.line((R, sy(GC + TV_W / 2)), (R, sy(GC - TV_W / 2)), stroke=INK,
           stroke_width=6)
    d.dim((R + t, sy(GC + TV_W / 2)), (R + t, sy(GC - TV_W / 2)),
          f"{TV_W:.2f} TV", off=-22, size=9.5, side=-1)

    for cz in SPEAKERS:
        d.rect((X0, X0 + SPEAKER[1]), (cz - SPEAKER[0] / 2, cz + SPEAKER[0] / 2),
               fill=INK, opacity="0.8")
        d.text((sx(X0 + SPEAKER[1] / 2), sy(cz) + 2.5), SPEAKER_LABEL, size=7,
               fill=PAPER)

    # ---- sofa against the X1 wall, chairs, coffee table --------------------
    d.rect(SOFA["x"], SOFA["z"], fill=SOFT, opacity="0.22", stroke=INK,
           stroke_width="1.2")
    d.rect((X1 - 0.18, X1), SOFA["z"], fill=INK, opacity="0.35")
    d.text((sx(X1 - span(SOFA, "x") / 2 - 0.07), sy(GC)),
           f"sofa {cm(span(SOFA, 'z'))} × {cm(span(SOFA, 'x'))}", size=11,
           rot=-90)

    d.rect(TABLE["x"], TABLE["z"], fill=WOOD, opacity="0.5", stroke=INK,
           stroke_width="1")
    d.text((sx(sum(TABLE["x"]) / 2), sy(GC)), "table", size=9.5, rot=-90)

    for cx, cz, ang in CHAIRS:
        w, h = CHAIR[0] * S, CHAIR[1] * S
        cpx, cpy = sx(cx), sy(cz)
        back = cpy - h / 2 if cz > GC else cpy + h / 2 - 14
        d.add(f'<g transform="rotate({ang},{cpx:.1f},{cpy:.1f})">'
              f'<rect x="{cpx - w / 2:.1f}" y="{cpy - h / 2:.1f}" width="{w:.1f}" '
              f'height="{h:.1f}" fill="{WOOD}" opacity="0.42" stroke="{INK}" '
              f'stroke-width="1"/>'
              f'<rect x="{cpx - w / 2:.1f}" y="{back:.1f}" width="{w:.1f}" '
              f'height="14" fill="{INK}" opacity="0.3"/>'
              f'<text x="{cpx:.1f}" y="{cpy + 4:.1f}" font-size="9.5" '
              f'fill="{INK}" text-anchor="middle">chair</text></g>')

    # ---- plants ------------------------------------------------------------
    for plx, plz in PLANTS:
        d.add(f'<circle cx="{sx(plx):.1f}" cy="{sy(plz):.1f}" r="15" '
              f'fill="{GREEN}" opacity="0.30"/>')
        d.add(f'<circle cx="{sx(plx):.1f}" cy="{sy(plz):.1f}" r="7" '
              f'fill="{GREEN}" opacity="0.45"/>')

    # ---- viewing axis and stereo triangle ---------------------------------
    ey = sy(GC)
    d.line((R, ey), (sx(EYE_X), ey), stroke=DIM, stroke_width="1",
           stroke_dasharray="7 4")
    d.add(f'<circle cx="{sx(EYE_X):.1f}" cy="{ey:.1f}" r="3.5" fill="{DIM}"/>')
    d.text(((R + sx(EYE_X)) / 2, ey - 10), f"{VIEW:.2f} m to the eye", size=11.5,
           fill=DIM, halo=True)
    for cz in SPEAKERS:
        d.line((sx(X0 + SPEAKER[1] / 2), sy(cz)), (sx(EYE_X), ey), stroke=DIM,
               stroke_width="0.6", stroke_dasharray="2 4", opacity="0.75")

    # ---- circulation past the console -------------------------------------
    d.dim((sx(CONSOLE["x"][1]), sy(GC + 0.95)),
          (sx(CONSOLE["x"][1] + CIRC), sy(GC + 0.95)),
          f"{CIRC:.2f} circulation", off=0, size=10)

    # ---- overall dimensions ------------------------------------------------
    d.dim((L, TOP - t), (R, TOP - t), f"{X1 - X0:.2f}", off=-74, size=14)
    d.dim((R + t, TOP), (R + t, BOT), f"{Z1 - Z0:.2f}", off=-84, size=14, side=-1)

    # ---- wall callouts, in the margins ------------------------------------
    d.text((L - t - 24, (TOP + BOT) / 2),
           f"wall A · {WALL_A[0]:.2f} m clear · {WALL_A[1]}", size=10.5,
           fill=SOFT, rot=-90)
    d.text((R + t + 46, (TOP + BOT) / 2),
           f"wall B · {WALL_B[0]:.2f} m clear · {WALL_B[1]}", size=10.5,
           fill=SOFT, rot=-90)

    # ---- scale bar, legend, title -----------------------------------------
    by = BOT + t + 58
    for i in range(4):
        d.raw_rect(L + i * S / 2, by, S / 2, 7, fill=INK,
                   opacity=0.85 if i % 2 == 0 else 0.15, stroke=INK,
                   stroke_width="0.6")
    for i, lab in ((0, "0"), (2, "1"), (4, "2 m")):
        d.text((L + i * S / 2, by + 21), lab, size=9.5, fill=SOFT)

    for row, (fill, op, dash, label) in enumerate((
            (INK, "1", "", "measured shell, ±5 cm"),
            (WOOD, "0.5", "", "furniture as proposed, not yet bought"),
            ("none", "1", "7 3", "existing, measured, stays"))):
        ly = by + 44 + row * 17
        d.raw_rect(L, ly - 9, 26, 11, fill=fill, opacity=op, stroke=INK,
                   stroke_width="0.8", stroke_dasharray=dash)
        d.text((L + 34, ly), label, size=9.5, fill=SOFT, anchor="start")

    d.text((R + t, by + 6), "FLOOR PLAN", size=17, anchor="end", spacing=3)
    d.text((R + t, by + 24),
           f"{ROOM_NAME} · {X1 - X0:.2f} × {Z1 - Z0:.2f} m · ceiling {CEILING:.2f} m",
           size=10.5, fill=SOFT, anchor="end")
    d.text((R + t, by + 39), f"{SURVEYED} · furniture as proposed · ±5 cm",
           size=9, fill=SOFT, anchor="end")

    return d.svg(PAD_L + (R - L) + PAD_R, PAD_T + (BOT - TOP) + PAD_B)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "floorplan.svg"
    with open(out, "w") as f:
        f.write(draw())
    print(f"wrote {out}")
