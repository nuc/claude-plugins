#!/usr/bin/env python3
"""Final room measurement from a .glb scan, plus an annotated interior outline.

Measures off horizontal plane-cuts rather than projections:
  * clear height   = gap between the floor and ceiling plane peaks
  * floor area     = flood-filled interior of the cut at 1.20 m (the standard
                     architectural cut height), which ignores drift outside the
                     room and furniture that does not reach the cut
  * width / depth  = distance between the dominant opposing wall lines, found by
                     histogramming cut-segment *length* at four heights, so a
                     wall that is real at every height outvotes a wardrobe

Usage: measure.py scan.glb
"""
import math
import sys
from collections import defaultdict, deque

from render import cut, png
from room_dims import histogram, peaks, read_glb, tri_data, triangles

GRID = 0.01  # metres per cell for the interior fill
CUT_HEIGHTS = (1.00, 1.40, 1.80, 2.20)
PLAN_HEIGHT = 1.20


def wall_angle(tris_raw, up, floor, flat):
    """The room's own horizontal orientation, in degrees.

    A scan is gravity-aligned (so `up` is right) but its horizontal axes are
    just wherever the phone was pointing when the capture started. Walls in a
    room are mutually parallel/perpendicular, so their directions cluster at one
    angle mod 90 deg: histogram segment direction weighted by segment length and
    take the peak. Measuring before this rotation inflates every dimension.
    """
    hist = defaultdict(float)
    for dh in CUT_HEIGHTS:
        for a, b in cut(tris_raw, up, floor + dh):
            length = math.dist(a, b)
            if length < 0.05:  # short segments carry no reliable direction
                continue
            ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 90.0
            hist[int(ang / 0.5)] += length
    peak = max(hist, key=lambda b: hist[b])
    # refine: length-weighted mean over bins within +-3 deg, respecting the wrap
    num = den = 0.0
    for b, wgt in hist.items():
        d = (b - peak) * 0.5
        d = (d + 45) % 90 - 45
        if abs(d) <= 3.0:
            num += d * wgt
            den += wgt
    theta = (peak * 0.5 + 0.25) + (num / den if den else 0.0)
    total = sum(hist.values())
    aligned = sum(w for b, w in hist.items()
                  if abs(((b - peak) * 0.5 + 45) % 90 - 45) <= 3.0)
    print(f"wall orientation {theta:.2f} deg off the export axes "
          f"({aligned / total * 100:.0f}% of wall length within 3 deg of it)")
    return theta


def rotate(tris_raw, up, flat, theta):
    """Rotate the scan about the up axis so the walls become axis-aligned."""
    c, s = math.cos(math.radians(-theta)), math.sin(math.radians(-theta))
    out = []
    for tri in tris_raw:
        new = []
        for v in tri:
            p = list(v)
            p[flat[0]] = v[flat[0]] * c - v[flat[1]] * s
            p[flat[1]] = v[flat[0]] * s + v[flat[1]] * c
            new.append(tuple(p))
        out.append(tuple(new))
    return out


def rasterize(segs, x0, y0, w, h):
    """Draw segments into a set of occupied cells (dense enough to be watertight)."""
    occ = set()
    for a, b in segs:
        n = max(2, int(math.dist(a, b) / GRID * 2) + 1)
        for k in range(n + 1):
            t = k / n
            i = int((a[0] + (b[0] - a[0]) * t - x0) / GRID)
            j = int((a[1] + (b[1] - a[1]) * t - y0) / GRID)
            if 0 <= i < w and 0 <= j < h:
                occ.add((i, j))
    return occ


def interior(occ, w, h):
    """Cells enclosed by the occupied outline: everything the outside cannot reach."""
    out, q = set(), deque()
    for i in range(w):
        for j in (0, h - 1):
            if (i, j) not in occ:
                out.add((i, j))
                q.append((i, j))
    for j in range(h):
        for i in (0, w - 1):
            if (i, j) not in occ:
                out.add((i, j))
                q.append((i, j))
    while q:
        x, y = q.popleft()
        for nb in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nb[0] < w and 0 <= nb[1] < h and nb not in occ and nb not in out:
                out.add(nb)
                q.append(nb)
    return {(i, j) for i in range(w) for j in range(h)
            if (i, j) not in out and (i, j) not in occ}


def wall_lines(tris_raw, up, floor, flat, axis_of_interest, bounds):
    """Histogram cut-segment length by position along one horizontal axis,
    summed over several cut heights. Peaks are wall planes."""
    hist = defaultdict(float)
    k = 0 if axis_of_interest == flat[0] else 1  # index within the cut's 2D coords
    for dh in CUT_HEIGHTS:
        for a, b in cut(tris_raw, up, floor + dh):
            length = math.dist(a, b)
            # only segments running *along* the wall (i.e. barely moving in k)
            if abs(a[k] - b[k]) > 0.03:
                continue
            pos = (a[k] + b[k]) / 2
            if not bounds[0] - 0.20 <= pos <= bounds[1] + 0.20:
                continue
            hist[int((pos - (bounds[0] - 0.20)) / 0.02)] += length
    return peaks(hist, 0.02, bounds[0] - 0.20, min_frac=0.30, merge=0.25)


def svg_plan(path, mask, occ, x0, y0, w, h, labels):
    """Trace the interior mask as a coarse pixel map with dimension annotations."""
    step = 5  # draw at 5 cm
    px = 3.2
    W, H = w // step, h // step
    cells = {(i // step, j // step) for (i, j) in mask}
    wall = {(i // step, j // step) for (i, j) in occ}
    pad = 74
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W * px + 2 * pad:.0f}" '
           f'height="{H * px + 2 * pad:.0f}" font-family="ui-sans-serif,system-ui,sans-serif">',
           '<rect width="100%" height="100%" fill="#fbfaf8"/>',
           f'<g transform="translate({pad},{pad})">']
    for (i, j) in cells:
        out.append(f'<rect x="{i * px:.1f}" y="{j * px:.1f}" width="{px:.1f}" '
                   f'height="{px:.1f}" fill="#e8e2d8"/>')
    for (i, j) in wall:
        out.append(f'<rect x="{i * px:.1f}" y="{j * px:.1f}" width="{px:.1f}" '
                   f'height="{px:.1f}" fill="#3d3833"/>')
    mid_x, mid_y = W * px / 2, H * px / 2
    out.append(f'<line x1="0" y1="-34" x2="{W * px:.1f}" y2="-34" stroke="#b04a2f" '
               'stroke-width="1.5"/>')
    out.append(f'<line x1="-34" y1="0" x2="-34" y2="{H * px:.1f}" stroke="#b04a2f" '
               'stroke-width="1.5"/>')
    out.append(f'<text x="{mid_x:.1f}" y="-42" text-anchor="middle" font-size="17" '
               f'fill="#b04a2f">{labels[0]}</text>')
    out.append(f'<text x="-42" y="{mid_y:.1f}" text-anchor="middle" font-size="17" '
               f'fill="#b04a2f" transform="rotate(-90,-42,{mid_y:.1f})">{labels[1]}</text>')
    out.append(f'<text x="{mid_x:.1f}" y="{H * px + 34:.1f}" text-anchor="middle" '
               f'font-size="15" fill="#6b6459">{labels[2]}</text>')
    out.append("</g></svg>")
    with open(path, "w") as f:
        f.write("\n".join(out))


def main(path):
    gltf, blob = read_glb(path)
    tris_raw = list(triangles(gltf, blob))
    tris = list(tri_data(tris_raw))
    axes = "xyz"

    up = max(range(3), key=lambda i: sum(a for _, n, a in tris if abs(n[i]) > 0.94))
    flat = [i for i in range(3) if i != up]
    hist, lo = histogram([(c[up], a) for c, n, a in tris if abs(n[up]) > 0.94], 0.02)
    planes = peaks(hist, 0.02, lo, min_frac=0.20, merge=0.15)
    floor, ceil_ = planes[0][0], planes[-1][0]
    height = ceil_ - floor

    print(f"up axis {axes[up]};  floor {floor:+.3f} m, ceiling {ceil_:+.3f} m")
    print(f"CLEAR HEIGHT           {height:.2f} m")

    # how flat are those two planes? their spread is the height error bar
    for label, level in (("floor", floor), ("ceiling", ceil_)):
        band = sorted(c[up] for c, n, a in tris
                      if abs(n[up]) > 0.94 and abs(c[up] - level) < 0.25)
        p05, p95 = band[len(band) // 20], band[-len(band) // 20]
        print(f"  {label:8s} plane p05..p95 = {p05:+.3f}..{p95:+.3f} m "
              f"(spread {(p95 - p05) * 100:.0f} cm, {len(band):,} triangles)")
    print()

    theta = wall_angle(tris_raw, up, floor, flat)
    tris_raw = rotate(tris_raw, up, flat, theta)
    print()

    # --- interior of the 1.20 m cut ---------------------------------------
    segs = cut(tris_raw, up, floor + PLAN_HEIGHT)
    xs = [p[0] for s in segs for p in s]
    ys = [p[1] for s in segs for p in s]
    x0, x1, y0, y1 = min(xs) - 0.1, max(xs) + 0.1, min(ys) - 0.1, max(ys) + 0.1
    w = int((x1 - x0) / GRID) + 1
    h = int((y1 - y0) / GRID) + 1
    occ = rasterize(segs, x0, y0, w, h)
    mask = interior(occ, w, h)
    area = len(mask) * GRID * GRID
    print(f"interior of the {PLAN_HEIGHT:.2f} m cut: {len(mask):,} cells of "
          f"{GRID * 100:.0f} cm  ->  FLOOR AREA {area:.1f} m²")

    mi = [min(c[0] for c in mask), min(c[1] for c in mask)]
    ma = [max(c[0] for c in mask), max(c[1] for c in mask)]
    ext = [(ma[k] - mi[k] + 1) * GRID for k in (0, 1)]
    print(f"interior extent  {axes[flat[0]]} {ext[0]:.2f} m   "
          f"{axes[flat[1]]} {ext[1]:.2f} m")

    rows = defaultdict(list)
    cols = defaultdict(list)
    for i, j in mask:
        rows[j].append(i)
        cols[i].append(j)
    rs = sorted((max(v) - min(v) + 1) * GRID for v in rows.values())
    cs = sorted((max(v) - min(v) + 1) * GRID for v in cols.values())
    print(f"clear width per row   median {rs[len(rs) // 2]:.2f} m  "
          f"(p10 {rs[len(rs) // 10]:.2f}, p90 {rs[-len(rs) // 10]:.2f})")
    print(f"clear depth per col   median {cs[len(cs) // 2]:.2f} m  "
          f"(p10 {cs[len(cs) // 10]:.2f}, p90 {cs[-len(cs) // 10]:.2f})")
    print(f"outline fills {area / (ext[0] * ext[1]) * 100:.0f}% of its "
          f"{ext[0]:.2f} x {ext[1]:.2f} m bounding rectangle\n")

    # --- per-wall profile -------------------------------------------------
    # For each of the four sides, look at where the interior boundary actually
    # sits along that side. The mode is the wall plane; the spread tells you how
    # much is niche/furniture/scan warp, which is the real error bar here.
    print("per-wall boundary profile (mode = wall plane, spread = niches + warp):")
    sides = {}
    for name, table, k, pick in (("left  (-x)", rows, 0, min), ("right (+x)", rows, 0, max),
                                 ("top   (-z)", cols, 1, min), ("bottom(+z)", cols, 1, max)):
        vals = [pick(v) for v in table.values()]
        origin = x0 if k == 0 else y0
        bins = defaultdict(int)
        for v in vals:
            bins[round((origin + v * GRID) / 0.05)] += 1
        mode = max(bins, key=lambda b: bins[b]) * 0.05
        real = [origin + v * GRID for v in vals]
        real.sort()
        p05, p95 = real[len(real) // 20], real[-len(real) // 20]
        frac = sum(n for b, n in bins.items() if abs(b * 0.05 - mode) <= 0.05) / len(vals)
        sides[name] = mode
        print(f"  {name}  mode {mode:+.2f} m  ({frac * 100:.0f}% of the side within "
              f"±5 cm)   p05 {p05:+.2f}  p95 {p95:+.2f}  full range "
              f"{real[0]:+.2f}..{real[-1]:+.2f}")
    span_x = sides["right (+x)"] - sides["left  (-x)"]
    span_z = sides["bottom(+z)"] - sides["top   (-z)"]
    print(f"  wall-plane spans:  {axes[flat[0]]} {span_x:.2f} m   "
          f"{axes[flat[1]]} {span_z:.2f} m\n")

    # --- dominant wall lines ---------------------------------------------
    dims = {}
    for k, ax in enumerate(flat):
        bounds = (x0, x1) if k == 0 else (y0, y1)
        lines = wall_lines(tris_raw, up, floor, flat, ax, bounds)
        print(f"wall lines along {axes[ax]} (position, cut length summed over "
              f"{len(CUT_HEIGHTS)} heights):")
        for p, ln in lines:
            print(f"   {p:+.3f} m   {ln:5.1f} m")
        dims[ax] = lines[-1][0] - lines[0][0]
        print(f"   dominant wall-to-wall = {dims[ax]:.2f} m\n")

    # headline uses the wall planes (what a tape measure against the wall gives);
    # the cut-line peaks and the outline bbox are cross-checks on the same walls
    a, b = span_x, span_z
    print("=" * 62)
    print(f"  LIVING ROOM   {a:.2f} m x {b:.2f} m wall-to-wall, {height:.2f} m high")
    print(f"  gross floor   {a * b:.1f} m²      volume {a * b * height:.1f} m³")
    print(f"  clear outline {area:.1f} m² at the {PLAN_HEIGHT:.2f} m cut "
          f"(tall furniture excluded)")
    print(f"  wall surface  ~{2 * (a + b) * height:.0f} m² gross, before openings")
    print(f"  cross-checks  cut-line peaks {dims[flat[0]]:.2f} x {dims[flat[1]]:.2f} m; "
          f"outline bbox {ext[0]:.2f} x {ext[1]:.2f} m (incl. niches)")
    print("=" * 62)

    svg_plan("outline.svg", mask, occ, x0, y0, w, h,
             (f"{a:.2f} m", f"{b:.2f} m",
              f"cut at {PLAN_HEIGHT:.2f} m above floor · {a * b:.1f} m² gross · "
              f"ceiling {height:.2f} m"))
    pixels = {c: 210 for c in mask}
    pixels.update({c: 30 for c in occ})
    png("outline.png", w, h, pixels)
    print("\nwrote outline.svg, outline.png")


if __name__ == "__main__":
    main(sys.argv[1])
