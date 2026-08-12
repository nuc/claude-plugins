#!/usr/bin/env python3
"""Extract room dimensions from a .glb room scan. No dependencies.

Method (all measurements are area-weighted, so dense photogrammetry noise
cannot outvote a real surface):
  1. read every triangle out of the BIN chunk
  2. find the up-axis: the axis whose near-parallel triangles carry the most area
  3. floor / ceiling = the two strongest peaks in the height histogram of
     horizontal triangles  -> clear height
  4. walls = peaks in the position histogram of vertical triangles, per
     horizontal axis  -> room width / depth
  5. footprint = occupancy grid of everything between floor and ceiling
"""
import json
import math
import struct
import sys
from collections import defaultdict

CT = {5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2),
      5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def read_glb(path):
    with open(path, "rb") as f:
        magic, _, length = struct.unpack("<4sII", f.read(12))
        assert magic == b"glTF"
        gltf, blob = None, b""
        while f.tell() < length:
            clen, ctype = struct.unpack("<I4s", f.read(8))
            data = f.read(clen)
            if ctype == b"JSON":
                gltf = json.loads(data)
            elif ctype.startswith(b"BIN"):
                blob = data
    return gltf, blob


def read_accessor(gltf, blob, idx):
    """Return a list of tuples (or scalars) for accessor idx."""
    acc = gltf["accessors"][idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    fmt, size = CT[acc["componentType"]]
    n = NCOMP[acc["type"]]
    stride = bv.get("byteStride") or size * n
    base = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    out = []
    unpack = struct.Struct("<" + fmt * n).unpack_from
    for i in range(acc["count"]):
        v = unpack(blob, base + i * stride)
        out.append(v[0] if n == 1 else v)
    return out


def triangles(gltf, blob):
    """Yield (a, b, c) world-space vertex triples for every mesh in the scene."""
    for node in gltf["nodes"]:
        if any(k in node for k in ("matrix", "translation", "rotation", "scale")):
            print("WARNING: node transform present, not applied:", node, file=sys.stderr)
    for mesh in gltf["meshes"]:
        for prim in mesh["primitives"]:
            if prim.get("mode", 4) != 4:
                continue
            pos = read_accessor(gltf, blob, prim["attributes"]["POSITION"])
            idx = read_accessor(gltf, blob, prim["indices"]) if "indices" in prim \
                else range(len(pos))
            idx = list(idx)
            for i in range(0, len(idx) - 2, 3):
                yield pos[idx[i]], pos[idx[i + 1]], pos[idx[i + 2]]


def tri_data(tris):
    """Per-triangle (centroid, unit normal, area)."""
    for a, b, c in tris:
        u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        nx = u[1] * v[2] - u[2] * v[1]
        ny = u[2] * v[0] - u[0] * v[2]
        nz = u[0] * v[1] - u[1] * v[0]
        m = math.sqrt(nx * nx + ny * ny + nz * nz)
        if m == 0:
            continue
        yield ((a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3, (a[2] + b[2] + c[2]) / 3), \
              (nx / m, ny / m, nz / m), m / 2


def peaks(hist, binsize, lo, min_frac=0.15, merge=0.10):
    """Local maxima of a {bin: area} histogram, >= min_frac of the global max,
    merged when closer than `merge` metres. Returns [(position, area)] sorted."""
    if not hist:
        return []
    top = max(hist.values())
    cands = sorted((b for b, a in hist.items() if a >= top * min_frac),
                   key=lambda b: -hist[b])
    kept = []
    for b in cands:
        pos = lo + (b + 0.5) * binsize
        if all(abs(pos - p) > merge for p, _ in kept):
            kept.append((pos, hist[b]))
    return sorted(kept)


def histogram(samples, binsize):
    """samples: iterable of (coordinate, weight)."""
    lo = min(s[0] for s in samples)
    hist = defaultdict(float)
    for c, w in samples:
        hist[int((c - lo) / binsize)] += w
    return hist, lo


def fmt_m(x):
    return f"{x:.2f} m ({x * 100:.0f} cm)"


def main(path):
    gltf, blob = read_glb(path)
    tris = list(tri_data(triangles(gltf, blob)))
    total_area = sum(t[2] for t in tris)
    print(f"{len(tris):,} triangles, {total_area:.1f} m² of surface\n")

    # --- raw bounding box -------------------------------------------------
    axes = "xyz"
    mins = [min(c[i] for c, _, _ in tris) for i in range(3)]
    maxs = [max(c[i] for c, _, _ in tris) for i in range(3)]

    # --- up axis: which axis do the biggest flat surfaces point along? -----
    axis_area = [sum(a for _, n, a in tris if abs(n[i]) > 0.94) for i in range(3)]
    up = max(range(3), key=lambda i: axis_area[i])
    flat = [i for i in range(3) if i != up]
    print("area of surfaces perpendicular to each axis: "
          + ", ".join(f"{axes[i]}={axis_area[i]:.1f} m²" for i in range(3))
          + f"  ->  up axis = {axes[up]}\n")

    # --- floor & ceiling ---------------------------------------------------
    horiz = [(c[up], a) for c, n, a in tris if abs(n[up]) > 0.94]
    hist, lo = histogram(horiz, 0.02)
    planes = peaks(hist, 0.02, lo, min_frac=0.20, merge=0.15)
    print("horizontal planes (height, area):")
    for p, a in planes:
        print(f"  {p:+.3f}  {a:6.1f} m²")
    floor, ceil_ = planes[0][0], planes[-1][0]
    print(f"\n  floor  {floor:+.3f}\n  ceiling {ceil_:+.3f}"
          f"\n  CLEAR HEIGHT = {fmt_m(ceil_ - floor)}\n")

    # --- walls -------------------------------------------------------------
    inside = [(c, n, a) for c, n, a in tris if floor + 0.15 < c[up] < ceil_ - 0.15]
    dims = {}
    for i in flat:
        vert = [(c[i], a) for c, n, a in inside if abs(n[i]) > 0.90]
        hist, lo = histogram(vert, 0.02)
        wp = peaks(hist, 0.02, lo, min_frac=0.25, merge=0.30)
        print(f"wall planes along {axes[i]} (position, area):")
        for p, a in wp:
            print(f"  {p:+.3f}  {a:6.1f} m²")
        dims[i] = (wp[0][0], wp[-1][0])
        print(f"  span between outermost walls = {fmt_m(wp[-1][0] - wp[0][0])}"
              f"   [raw bbox {fmt_m(maxs[i] - mins[i])}]\n")

    # --- footprint ---------------------------------------------------------
    cell = 0.10
    occ = set()
    for c, _, _ in inside:
        occ.add((int(c[flat[0]] / cell), int(c[flat[1]] / cell)))
    print(f"occupied floor cells ({cell * 100:.0f} cm grid): {len(occ)}"
          f"  ->  ~{len(occ) * cell * cell:.1f} m² footprint\n")

    a, b = (dims[flat[0]][1] - dims[flat[0]][0], dims[flat[1]][1] - dims[flat[1]][0])
    print("=" * 52)
    print(f"ROOM  {a:.2f} m x {b:.2f} m x {ceil_ - floor:.2f} m (h)")
    print(f"      floor area {a * b:.1f} m²   volume {a * b * (ceil_ - floor):.1f} m³")
    print("=" * 52)

    # --- ascii floorplan ---------------------------------------------------
    print("\nfloorplan (vertical surfaces only, 10 cm cells, "
          f"{axes[flat[0]]} across / {axes[flat[1]]} down):")
    wallocc = set()
    for c, n, _ in inside:
        if max(abs(n[flat[0]]), abs(n[flat[1]])) > 0.70:
            wallocc.add((int(c[flat[0]] / cell), int(c[flat[1]] / cell)))
    xs = [p[0] for p in wallocc]
    ys = [p[1] for p in wallocc]
    for y in range(min(ys), max(ys) + 1):
        print("".join("#" if (x, y) in wallocc else "." for x in range(min(xs), max(xs) + 1)))


if __name__ == "__main__":
    main(sys.argv[1])
