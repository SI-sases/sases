"""Document nodes: read/write docx, xlsx, pptx, pdf."""
from __future__ import annotations

import uuid
from pathlib import Path


def _resolve(path: str) -> str:
    p = str(path or "")
    if p.startswith("/uploads/"):
        from core.services import upload_service
        return str(Path(upload_service.UPLOAD_DIR) / Path(p).name)
    return p


def _out(suffix: str) -> str:
    Path("data/artifacts").mkdir(parents=True, exist_ok=True)
    return str(Path("data/artifacts") / ("doc_" + uuid.uuid4().hex[:16] + suffix))


def run_node(node_type: str, cfg: dict) -> dict:
    cfg = cfg or {}
    path = _resolve(str(cfg.get("path") or "").strip())
    if node_type == "si.document.read":
        if not path or not Path(path).is_file():
            raise ValueError("document.read requires a valid path")
        suffix = Path(path).suffix.lower()
        if suffix == ".pdf":
            from agi import pdf_tools
            out = pdf_tools.read({"path": path, "max_chars": cfg.get("max_chars") or 20000})
        else:
            from agi import office_tools
            out = office_tools.read({"path": path, "max_chars": cfg.get("max_chars") or 20000})
        if not out.get("ok"):
            raise ValueError(out.get("error") or "document read failed")
        return {"path": path, "format": suffix.lstrip("."), "text": out.get("text") or "", "pages": out.get("pages")}
    if node_type == "si.document.write":
        fmt = str(cfg.get("format") or "docx").lower().lstrip(".")
        suffix = "." + ("pptx" if fmt in ("ppt", "pptx") else "xlsx" if fmt in ("xls", "xlsx") else "docx")
        out_cfg = str(cfg.get("output") or "").strip()
        out = out_cfg if out_cfg and not Path(out_cfg).is_absolute() else _out(suffix)
        args = {"_approved": True, "path": out}
        if suffix == ".pptx":
            slides = cfg.get("slides") or []
            args["slides"] = [str(s.get("title") if isinstance(s, dict) else s) for s in slides]
        elif suffix == ".xlsx":
            args["rows"] = cfg.get("rows") or []
            args.update({k: cfg[k] for k in ("bold_header", "freeze", "autofilter", "widths") if k in cfg})
        else:
            args["heading"] = cfg.get("heading") or ""
            args["lines"] = cfg.get("lines") or str(cfg.get("text") or "").splitlines()
            if cfg.get("tables"): args["tables"] = cfg["tables"]
        from agi import office_tools
        res = office_tools.write(args)
        if not res.get("ok"):
            raise ValueError(res.get("error") or "document write failed")
        return {"output": out, "format": suffix.lstrip("."), "bytes": Path(out).stat().st_size}
    raise ValueError("unsupported document node")
