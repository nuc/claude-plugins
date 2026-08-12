#!/usr/bin/env python3
"""Render orthographic plane-cuts and projections of a .glb scan as PNGs.

A horizontal plane-cut at ~1.2 m is the standard architectural section: walls
appear as crisp lines, furniture as blobs, and unlike a projection it cannot be
confused by things above or below the cut.

Usage: render.py scan.glb
"""
import math
import struct
import sys
import zlib

from room_dims import histogram, peaks, read_glb, tri_data, triangles

PX = 0.01  # metres per pixel


def png(path, w, h, pixels, bg=255):
    """Write an 8-bit greyscale PNG. `pixels` is a dict {(x, y): value}."""
    rows = []
    for y in range(h):
        row = bytearray([bg]) * w
        for x in range(w):
            v = pixels.get((x, y))
            if v is not None:
                row[x] = v
        rows.append(b"\x00" + bytes(row))
    raw = zlib.compress(b"".join(rows), 6)

    def chunk(tag, data):
        c = tag + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c))

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)))
        f.write(chunk(b"IDAT", raw))
        f.write(chunk(b"IEND", b""))


class Canvas:
    def __init__(self, xr, yr):
        self.x0, self.x1 = xr
        self.y0, self.y1 = yr
        self.w = int((self.x1 - self.x0) / PX) + 1
        self.h = int((self.y1 - self.y0) / PX) + 1
        self.px = {}

    def put(self, x, y, v):
        i = int((x - self.x0) / PX)
        j = int((y - self.y0) / PX)
        if 0 <= i < self.w and 0 <= j < self.h:
            self.px[(i, j)] = min(self.px.get((i, j), 255), v)

    def line(self, a, b, v=0):
        n = max(2, int(math.dist(a, b) / PX) + 1)
        for k in range(n + 1):
            t = k / n
            self.put(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, v)

    def ruler(self):
        """Tick marks every 1 m along the top and left edges."""
        for m in range(math.ceil(self.x0), math.floor(self.x1) + 1):
            for k in range(12):
                self.put(m, self.y0 + k * PX, 128)
        for m in range(math.ceil(self.y0), math.floor(self.y1) + 1):
            for k in range(12):
                self.put(self.x0 + k * PX, m, 128)

    def save(self, path):
        self.ruler()
        png(path, self.w, self.h, self.px)
        print(f"  {path}  {self.w}x{self.h}px  "
              f"x[{self.x0:.2f},{self.x1:.2f}] y[{self.y0:.2f},{self.y1:.2f}]")


def cut(tris_raw, axis, level):
    """Intersect triangles with the plane axis=level -> list of 2D segments in
    the two remaining axes."""
    other = [i for i in range(3) if i != axis]
    segs = []
    for tri in tris_raw:
        d = [v[axis] - level for v in tri]
        if min(d) > 0 or max(d) < 0:
            continue
        pts = []
        for i in range(3):
            j = (i + 1) % 3
            if (d[i] <= 0 <= d[j]) or (d[j] <= 0 <= d[i]):
                if d[i] == d[j]:
                    continue
                t = d[i] / (d[i] - d[j])
                pts.append(tuple(tri[i][k] + (tri[j][k] - tri[i][k]) * t for k in other))
        if len(pts) >= 2:
            segs.append((pts[0], pts[1]))
    return segs


def main(path):
    gltf, blob = read_glb(path)
    tris_raw = list(triangles(gltf, blob))
    tris = list(tri_data(tris_raw))
    axes = "xyz"

    up = max(range(3), key=lambda i: sum(a for _, n, a in tris if abs(n[i]) > 0.94))
    flat = [i for i in range(3) if i != up]
    horiz = [(c[up], a) for c, n, a in tris if abs(n[up]) > 0.94]
    hist, lo = histogram(horiz, 0.02)
    planes = peaks(hist, 0.02, lo, min_frac=0.20, merge=0.15)
    floor, ceil_ = planes[0][0], planes[-1][0]
    print(f"up={axes[up]}  floor={floor:+.3f}  ceiling={ceil_:+.3f}  "
          f"height={ceil_ - floor:.3f}\n")

    xr = (min(v[flat[0]] for t in tris_raw for v in t),
          max(v[flat[0]] for t in tris_raw for v in t))
    zr = (min(v[flat[1]] for t in tris_raw for v in t),
          max(v[flat[1]] for t in tris_raw for v in t))
    yr = (min(v[up] for t in tris_raw for v in t),
          max(v[up] for t in tris_raw for v in t))

    print("horizontal cuts (plan view):")
    for name, h in [("plan-0.10", floor + 0.10), ("plan-1.20", floor + 1.20),
                    ("plan-2.00", floor + 2.00), ("plan-3.00", floor + 3.00)]:
        c = Canvas(xr, zr)
        for a, b in cut(tris_raw, up, h):
            c.line(a, b)
        c.save(f"{name}.png")

    print("vertical cuts (section view, up is down in the image):")
    mid_x = (xr[0] + xr[1]) / 2
    mid_z = (zr[0] + zr[1]) / 2
    for name, axis, level, hr in [("section-x", flat[0], mid_x, zr),
                                  ("section-z", flat[1], mid_z, xr)]:
        c = Canvas(hr, yr)
        for a, b in cut(tris_raw, axis, level):
            # cut() returns coords in the two non-cut axes, ordered by axis index
            pa = (a[0], a[1]) if axis > up else (a[1], a[0])
            pb = (b[0], b[1]) if axis > up else (b[1], b[0])
            c.line(pa, pb)
        c.save(f"{name}.png")


if __name__ == "__main__":
    main(sys.argv[1])
