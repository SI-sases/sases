"""Minimal SASES UI smoke: no page errors and key subpages open."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from jose import jwt
from playwright.async_api import async_playwright

from core.auth_service import SECRET_KEY

BASE = "http://127.0.0.1:8001/static/index.html"
OUT = Path("D:/SASES-Tasks/ui-smoke.png")


async def main() -> int:
    token = jwt.encode({"sub": "3"}, SECRET_KEY, algorithm="HS256")
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="msedge", headless=True)
        page = await browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.add_init_script(
            "localStorage.setItem('sases_token', %r);" % token
        )
        await page.goto(BASE, wait_until="networkidle", timeout=30000)
        await page.wait_for_timeout(2000)
        checks = []
        await page.evaluate("window.openSettings()")
        await page.wait_for_timeout(400)
        checks.append(("settings", await page.locator("#subpage-title").inner_text()))
        await page.evaluate("window.openSchedule()")
        await page.wait_for_timeout(800)
        targets = await page.eval_on_selector_all("#sched-target option", "els => els.map(e => e.value)")
        checks.append(("schedule_targets", targets))
        await page.evaluate("window.openWallet()")
        await page.wait_for_timeout(700)
        checks.append(("wallet", await page.locator("#subpage-title").inner_text()))
        await page.screenshot(path=str(OUT), full_page=True)
        await browser.close()
    print({"checks": checks, "errors": errors, "screenshot": str(OUT)})
    ok = not errors and checks[0][1] == "设置" and checks[1][1] == ["sases_web", "conversation"]
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
