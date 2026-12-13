"""Basic image editing primitives. No full Photoshop clone."""
from __future__ import annotations

import uuid
from pathlib import Path


def _resolve(path: str) -> str:
    p = str(path or "")
    if p.startswith("/uploads/"):
        from core.services import upload_service
        return str(Path(upload_service.UPLOAD_DIR) / Path(p).name)
    return p


def _out(suffix: str = ".png") -> str:
    Path("data/artifacts").mkdir(parents=True, exist_ok=True)
    return str(Path("data/artifacts") / ("img_" + uuid.uuid4().hex[:16] + suffix))


def run_node(node_type: str, cfg: dict) -> dict:
    from PIL import Image
    cfg = cfg or {}
    path = _resolve(str(cfg.get("path") or "").strip())
    if not path or not Path(path).is_file():
        raise ValueError("image node requires a valid config.path")
    image = Image.open(path).convert("RGBA")
    if node_type == "si.image.crop":
        x = int(cfg.get("x") or 0); y = int(cfg.get("y") or 0)
        w = int(cfg.get("width") or image.width); h = int(cfg.get("height") or image.height)
        if w <= 0 or h <= 0:
            raise ValueError("crop width/height must be positive")
        out = str(cfg.get("output") or _out(".png"))
        image.crop((x, y, x + w, y + h)).save(out)
    elif node_type == "si.image.resize":
        w = int(cfg.get("width") or 0); h = int(cfg.get("height") or 0)
        if w <= 0 and h <= 0:
            raise ValueError("resize requires width or height")
        if w <= 0:
            w = max(1, round(image.width * h / image.height))
        if h <= 0:
            h = max(1, round(image.height * w / image.width))
        out = str(cfg.get("output") or _out(".png"))
        image.resize((w, h), Image.LANCZOS).save(out)
    elif node_type == "si.image.export":
        fmt = str(cfg.get("format") or "png").lower()
        suffix = "." + ("jpg" if fmt in ("jpg", "jpeg") else fmt)
        out = str(cfg.get("output") or _out(suffix))
        if fmt in ("jpg", "jpeg"):
            image.convert("RGB").save(out, quality=int(cfg.get("quality") or 90))
        else:
            image.save(out)
    else:
        raise ValueError("unsupported image node")
    return {"input": path, "output": out, "format": str(cfg.get("format") or Path(out).suffix.lstrip(".")), "bytes": Path(out).stat().st_size, "width": Image.open(out).width, "height": Image.open(out).height}
