#!/usr/bin/env python3
"""Find the current furniture's horizontal surfaces: what height, what footprint.

Table tops, console tops and coffee tables are all large horizontal planes at
characteristic heights, so an area-weighted height histogram over the band
between the floor and the window sill finds them, and the footprint of each peak
gives the plan area the piece actually occupies.

Usage: furniture.py scan.glb
"""
import math
import sys
from collections import defaultdict

from measure import rotate, wall_angle
from room_dims import histogram, peaks, read_glb, tri_data, triangles

BAND = (0.30, 1.40)   # above the floor: below is clutter, above is wall stuff
CELL = 0.05


def footprint(tris, up, flat, level, tol=0.05):
    """Occupancy of near-horizontal triangles within tol of `level`."""
    cells = defaultdict(float)
    for c, n, a in tris:
        if abs(n[up]) > 0.90 and abs(c[up] - level) <= tol:
            cells[(int(math.floor(c[flat[0]] / CELL)),
                   int(math.floor(c[flat[1]] / CELL)))] += a
    return cells


def clusters(cells, min_cells=100):
    """Split an occupancy set into 8-connected blobs, biggest first.

    Several pieces share a height (a table, a windowsill board, a cabinet top),
    so a height peak alone is not an object. Connectivity is what separates them.
    """
    seen, out = set(), []
    for start in cells:
        if start in seen:
            continue
        blob, q = set(), [start]
        seen.add(start)
        while q:
            x, y = q.pop()
            blob.add((x, y))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    nb = (x + dx, y + dy)
                    if nb in cells and nb not in seen:
                        seen.add(nb)
                        q.append(nb)
        if len(blob) >= min_cells:
            out.append(blob)
    return sorted(out, key=len, reverse=True)


def main(path):
    gltf, blob = read_glb(path)
    tris_raw = list(triangles(gltf, blob))
    tris = list(tri_data(tris_raw))
    up = max(range(3), key=lambda i: sum(a for _, n, a in tris if abs(n[i]) > 0.94))
    flat = [i for i in range(3) if i != up]
    hist, lo = histogram([(c[up], a) for c, n, a in tris if abs(n[up]) > 0.94], 0.02)
    pl = peaks(hist, 0.02, lo, min_frac=0.20, merge=0.15)
    floor = pl[0][0]
    theta = wall_angle(tris_raw, up, floor, flat)
    tris = list(tri_data(rotate(tris_raw, up, flat, theta)))
    axes = "xyz"
    print(f"floor at {floor:+.3f}; heights below are above the floor\n")

    band = [(c, n, a) for c, n, a in tris
            if abs(n[up]) > 0.90 and BAND[0] <= c[up] - floor <= BAND[1]]
    h, lo2 = histogram([(c[up], a) for c, n, a in band], 0.02)
    found = peaks(h, 0.02, lo2, min_frac=0.18, merge=0.12)
    print("horizontal surfaces in the 0.30-1.40 m band:\n")
    for level, area in found:
        cells = footprint(tris, up, flat, level, tol=0.06)
        if len(cells) < 40:                      # smaller than ~0.1 m2, skip
            continue
        print(f"  height {level - floor:.2f} m   peak area {area:.2f} m²   "
              f"{len(cells) * CELL * CELL:.2f} m² of surface in total")
        for blob in clusters(set(cells)):
            xs = [k[0] * CELL for k in blob]
            zs = [k[1] * CELL for k in blob]
            w = max(xs) + CELL - min(xs)
            dd = max(zs) + CELL - min(zs)
            print(f"    piece {w:.2f} × {dd:.2f} m at "
                  f"{axes[flat[0]]} {min(xs):+.2f}..{max(xs) + CELL:+.2f}, "
                  f"{axes[flat[1]]} {min(zs):+.2f}..{max(zs) + CELL:+.2f}"
                  f"   ({len(blob) * CELL * CELL:.2f} m² scanned)")
        print()


if __name__ == "__main__":
    main(sys.argv[1])
