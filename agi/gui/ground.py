"""Select a target from the accessibility scene by role and label."""
from __future__ import annotations

from .scene import Element, Scene


def find_editable(scene: Scene, hint: str = "") -> Element | None:
    candidates = [e for e in scene.elements if e.role in ("edit", "document")
                  and e.enabled and not e.offscreen]
    if hint:
        needle = hint.lower()
        for element in candidates:
            if needle in element.name.lower() or needle in element.value.lower():
                return element
    for element in candidates:
        if element.focused:
            return element
    return candidates[0] if candidates else None


def find_button(scene: Scene, hint: str) -> Element | None:
    needle = hint.lower()
    for element in scene.elements:
        if element.role in ("button", "menuitem") and element.enabled \
                and not element.offscreen and needle in element.name.lower():
            return element
    return None
