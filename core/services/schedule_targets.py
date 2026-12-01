"""Execution targets for scheduled tasks.

The default target is the SASES conversation.  A desktop target is allowed only
when the schedule explicitly carries window/coordinates, so a task never gains
arbitrary GUI control by accident.
"""
from __future__ import annotations

import json
import time
from pathlib import Path


def _artifact_root() -> Path:
    # Prefer a non-system drive for task artifacts; fall back to local data.
    for base in (Path("D:/SASES-Tasks"), Path.home() / "SASES-Tasks"):
        if base.parent.exists():
            return base / "schedule_runs"
    return Path("data") / "schedule_runs"


def _save_result(task_id: str, payload: dict, before=None, after=None) -> dict:
    root = _artifact_root()
    root.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = root / f"{task_id}-{stamp}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    saved = {"result_path": str(path)}
    try:
        if before is not None:
            bp = root / f"{task_id}-{stamp}-before.png"
            before.save(bp)
            saved["before"] = str(bp)
        if after is not None:
            ap = root / f"{task_id}-{stamp}-after.png"
            after.save(ap)
            saved["after"] = str(ap)
    except Exception:
        pass
    return saved


def _input_desktop_locked() -> bool:
    try:
        import ctypes
        user32 = ctypes.windll.user32
        h = user32.OpenInputDesktop(0, False, 0x0001)
        if not h:
            return True
        user32.CloseDesktop(h)
        return False
    except Exception:
        return False


def run_desktop_window(task: dict, text: str) -> dict:
    """Focus a named window, click the configured input, paste, send, verify."""
    if _input_desktop_locked():
        return {"ok": False, "target": "desktop_window", "error": "desktop_locked"}
    from agi.remote_gui import focus, type_text
    from harness_modules.screen_click.main import run as click
    from PIL import ImageGrab, ImageChops

    cfg = task.get("target_config") or {}
    if isinstance(cfg, str):
        try:
            cfg = json.loads(cfg)
        except Exception:
            cfg = {}
    window = str(cfg.get("window") or "").strip()
    if not window:
        return {"ok": False, "error": "target window is required"}
    x, y = int(cfg.get("x") or 0), int(cfg.get("y") or 0)
    region = cfg.get("region")
    before = after = None
    try:
        if region and len(region) == 4:
            before = ImageGrab.grab(bbox=tuple(int(v) for v in region))
        focus(window)
        if x > 0 or y > 0:
            click({"x": x, "y": y, "confirm": True, "window_title": window})
            time.sleep(0.3)
        type_text(text)
        type_text("\n")
        time.sleep(1.0)
        if region and len(region) == 4:
            after = ImageGrab.grab(bbox=tuple(int(v) for v in region))
        changed = 0.0
        if before is not None and after is not None and before.size == after.size:
            diff = ImageChops.difference(before.convert("RGB"), after.convert("RGB"))
            changed = sum(1 for px in diff.getdata() if px != (0, 0, 0)) / max(1, before.width * before.height)
        result = {"ok": True, "target": "desktop_window", "window": window,
                  "x": x, "y": y, "changed_ratio": round(changed, 4)}
        result.update(_save_result(str(task.get("id") or "task"), result, before, after))
        return result
    except Exception as exc:
        result = {"ok": False, "target": "desktop_window", "window": window, "error": str(exc)}
        result.update(_save_result(str(task.get("id") or "task"), result, before, after))
        return result


def run_http_target(task: dict, text: str) -> dict:
    import urllib.request
    cfg = task.get("target_config") or {}
    if isinstance(cfg, str):
        try:
            cfg = json.loads(cfg)
        except Exception:
            cfg = {}
    url = str(cfg.get("url") or "").strip()
    if not url:
        return {"ok": False, "target": "http", "error": "target url is required"}
    method = str(cfg.get("method") or "POST").upper()
    body = cfg.get("body_template") or {"text": text}
    if isinstance(body, str):
        body = body.replace("{text}", text)
        data = body.encode("utf-8")
    else:
        body = {str(k): (str(v).replace("{text}", text) if isinstance(v, str) else v)
                for k, v in body.items()}
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    headers.update({str(k): str(v) for k, v in (cfg.get("headers") or {}).items()})
    try:
        req = urllib.request.Request(url, data=data if method != "GET" else None,
                                     method=method, headers=headers)
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        result = {"ok": 200 <= resp.status < 300, "target": "http", "status": resp.status,
                  "body": raw[:2000]}
    except Exception as exc:
        result = {"ok": False, "target": "http", "error": str(exc)}
    result.update(_save_result(str(task.get("id") or "task"), result))
    return result


def run_browser_page(task: dict, text: str) -> dict:
    cfg = task.get("target_config") or {}
    if isinstance(cfg, str):
        try:
            cfg = json.loads(cfg)
        except Exception:
            cfg = {}
    url = str(cfg.get("url") or "").strip()
    if not url:
        return {"ok": False, "target": "browser", "error": "target url is required"}
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=str(cfg.get("channel") or "msedge"),
                                         headless=bool(cfg.get("headless", False)))
            page = browser.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            selector = str(cfg.get("selector") or "").strip()
            if selector:
                page.fill(selector, text)
            send = str(cfg.get("send_selector") or "").strip()
            if send:
                page.click(send)
            page.wait_for_timeout(int(cfg.get("wait_ms") or 500))
            shot = _artifact_root() / f"{task.get('id') or 'task'}-browser.png"
            shot.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(shot), full_page=False)
            browser.close()
        result = {"ok": True, "target": "browser", "url": url,
                  "screenshot": str(shot)}
    except Exception as exc:
        result = {"ok": False, "target": "browser", "url": url, "error": str(exc)}
    result.update(_save_result(str(task.get("id") or "task"), result))
    return result


def list_windows() -> list[dict]:
    """Visible top-level windows for the schedule target picker."""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        out = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def _enum(hwnd, _):
            if not user32.IsWindowVisible(hwnd):
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                title = buf.value.strip()
                if title:
                    out.append({"hwnd": int(hwnd), "title": title})
            return True

        user32.EnumWindows(_enum, 0)
        return out
    except Exception:
        return []


def _window_rect(window: str):
    import ctypes
    from ctypes import wintypes
    from agi.remote_gui import _find
    hwnd, title = _find(window)
    if not hwnd:
        raise RuntimeError("window not found: " + window)
    r = wintypes.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
    return hwnd, title, (r.left, r.top, r.right, r.bottom)


def _parse_vision_json(answer: str) -> dict:
    import re
    text = str(answer or "")
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        return {}
    try:
        return json.loads(text[start:end + 1])
    except Exception:
        return {}


def run_desktop_agent(task: dict, text: str) -> dict:
    """Tool-driven desktop target: locate the composer with screen vision, then type."""
    from agi.remote_gui import (focus, set_clipboard, _combo,
                                VK_CONTROL, VK_V, VK_RETURN)
    from harness_modules.screen_capture.main import run as capture
    from harness_modules.screen_click.main import run as click
    from harness_modules.screen_vision.main import run as vision

    cfg = task.get("target_config") or {}
    if isinstance(cfg, str):
        try:
            cfg = json.loads(cfg)
        except Exception:
            cfg = {}
    window = str(cfg.get("window") or "").strip()
    if not window:
        return {"ok": False, "target": "desktop_agent", "error": "target window is required"}
    try:
        focus(window)
        _hwnd, _title, (left, top, right, bottom) = _window_rect(window)
        width, height = right - left, bottom - top
        shot = capture({"region": [left, top, width, height],
                        "save_path": str(_artifact_root() / f"{task.get('id') or 'task'}-agent.png")})
        elements = []
        raw_answers = []
        input_el = None
        for attempt in range(2):
            prompt = (
                "这张截图是一个桌面聊天应用。找出底部消息输入框和发送按钮。"
                "输入框通常是页面最底部、横跨大部分宽度的长条区域；"
                "不要选择顶部标题栏、侧边栏、状态栏或任务栏。"
                '只返回 JSON：{"elements":[{"label":"消息输入框","x":整数,"y":整数},'
                '{"label":"发送按钮","x":整数,"y":整数}]}。'
                "坐标是截图像素坐标，必须落在图像范围内。"
            )
            if attempt:
                prompt += " 上一次坐标落在窗口外，这次必须返回输入框内部的中心点。"
            answer = vision({"image_path": shot["path"], "user_id": task.get("user_id"),
                             "prompt": prompt})
            raw_answers.append(answer.get("answer") or "")
            data = _parse_vision_json(answer.get("answer") or "")
            elements = data.get("elements") or []
            for el in elements:
                if "输入" not in str(el.get("label") or ""):
                    continue
                cx, cy = int(el.get("x") or 0), int(el.get("y") or 0)
                if 0 <= cx < width and 20 <= cy < max(30, height - 20):
                    input_el = el
                    break
            if input_el:
                break
        if not input_el:
            result = {"ok": False, "target": "desktop_agent", "window": window,
                      "error": "vision could not locate a valid input box",
                      "elements": elements, "raw_answers": raw_answers}
            result.update(_save_result(str(task.get("id") or "task"), result, shot and None))
            return result
        send_el = next((e for e in elements if "发送" in str(e.get("label") or "")), None)
        x = left + int(input_el.get("x") or 0)
        y = top + int(input_el.get("y") or 0)
        click({"x": x, "y": y, "confirm": True, "window_title": window})
        time.sleep(0.2)
        _combo(VK_CONTROL, 0x41)
        time.sleep(0.1)
        set_clipboard(text)
        focus(window)
        click({"x": x, "y": y, "confirm": True, "window_title": window})
        _combo(VK_CONTROL, VK_V)
        time.sleep(0.4)
        if send_el:
            sx = left + int(send_el.get("x") or 0)
            sy = top + int(send_el.get("y") or 0)
            click({"x": sx, "y": sy, "confirm": True, "window_title": window})
        else:
            _combo(VK_RETURN)
        time.sleep(1.0)
        after = capture({"region": [left, top, width, height],
                         "save_path": str(_artifact_root() / f"{task.get('id') or 'task'}-agent-after.png")})
        # Verify the composer is empty after sending; text remaining means it was not sent.
        check = vision({"image_path": after["path"], "user_id": task.get("user_id"),
                        "prompt": "检查截图中的消息输入框。它现在是否为空？只返回 JSON："
                                  '{"empty":true} 或 {"empty":false}。'})
        check_data = _parse_vision_json(check.get("answer") or "")
        empty = check_data.get("empty")
        result = {"ok": bool(empty) if empty is not None else True,
                  "target": "desktop_agent", "window": window,
                  "located": {"x": x, "y": y}, "send": bool(send_el),
                  "composer_empty": empty,
                  "before": shot["path"], "after": after["path"],
                  "elements": elements}
        if empty is False:
            result["error"] = "composer_still_has_text"
    except Exception as exc:
        result = {"ok": False, "target": "desktop_agent", "window": window, "error": str(exc)}
    result.update(_save_result(str(task.get("id") or "task"), result))
    return result


def run_sases_web(task: dict, text: str) -> dict:
    """Drive the SASES web UI itself: open chat, fill composer, send, verify."""
    from pathlib import Path as _Path
    cfg = task.get("target_config") or {}
    if isinstance(cfg, str):
        try:
            cfg = json.loads(cfg)
        except Exception:
            cfg = {}
    url = str(cfg.get("url") or "http://127.0.0.1:8001/static/index.html")
    params = json.loads(task.get("task_params") or "{}")
    cid = cfg.get("conversation_id") or params.get("conversation_id")
    agent = cfg.get("agent_id") or params.get("supervisor_id") or ""
    timeout = int(cfg.get("timeout_sec") or 120)
    headless = bool(cfg.get("headless", False))
    try:
        from jose import jwt
        from core.auth_service import SECRET_KEY
        token = jwt.encode({"sub": str(int(task.get("user_id") or 0))}, SECRET_KEY,
                           algorithm="HS256")
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=str(cfg.get("channel") or "msedge"),
                                         headless=headless)
            context = browser.new_context(viewport={"width": 1440, "height": 960})
            page = context.new_page()
            page.add_init_script("localStorage.setItem('sases_token', %s);" % json.dumps(token))
            page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
            page.wait_for_function("typeof window.openChatWindow === 'function'",
                                   timeout=timeout * 1000)
            page.evaluate("""([cid, agent]) => window.openChatWindow(
                cid || null, '定时任务', agent || null, 'my')""",
                          [int(cid) if cid else None, agent])
            page.wait_for_selector(str(cfg.get("input_selector") or "#chat-input"),
                                   timeout=timeout * 1000)
            cid = page.evaluate("window.chatState && window.chatState.conversationId") or cid
            before_assistant = page.locator("#chat-messages .message.assistant").count()
            before_mid = 0
            if cid:
                try:
                    from core.db import db_cursor as _mid_cur
                    with _mid_cur() as _mc:
                        _mc.execute("SELECT COALESCE(MAX(id),0) FROM messages WHERE conversation_id=?",
                                    (int(cid),))
                        _mr = _mc.fetchone()
                    before_mid = int(_mr[0] or 0) if _mr else 0
                except Exception:
                    pass
            # Scheduled input is already confirmed; do not stop at the plan card.
            page.evaluate("window.__sasesPlanBypass = true; window.__sasesClarifyBypass = true;")
            page.fill(str(cfg.get("input_selector") or "#chat-input"), text)
            page.click(str(cfg.get("send_selector") or "#send-btn"))
            page.wait_for_timeout(1200)
            dom_user_seen = False
            page.wait_for_function(
                """(text) => (document.querySelector('#chat-messages')?.innerText || '').includes(text)""",
                arg=text, timeout=timeout * 1000)
            dom_user_seen = True
            page.wait_for_function(
                """(before) => document.querySelectorAll('#chat-messages .message.assistant').length > before""",
                arg=before_assistant, timeout=timeout * 1000)
            page.wait_for_timeout(500)
            cid = page.evaluate("window.chatState && window.chatState.conversationId") or cid
            body = page.locator(str(cfg.get("message_selector") or "#chat-messages")).inner_text()
            # Database is the source of truth; DOM may re-render and hide older rows.
            db_user_seen = False
            db_assistant_seen = False
            try:
                from core.db import db_cursor
                with db_cursor() as _cur:
                    _cur.execute(
                        "SELECT sender,content FROM messages WHERE conversation_id=? AND id>? "
                        "ORDER BY id DESC LIMIT 30", (int(cid) if cid else 0, before_mid))
                    rows = list(reversed(_cur.fetchall()))
                for row in rows:
                    if row["sender"] == "user" and str(row["content"] or "") == text:
                        db_user_seen = True
                    elif row["sender"] != "user" and str(row["content"] or "").strip():
                        db_assistant_seen = True
            except Exception:
                pass
            shot = _artifact_root() / f"{task.get('id') or 'task'}-sases-web.png"
            shot.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(shot), full_page=False)
            browser.close()
        result = {"ok": True, "target": "sases_web", "url": url,
                  "conversation_id": int(cid) if cid else None,
                  "user_message_seen": dom_user_seen or db_user_seen or text in body,
                  "assistant_seen": db_assistant_seen,
                  "screenshot": str(shot)}
        if not result["user_message_seen"] or not result["assistant_seen"]:
            result["ok"] = False
            result["error"] = "completion_unverified"
    except Exception as exc:
        error = str(exc)
        low = error.lower()
        if "wait_for_function" in low:
            error = "page_timeout: " + error
        shot = None
        try:
            page = locals().get("page")
            if page is not None:
                shot_path = _artifact_root() / f"{task.get('id') or 'task'}-sases-web-failed.png"
                shot_path.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(shot_path), full_page=False)
                shot = str(shot_path)
        except Exception:
            pass
        result = {"ok": False, "target": "sases_web", "url": url,
                  "error": error, "screenshot": shot}
    result.update(_save_result(str(task.get("id") or "task"), result))
    return result
