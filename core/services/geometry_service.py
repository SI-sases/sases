"""Minimal local 3D geometry executor (Phase 0 spike)."""
from __future__ import annotations

import struct
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
ARTIFACTS = ROOT / "data" / "artifacts"


def _tri(n, a, b, c) -> str:
    return ("facet normal %f %f %f\n  outer loop\n" % n + "    vertex %f %f %f\n" % a +
            "    vertex %f %f %f\n" % b + "    vertex %f %f %f\n" % c +
            "  endloop\nendfacet\n")


def box_stl(width: float = 20, depth: float = 20, height: float = 20) -> bytes:
    w, d, h = float(width) / 2, float(depth) / 2, float(height) / 2
    v = [(-w,-d,-h),(w,-d,-h),(w,d,-h),(-w,d,-h),(-w,-d,h),(w,-d,h),(w,d,h),(-w,d,h)]
    faces = [((0,0,-1),(0,1,2,3)),((0,0,1),(4,7,6,5)),((0,-1,0),(0,4,5,1)),
             ((0,1,0),(3,2,6,7)),((-1,0,0),(0,3,7,4)),((1,0,0),(1,5,6,2))]
    out = ["solid sases_box\n"]
    for n, (a,b,c,e) in faces:
        out.append(_tri(n, v[a], v[b], v[c])); out.append(_tri(n, v[a], v[c], v[e]))
    out.append("endsolid sases_box\n")
    return "".join(out).encode("utf-8")


def _transform_ascii_stl(text: str, sx: float, sy: float, sz: float, dx: float, dy: float, dz: float) -> bytes:
    import re as _re
    out = []
    for line in text.splitlines():
        m = _re.match(r"(\s*vertex\s+)([-0-9.eE]+)(\s+)([-0-9.eE]+)(\s+)([-0-9.eE]+)(.*)", line)
        if m:
            x, y, z = float(m.group(2)) * sx + dx, float(m.group(4)) * sy + dy, float(m.group(6)) * sz + dz
            out.append(m.group(1) + ("%.6f" % x) + m.group(3) + ("%.6f" % y) + m.group(5) + ("%.6f" % z) + m.group(7))
        else:
            out.append(line)
    return ("\n".join(out) + "\n").encode("utf-8")


def run_node(ntype: str, cfg: dict, inputs: list | None = None) -> dict:
    if ntype == "si.3d.import":
        src = str(cfg.get("path") or "").strip()
        if not src:
            raise ValueError("si.3d.import requires config.path")
        p = Path(src)
        if not p.is_file() or p.suffix.lower() != ".stl":
            raise ValueError("si.3d.import requires an STL file")
        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        out = ARTIFACTS / ("import_" + uuid.uuid4().hex[:16] + ".stl")
        out.write_bytes(p.read_bytes())
        return {"output": str(out), "url": "/artifacts/" + out.name, "format": "stl", "source": str(p), "bytes": out.stat().st_size}
    if ntype == "si.3d.transform":
        src = ""
        for item in (inputs or []):
            res = item.get("result") if isinstance(item, dict) else None
            if isinstance(res, dict) and res.get("output"):
                src = str(res["output"]); break
        if not src or not Path(src).is_file():
            raise ValueError("si.3d.transform requires upstream geometry")
        text = Path(src).read_text(encoding="utf-8", errors="ignore")
        if not text.lstrip().startswith("solid"):
            raise ValueError("transform supports ASCII STL only")
        data = _transform_ascii_stl(text, float(cfg.get("sx") or 1), float(cfg.get("sy") or 1), float(cfg.get("sz") or 1),
                                     float(cfg.get("dx") or 0), float(cfg.get("dy") or 0), float(cfg.get("dz") or 0))
        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        path = ARTIFACTS / ("xform_" + uuid.uuid4().hex[:16] + ".stl")
        path.write_bytes(data)
        return {"output": str(path), "url": "/artifacts/" + path.name, "format": "stl", "source": src, "bytes": path.stat().st_size}
    if ntype == "si.3d.export":
        src = ""
        for item in (inputs or []):
            res = item.get("result") if isinstance(item, dict) else None
            if isinstance(res, dict) and res.get("output"):
                src = str(res["output"]); break
        if not src or not Path(src).is_file():
            raise ValueError("si.3d.export requires an upstream geometry result")
        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        path = ARTIFACTS / ("export_" + uuid.uuid4().hex[:16] + ".stl")
        path.write_bytes(Path(src).read_bytes())
        return {"output": str(path), "url": "/artifacts/" + path.name, "format": "stl",
                "source": src, "bytes": path.stat().st_size}
    if ntype != "si.3d.box":
        raise ValueError("unsupported 3d node: " + ntype)
    w = float(cfg.get("width") or 20); d = float(cfg.get("depth") or 20); h = float(cfg.get("height") or 20)
    if not (0 < w <= 10000 and 0 < d <= 10000 and 0 < h <= 10000):
        raise ValueError("dimensions out of range")
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    name = "box_" + uuid.uuid4().hex[:16] + ".stl"
    path = ARTIFACTS / name
    path.write_bytes(box_stl(w, d, h))
    return {"output": str(path), "url": "/artifacts/" + name, "format": "stl",
            "triangles": 12, "width": w, "depth": d, "height": h, "bytes": path.stat().st_size,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
