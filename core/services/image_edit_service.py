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


def _blend(base, top, mode: str):
    if (mode or "normal").lower() == "normal":
        out = base.copy(); out.alpha_composite(top); return out
    import numpy as np
    b = np.asarray(base.convert("RGBA")).astype(np.float32) / 255.0
    t = np.asarray(top.convert("RGBA")).astype(np.float32) / 255.0
    br, tr = b[..., :3], t[..., :3]
    mode = (mode or "normal").lower()
    if mode == "multiply":
        rgb = br * tr
    elif mode == "screen":
        rgb = 1.0 - (1.0 - br) * (1.0 - tr)
    elif mode == "overlay":
        rgb = np.where(br < 0.5, 2 * br * tr, 1 - 2 * (1 - br) * (1 - tr))
    else:
        rgb = tr
    a = np.clip(t[..., 3:4], 0, 1)
    out_rgb = br * (1 - a) + rgb * a
    out_a = np.clip(b[..., 3:4] + a * (1 - b[..., 3:4]), 0, 1)
    arr = np.concatenate([np.clip(out_rgb, 0, 1), out_a], axis=-1)
    from PIL import Image
    return Image.fromarray((arr * 255).astype("uint8"), "RGBA")


def run_node(node_type: str, cfg: dict) -> dict:
    from PIL import Image
    cfg = cfg or {}
    path = _resolve(str(cfg.get("path") or "").strip())
    if node_type not in ("si.image.composite", "si.image.layer") and (not path or not Path(path).is_file()):
        raise ValueError("image node requires a valid config.path")
    image = None if node_type == "si.image.composite" else Image.open(path).convert("RGBA")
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
    elif node_type == "si.image.adjust":
        from PIL import ImageEnhance
        image = ImageEnhance.Brightness(image).enhance(float(cfg.get("brightness", 1)))
        image = ImageEnhance.Contrast(image).enhance(float(cfg.get("contrast", 1)))
        image = ImageEnhance.Color(image).enhance(float(cfg.get("saturation", 1)))
        out = str(cfg.get("output") or _out(".png"))
        image.save(out)
    elif node_type == "si.image.mask":
        mask_path = _resolve(str(cfg.get("mask") or cfg.get("mask_path") or "").strip())
        if not mask_path or not Path(mask_path).is_file():
            raise ValueError("image.mask requires a mask file")
        mask = Image.open(mask_path).convert("L").resize(image.size)
        if cfg.get("invert"):
            from PIL import ImageOps
            mask = ImageOps.invert(mask)
        alpha = image.getchannel("A")
        from PIL import ImageChops
        image.putalpha(ImageChops.multiply(alpha, mask))
        out = str(cfg.get("output") or _out(".png"))
        image.save(out)
    elif node_type == "si.image.layer":
        out = str(cfg.get("output") or _out(".png"))
        image.save(out)
    elif node_type == "si.image.composite":
        layers = cfg.get("layers") or []
        if not isinstance(layers, list) or not layers:
            raise ValueError("image.composite requires config.layers")
        w = int(cfg.get("width") or 0); h = int(cfg.get("height") or 0)
        base = Image.new("RGBA", ((w or 1), (h or 1)), (0, 0, 0, 0))
        for layer in layers:
            if layer.get("visible") is False:
                continue
            lp = _resolve(str(layer.get("path") or ""))
            if not lp or not Path(lp).is_file():
                raise ValueError("composite layer file missing")
            im = Image.open(lp).convert("RGBA")
            if w and h and (im.width != w or im.height != h):
                im = im.resize((w, h), Image.LANCZOS)
            if layer.get("mask"):
                mp = _resolve(str(layer["mask"]))
                if Path(mp).is_file():
                    m = Image.open(mp).convert("L").resize(im.size)
                    if layer.get("invert"):
                        from PIL import ImageOps
                        m = ImageOps.invert(m)
                    from PIL import ImageChops as _IC
                    im.putalpha(_IC.multiply(im.getchannel("A"), m))
            op = max(0.0, min(1.0, float(layer.get("opacity", 1))))
            if op < 1:
                a = im.getchannel("A").point(lambda x: int(x * op))
                im.putalpha(a)
            bx = int(layer.get("x") or 0); by = int(layer.get("y") or 0)
            canvas = Image.new("RGBA", base.size, (0, 0, 0, 0)); canvas.alpha_composite(im, (bx, by))
            base = _blend(base, canvas, str(layer.get("blend") or "normal"))
        out = str(cfg.get("output") or _out(".png"))
        base.save(out)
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
