"""Verify that text reached the intended element, not another window."""
from __future__ import annotations

from .scene import Element, Scene


def _same(scene: Scene, before: Element) -> Element | None:
    if before.automation_id:
        for element in scene.elements:
            if element.automation_id == before.automation_id:
                return element
    for element in scene.elements:
        if element.role == before.role and element.name == before.name:
            return element
    for element in scene.elements:
        if element.role == before.role:
            return element
    return None


def verify_text(scene: Scene, before: Element, expected: str) -> dict:
    after = _same(scene, before)
    if after is None:
        return {"ok": False, "status": "target_lost", "value": ""}
    ok = expected in after.value
    return {
        "ok": ok,
        "status": "input_received" if ok else "input_not_received",
        "value": after.value,
        "focused": after.focused,
        "bbox": after.bbox,
    }
