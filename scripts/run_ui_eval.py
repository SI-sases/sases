"""Headless UI checks for the historical eval set (E20-E24 skeleton)."""
import json
import os
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = os.environ.get("SASES_BASE_URL", "http://127.0.0.1:8001")
REPORT = Path(os.environ.get("SASES_UI_REPORT", r"D:\SASES-Tasks\evals\ui_report.json"))


def main():
    out = {"at": datetime.now().isoformat(), "checks": {}}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("SASES_EDGE", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"), headless=True, args=["--disable-gpu"])
        page = browser.new_page(viewport={"width": 1280, "height": 900}, service_workers="block")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(BASE + "/static/index.html", wait_until="commit", timeout=60000)
        page.wait_for_timeout(2500)
        out["checks"]["page_loaded"] = page.locator("#app, #messages-list").count() > 0
        out["checks"]["capability_modal_exists"] = page.locator("#cap-modal").count() > 0
        out["checks"]["subtask_chip_exists"] = page.locator("#subtask-chip").count() > 0
        out["checks"]["subtask_cards_exists"] = page.locator("#subtask-cards").count() > 0
        before = page.url
        page.evaluate("window.openCapabilitySettings && window.openCapabilitySettings()")
        page.wait_for_timeout(800)
        out["checks"]["capability_modal_opens"] = page.locator("#cap-modal").is_visible() if page.locator("#cap-modal").count() else False
        out["checks"]["url_unchanged"] = page.url == before
        out["checks"]["no_pageerror"] = not errors
        out["errors"] = errors[:5]
        browser.close()
    out["passed"] = all(v for k, v in out["checks"].items())
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
