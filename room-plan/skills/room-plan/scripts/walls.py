#!/usr/bin/env python3
"""Per-wall usable runs, and where the openings are.

Furniture does not care about a room's area, it cares whether one wall has an
uninterrupted straight run long enough to take it. So walk each wall and record
how far the boundary sits from the wall plane:

  flush     within 5 cm of the wall plane  -> usable wall
  recess    behind the wall plane          -> window reveal, door, chimney gap
  blocked   in front of the wall plane     -> furniture or a projection

Comparing the cut at 1.20 m (furniture present) with 2.00 m (above most
furniture) separates the two: a feature in both is architecture, a feature only
at 1.20 m is something you can move.

Usage: walls.py scan.glb
"""
import math
import sys
from collections import defaultdict

from measure import (GRID, interior, rasterize, rotate, wall_angle)
from render import cut
from room_dims import histogram, peaks, read_glb, tri_data, triangles

FLUSH = 0.05     # within this of the wall plane counts as usable wall
FEATURE = 0.08   # a run must deviate by this much to be called a feature
CORNER = 0.15    # ignore this much at each end: the mesh rounds off corners


def profile(mask, k, sign, origin_a, origin_b):
    """For each position along a wall, how far the boundary lies beyond the wall
    plane. k=0 -> the wall runs along the second axis; sign=-1 -> the low side."""
    table = defaultdict(list)
    for i, j in mask:
        along, across = (j, i) if k == 0 else (i, j)
        table[along].append(across)
    prof = {}
    for along, vals in table.items():
        edge = min(vals) if sign < 0 else max(vals)
        pos_along = (origin_b if k == 0 else origin_a) + along * GRID
        pos_across = (origin_a if k == 0 else origin_b) + edge * GRID
        prof[round(pos_along, 3)] = pos_across
    return prof


def runs(prof, plane, sign, label):
    """Classify the wall into flush / recess / blocked runs."""
    keys = sorted(prof)
    keys = [p for p in keys if keys[0] + CORNER <= p <= keys[-1] - CORNER]
    out, cur = [], None
    for p in keys:
        d = (prof[p] - plane) * sign      # positive = beyond the wall plane
        kind = "flush" if abs(d) <= FLUSH else ("recess" if d > 0 else "blocked")
        if cur and cur[0] == kind and p - cur[2] < 0.05:
            cur[2] = p
            cur[3].append(d)
        else:
            if cur:
                out.append(cur)
            cur = [kind, p, p, [d]]
    if cur:
        out.append(cur)
    merged = []
    for kind, a, b, ds in out:
        if b - a < 0.10 and merged:      # absorb slivers into the previous run
            merged[-1][2] = b
            continue
        merged.append([kind, a, b, ds])
    return merged


def report(name, prof, plane, sign, wall_from, wall_to):
    rs = runs(prof, plane, sign, name)
    flush = [(b - a, a, b) for k, a, b, ds in rs if k == "flush"]
    flush.sort(reverse=True)
    print(f"\n{name}: wall plane at {plane:+.2f} m, "
          f"{wall_to - wall_from:.2f} m long")
    if flush:
        ln, a, b = flush[0]
        print(f"  longest flush run  {ln:.2f} m   from {a:+.2f} to {b:+.2f}")
        if len(flush) > 1:
            print("  other flush runs   "
                  + ", ".join(f"{ln:.2f} m ({a:+.2f}..{b:+.2f})"
                              for ln, a, b in flush[1:4]))
    for kind, a, b, ds in rs:
        if kind == "flush" or b - a < 0.25:
            continue
        depth = sum(ds) / len(ds)
        print(f"  {kind:8s} {b - a:.2f} m wide at {a:+.2f}..{b:+.2f}, "
              f"{abs(depth) * 100:.0f} cm {'deep' if kind == 'recess' else 'proud'} "
              f"(max {max(abs(d) for d in ds) * 100:.0f} cm)")
    return flush


def analyse(tris_raw, up, floor, flat, height, axes, heights):
    for dh in heights:
        print(f"\n--- cut at {dh:.2f} m above floor ---")
        segs = cut(tris_raw, up, floor + dh)
        xs = [p[0] for s in segs for p in s]
        ys = [p[1] for s in segs for p in s]
        x0, y0 = min(xs) - 0.1, min(ys) - 0.1
        w = int((max(xs) + 0.1 - x0) / GRID) + 1
        h = int((max(ys) + 0.1 - y0) / GRID) + 1
        mask = interior(rasterize(segs, x0, y0, w, h), w, h)
        if not mask:
            print("  (no closed interior at this height)")
            continue
        planes = {}
        for k, sign in ((0, -1), (0, 1), (1, -1), (1, 1)):
            prof = profile(mask, k, sign, x0, y0)
            bins = defaultdict(int)
            for v in prof.values():
                bins[round(v / 0.05)] += 1
            planes[(k, sign)] = (max(bins, key=lambda b: bins[b]) * 0.05, prof)
        span = {k: planes[(k, 1)][0] - planes[(k, -1)][0] for k in (0, 1)}
        print(f"  wall-to-wall: {axes[flat[0]]} {span[0]:.2f} m, "
              f"{axes[flat[1]]} {span[1]:.2f} m, height {height:.2f} m")
        for (k, sign), (plane, prof) in planes.items():
            side = f"{'low' if sign < 0 else 'high'}-{axes[flat[k]]}"
            other = planes[(1 - k, -1)][0], planes[(1 - k, 1)][0]
            report(f"wall {side}", prof, plane, sign, *other)


def main(path, *heights):
    gltf, blob = read_glb(path)
    tris_raw = list(triangles(gltf, blob))
    tris = list(tri_data(tris_raw))
    axes = "xyz"
    up = max(range(3), key=lambda i: sum(a for _, n, a in tris if abs(n[i]) > 0.94))
    flat = [i for i in range(3) if i != up]
    hist, lo = histogram([(c[up], a) for c, n, a in tris if abs(n[up]) > 0.94], 0.02)
    pl = peaks(hist, 0.02, lo, min_frac=0.20, merge=0.15)
    floor, ceil_ = pl[0][0], pl[-1][0]
    theta = wall_angle(tris_raw, up, floor, flat)
    tris_raw = rotate(tris_raw, up, flat, theta)
    hs = [float(h) for h in heights] or [0.10, 0.60, 1.20, 2.00, 2.60]
    analyse(tris_raw, up, floor, flat, ceil_ - floor, axes, hs)


if __name__ == "__main__":
    main(*sys.argv[1:])
