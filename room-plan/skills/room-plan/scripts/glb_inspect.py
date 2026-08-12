#!/usr/bin/env python3
"""Inspect a .glb: dump the glTF JSON chunk's structure (no deps)."""
import json
import struct
import sys


def read_glb(path):
    with open(path, "rb") as f:
        magic, version, length = struct.unpack("<4sII", f.read(12))
        assert magic == b"glTF", magic
        chunks = []
        while f.tell() < length:
            clen, ctype = struct.unpack("<I4s", f.read(8))
            chunks.append((ctype, f.read(clen)))
    gltf = json.loads(next(d for t, d in chunks if t == b"JSON"))
    bins = [d for t, d in chunks if t.startswith(b"BIN")]
    return gltf, (bins[0] if bins else b""), version, length


def main(path):
    gltf, blob, version, length = read_glb(path)
    print(f"glb v{version}, {length:,} bytes, BIN chunk {len(blob):,} bytes")
    print("asset:", json.dumps(gltf.get("asset", {})))
    if "extras" in gltf:
        print("extras:", json.dumps(gltf["extras"])[:2000])
    for key in ("scenes", "nodes", "meshes", "materials", "accessors", "extensionsUsed"):
        v = gltf.get(key)
        if v is not None:
            print(f"{key}: {len(v) if isinstance(v, list) else v}")

    print("\n-- nodes --")
    for i, n in enumerate(gltf.get("nodes", [])):
        keys = {k: n[k] for k in n if k not in ("children",)}
        print(f"[{i}] {json.dumps(keys)[:400]}"
              + (f" children={n['children']}" if "children" in n else ""))

    print("\n-- meshes --")
    for i, m in enumerate(gltf.get("meshes", [])):
        prims = [
            {"attrs": list(p.get("attributes", {})), "mode": p.get("mode", 4),
             "material": p.get("material"), "indices": p.get("indices")}
            for p in m.get("primitives", [])
        ]
        print(f"[{i}] name={m.get('name')!r} extras={m.get('extras')} prims={json.dumps(prims)}")

    print("\n-- POSITION accessors (min/max, local space) --")
    for i, a in enumerate(gltf.get("accessors", [])):
        if a.get("type") == "VEC3" and "min" in a:
            print(f"[{i}] count={a['count']:>7} min={a['min']} max={a['max']}")


if __name__ == "__main__":
    main(sys.argv[1])
