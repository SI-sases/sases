"""Window-agnostic actions: focus, click an element, type text."""
from __future__ import annotations

import time

from harness_modules.screen_click.main import run as click
from ..remote_gui import focus, type_text
from .scene import Element


def activate(window: str) -> str:
    return focus(window)


def click_element(window: str, element: Element) -> None:
    x, y = element.center
    click({"x": x, "y": y, "confirm": True, "window_title": window})
    time.sleep(0.3)


def type_into_element(window: str, element: Element, text: str) -> None:
    click_element(window, element)
    type_text(text)
