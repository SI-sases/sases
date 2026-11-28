"""Unified read-only document reader."""
from __future__ import annotations

from pathlib import Path

from . import image_tools, ocr_tools, office_tools, pdf_tools


def read(args: dict) -> dict:
    if str(args.get("scope") or "server").lower() == "local":
        from . import local_bridge
        return local_bridge.run_readonly("document.read",
                                         {k: v for k, v in args.items() if k != "scope"})
    path = Path(str(args.get("path") or ""))
    mode = str(args.get("mode") or "auto").lower()
    suffix = path.suffix.lower()
    if suffix in {".docx", ".xlsx", ".pptx"}:
        return office_tools.read(args)
    if suffix == ".pdf":
        return ocr_tools.pdf(args) if mode == "ocr" else pdf_tools.read(args)
    if suffix in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}:
        return ocr_tools.image(args) if mode == "ocr" else image_tools.read(args)
    if mode == "ocr":
        return {"ok": False, "error": "OCR is only supported for images/PDF"}
    return {"ok": False, "error": "unsupported document format"}
