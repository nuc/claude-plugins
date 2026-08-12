#!/usr/bin/env python3
"""Tell a window from a balcony door, and find the sill height.

Both read as a recess in plan, so a single plan cut cannot separate them. What
separates them is the height profile: a balcony door's opening runs to the floor,
a window's stops at its sill. So walk up the window wall in 10 cm bands and, for
each band, measure how far behind the wall plane the geometry sits.

Usage: openings.py scan.glb
"""
import sys
from collections import defaultdict

from measure import rotate, wall_angle
from room_dims import histogram, peaks, read_glb, tri_data, triangles

WALL_Z = 3.42          # window wall plane, from walls.py
BEYOND = 0.08          # deeper than this behind the plane counts as an opening
BAND = 0.10            # height band
OPENINGS = {"right on the plan (x -1.64..-0.47)": (-1.64, -0.47),
            "left on the plan  (x +0.47..+1.62)": (+0.47, +1.62)}


def main(path):
    gltf, blob = read_glb(path)
    tris_raw = list(triangles(gltf, blob))
    tris = list(tri_data(tris_raw))
    up = max(range(3), key=lambda i: sum(a for _, n, a in tris if abs(n[i]) > 0.94))
    flat = [i for i in range(3) if i != up]
    hist, lo = histogram([(c[up], a) for c, n, a in tris if abs(n[up]) > 0.94], 0.02)
    pl = peaks(hist, 0.02, lo, min_frac=0.20, merge=0.15)
    floor, ceil_ = pl[0][0], pl[-1][0]
    theta = wall_angle(tris_raw, up, floor, flat)
    tris = list(tri_data(rotate(tris_raw, up, flat, theta)))
    print(f"floor {floor:+.3f}, ceiling {ceil_:+.3f}, wall plane z={WALL_Z:+.2f}\n")

    # deepest geometry behind the wall plane, per opening per height band
    prof = {k: defaultdict(float) for k in OPENINGS}
    area = {k: defaultdict(float) for k in OPENINGS}
    for c, n, a in tris:
        h = c[up] - floor
        if not 0 <= h <= ceil_ - floor:
            continue
        for key, (xa, xb) in OPENINGS.items():
            if xa <= c[flat[0]] <= xb and c[flat[1]] > WALL_Z + BEYOND:
                b = int(h / BAND)
                prof[key][b] = max(prof[key][b], c[flat[1]] - WALL_Z)
                area[key][b] += a

    for key in OPENINGS:
        print(f"{key}")
        print("   height band   max depth   area beyond the plane")
        bands = sorted(set(prof[key]) | set(area[key]))
        openings_from = None
        for b in bands:
            d, ar = prof[key].get(b, 0), area[key].get(b, 0)
            if ar < 0.02:                      # ignore specks
                continue
            if openings_from is None:
                openings_from = b * BAND
            bar = "#" * min(28, int(ar * 40))
            print(f"   {b * BAND:4.2f}-{b * BAND + BAND:4.2f} m   "
                  f"{d * 100:5.0f} cm   {ar:5.2f} m²  {bar}")
        lowest = openings_from if openings_from is not None else -1
        verdict = ("BALCONY DOOR: the opening reaches the floor"
                   if lowest <= 0.25 else
                   f"WINDOW: sill at about {lowest:.2f} m above the floor")
        print(f"   -> lowest opening geometry at {lowest:.2f} m  ->  {verdict}\n")


if __name__ == "__main__":
    main(sys.argv[1])
