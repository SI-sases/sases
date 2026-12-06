# core/services/scheduled_task_service.py
import asyncio
import json
import uuid
from datetime import datetime, timedelta
from ..db import db_cursor
from . import license_service


def _credit_service():
    from . import credit_service as mod
    return mod

def create_task(user_id, name, cron_expr, task_template, conversation_id, supervisor_id,
                timezone='Asia/Shanghai', capsule_snapshot=None, one_time_at=None,
                target_type='conversation', target_config=None, rrule=None):
    task_id = 'sched_' + uuid.uuid4().hex[:16]
    now = datetime.now().isoformat()
    if one_time_at:
        cron_expr = 'once|' + str(one_time_at)
        next_run = str(one_time_at)
    elif rrule:
        cron_expr = 'RRULE:' + str(rrule)
        next_run = _compute_next_run(cron_expr, timezone)
    else:
        next_run = _compute_next_run(cron_expr, timezone)
    params = json.dumps({
        'conversation_id': conversation_id,
        'supervisor_id': supervisor_id,
        'capsule_snapshot': capsule_snapshot or {},
    })
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO scheduled_tasks (id, user_id, name, cron_expr, timezone, task_template, task_params, enabled, missed_policy, failure_count, next_run_at, created_at, updated_at, target_type, target_config) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 'catch_up', 0, ?, ?, ?, ?, ?)",
            (task_id, user_id, name, cron_expr, timezone, task_template, params, next_run, now, now,
             target_type or 'conversation', json.dumps(target_config or {}, ensure_ascii=False))
        )
    return task_id


def list_tasks(user_id):
    with db_cursor() as cur:
        cur.execute(
            "SELECT t.*, "
            "(SELECT status FROM scheduled_task_runs r WHERE r.task_id=t.id ORDER BY r.id DESC LIMIT 1) AS last_run_status, "
            "(SELECT finished_at FROM scheduled_task_runs r WHERE r.task_id=t.id ORDER BY r.id DESC LIMIT 1) AS last_run_at "
            "FROM scheduled_tasks t WHERE t.user_id=? "
            "ORDER BY t.enabled DESC, t.next_run_at ASC, t.created_at DESC", (user_id,))
        tasks = [dict(r) for r in cur.fetchall()]
        now_iso = datetime.now().isoformat()
        queue_pos = 0
        for task in tasks:
            if task.get("enabled") and task.get("next_run_at") and str(task["next_run_at"]) <= now_iso:
                queue_pos += 1
                task["queue_position"] = queue_pos
            task["queued"] = bool(
                task.get("enabled") and task.get("next_run_at")
                and str(task["next_run_at"]) <= now_iso
                and task.get("last_run_status") != "running")
            if task["queued"]:
                task["status"] = "queued"
            elif str(task.get("last_run_status") or "") == "running":
                task["status"] = "running"
            elif task.get("last_run_status") in ("ok", "failed"):
                task["status"] = task["last_run_status"]
            elif not task.get("enabled"):
                task["status"] = "paused"
            else:
                task["status"] = "queued"
        return tasks


def get_task(task_id, user_id=None):
    with db_cursor() as cur:
        if user_id:
            cur.execute("SELECT * FROM scheduled_tasks WHERE id=? AND user_id=?", (task_id, user_id))
        else:
            cur.execute("SELECT * FROM scheduled_tasks WHERE id=?", (task_id,))
        r = cur.fetchone()
        return dict(r) if r else None


def update_task(task_id, user_id, **fields):
    allowed = {}
    for key in ("name", "task_template", "cron_expr", "target_type", "target_config"):
        if key in fields and fields[key] is not None:
            allowed[key] = fields[key]
    if "target_config" in allowed and not isinstance(allowed["target_config"], str):
        allowed["target_config"] = json.dumps(allowed["target_config"], ensure_ascii=False)
    if not allowed:
        return False
    if "cron_expr" in allowed:
        allowed["next_run_at"] = _compute_next_run(allowed["cron_expr"])
    allowed["updated_at"] = datetime.now().isoformat()
    sets = ", ".join(k + "=?" for k in allowed)
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE scheduled_tasks SET " + sets + " WHERE id=? AND user_id=?",
                    [*allowed.values(), task_id, user_id])
        return cur.rowcount > 0


def delete_task(task_id, user_id):
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM scheduled_tasks WHERE id=? AND user_id=?", (task_id, user_id))
        return cur.rowcount > 0


def toggle_task(task_id, user_id, enabled):
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE scheduled_tasks SET enabled=?, updated_at=? WHERE id=? AND user_id=?",
                    (1 if enabled else 0, datetime.now().isoformat(), task_id, user_id))
        return cur.rowcount > 0


def pause_task(task_id, reason):
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE scheduled_tasks SET enabled=0, paused_reason=?, updated_at=? WHERE id=?",
                    (reason, datetime.now().isoformat(), task_id))


def _start_run(task):
    try:
        with db_cursor(commit=True) as cur:
            cur.execute(
                "INSERT INTO scheduled_task_runs(task_id,user_id,status,created_at) VALUES(?,?,?,?)",
                (str(task.get('id') or ''), int(task.get('user_id') or 0), 'running',
                 datetime.now().isoformat()))
            return int(cur.lastrowid)
    except Exception as exc:
        # Unique partial index on running rows is the real concurrency guard.
        if "UNIQUE" in str(exc).upper() or "unique" in str(exc):
            return None
        raise


TASK_STATES = ("queued", "running", "ok", "failed", "paused", "cancelled")


def classify_failure(error: str) -> str:
    text = str(error or "").lower()
    if not text:
        return ""
    if "insufficient_credits" in text:
        return "insufficient_credits"
    if "already_running" in text:
        return "already_running"
    if "completion_unverified" in text:
        return "completion_unverified"
    if "selector" in text or "not found" in text:
        return "selector_error"
    if "login" in text or "unauthorized" in text or "401" in text:
        return "login_required"
    if "timeout" in text or "timed out" in text or "net::err" in text or "page.goto" in text:
        return "page_timeout"
    if "assistant" in text:
        return "assistant_timeout"
    return "internal_error"


def canonical_run_status(status: str) -> str:
    return {
        "ok": "ok", "completed": "ok", "success": "ok",
        "running": "running", "running_resumed": "running",
        "failed": "failed", "error": "failed",
        "paused": "paused", "cancelled": "cancelled",
    }.get(str(status or "").lower(), "failed")


def _target_evidence(result: dict) -> dict:
    target = result.get("target_result") or {}
    return {
        "screenshot": target.get("screenshot") or "",
        "result_path": target.get("result_path") or "",
        "conversation_id": target.get("conversation_id") or result.get("conversation_id"),
        "user_message_seen": bool(target.get("user_message_seen")),
        "assistant_seen": bool(target.get("assistant_seen")),
    }


def _finish_run(run_id, status, result=None, error=''):
    with db_cursor(commit=True) as cur:
        cur.execute(
            "UPDATE scheduled_task_runs SET status=?,error=?,result_json=?,finished_at=? WHERE id=?",
            (status, str(error or '')[:2000],
             json.dumps(result or {}, ensure_ascii=False, default=str),
             datetime.now().isoformat(), int(run_id)))


def list_runs(task_id, user_id=None, limit=20):
    with db_cursor() as cur:
        if user_id:
            cur.execute("SELECT * FROM scheduled_task_runs WHERE task_id=? AND user_id=? "
                        "ORDER BY id DESC LIMIT ?", (task_id, user_id, int(limit)))
        else:
            cur.execute("SELECT * FROM scheduled_task_runs WHERE task_id=? "
                        "ORDER BY id DESC LIMIT ?", (task_id, int(limit)))
        runs = [dict(r) for r in cur.fetchall()]
        for run in runs:
            run["status"] = canonical_run_status(run.get("status"))
            try:
                data = json.loads(run.get("result_json") or "{}")
                run["failure_type"] = data.get("failure_type") or classify_failure(run.get("error"))
                run["evidence"] = data.get("evidence") or _target_evidence(data)
            except Exception:
                run["failure_type"] = classify_failure(run.get("error"))
                run["evidence"] = {}
        return runs


def _finish_target(task_id, task, result):
    now = datetime.now().isoformat()
    once = str(task.get("cron_expr") or "").startswith("once|")
    with db_cursor(commit=True) as cur:
        cur.execute(
            "UPDATE scheduled_tasks SET last_run_at=?, failure_count=?, updated_at=?, "
            "enabled=CASE WHEN ? THEN 0 ELSE enabled END, "
            "next_run_at=CASE WHEN ? THEN NULL ELSE next_run_at END WHERE id=?",
            (now, 0 if result.get("ok") else int(task.get("failure_count") or 0) + 1,
             now, 1 if once else 0, 1 if once else 0, task_id))


async def _execute_task_core(task):
    user_id = task['user_id']
    task_id = task['id']

    # 闸门 1：CDK
    try:
        lic_ok, lic_reason = license_service.verify_license_json()
        if not lic_ok:
            pause_task(task_id, 'license_expired:' + str(lic_reason))
            return {'ok': False, 'error': 'license_expired'}
    except Exception as e:
        pause_task(task_id, 'license_check_error')
        return {'ok': False, 'error': 'license_check_error: ' + str(e)}

    # 闸门 2：积分
    try:
        balance = _credit_service().get_balance(user_id)
        if balance < 5:
            pause_task(task_id, 'insufficient_credits')
            return {'ok': False, 'error': 'insufficient_credits'}
    except Exception as e:
        return {'ok': False, 'error': 'credit_check_error: ' + str(e)}

    _target = str(task.get('target_type') or 'conversation')
    if _target == 'agent_goal':
        from . import schedule_agent
        result = await schedule_agent.run_agent_goal(task, str(task.get('task_template') or ''))
        _finish_target(task_id, task, result)
        return {"ok": bool(result.get("ok")), "run_id": result.get("run_id"),
                "target_result": result}
    if _target in ('desktop_window', 'desktop_agent', 'http', 'browser_page', 'sases_web'):
        from . import schedule_targets
        _runner = {'desktop_window': schedule_targets.run_desktop_window,
                   'desktop_agent': schedule_targets.run_desktop_agent,
                   'http': schedule_targets.run_http_target,
                   'browser_page': schedule_targets.run_browser_page,
                   'sases_web': schedule_targets.run_sases_web}[_target]
        result = await asyncio.to_thread(_runner, task, str(task.get('task_template') or ''))
        _finish_target(task_id, task, result)
        _target_error = (result.get("error") or (result.get("target_result") or {}).get("error") or "")
        return {"ok": bool(result.get("ok")), "run_id": None,
                "failure_type": "" if result.get("ok") else classify_failure(_target_error),
                "error": _target_error, "evidence": _target_evidence(result),
                "target_result": result}

    params = json.loads(task.get('task_params') or '{}')
    cid = params.get('conversation_id')
    sid = params.get('supervisor_id')
    if not cid or not sid:
        pause_task(task_id, 'missing_params')
        return {'ok': False, 'error': 'missing_params'}

    goal = '#4[' + str(task_id) + ']: ' + task['task_template']

    # P3-4: 同一 scheduled task 已有 queued/running run 时不再重复创建
    try:
        with db_cursor() as _cur:
            _cur.execute(
                "SELECT id FROM supervisor_runs WHERE user_id=? AND goal=? "
                "AND status IN ('queued','running','paused','awaiting_approval') "
                "ORDER BY id DESC LIMIT 1", (user_id, goal))
            _active = _cur.fetchone()
        if _active:
            return {'ok': False, 'error': 'already_running', 'run_id': int(_active['id'])}
    except Exception:
        pass

    try:
        from .supervisor.runs import create_run
        from . import run_service

        run_id = create_run(
            user_id=user_id,
            conversation_id=cid,
            supervisor_id=sid,
            goal=goal,
        )

        gw = await run_service.run_once(
            user_id, cid, goal, source="schedule", supervisor_id=sid,
            max_steps=8, run_id=run_id,
        )
        if gw.get("status") != "completed":
            with db_cursor(commit=True) as cur:
                cur.execute("UPDATE scheduled_tasks SET failure_count=failure_count+1, "
                            "next_run_at=?, updated_at=? WHERE id=?",
                            (_backoff_next(task.get('failure_count') or 0), datetime.now().isoformat(), task_id))
            return {'ok': False, 'error': 'loop_failed: ' + str(gw.get('status') or '') + ' ' + str(gw.get('error') or '')}

        next_run = _compute_next_run(task['cron_expr'], task.get('timezone') or 'Asia/Shanghai')
        now = datetime.now().isoformat()
        if str(task.get('cron_expr') or '').startswith('once|'):
            next_run = None
        with db_cursor(commit=True) as cur:
            cur.execute("UPDATE scheduled_tasks SET last_run_at=?, next_run_at=?, failure_count=0, "
                        "enabled=CASE WHEN ? THEN 0 ELSE enabled END, updated_at=? WHERE id=?",
                        (now, next_run, 1 if str(task.get('cron_expr') or '').startswith('once|') else 0,
                         now, task_id))
        return {'ok': True, 'run_id': run_id}
    except Exception as e:
        with db_cursor(commit=True) as cur:
            cur.execute("UPDATE scheduled_tasks SET failure_count=failure_count+1, "
                        "next_run_at=?, updated_at=? WHERE id=?",
                        (_backoff_next(task.get('failure_count') or 0), datetime.now().isoformat(), task_id))
        # 连续失败 3 次自动暂停
        with db_cursor() as cur:
            cur.execute("SELECT failure_count FROM scheduled_tasks WHERE id=?", (task_id,))
            r = cur.fetchone()
            if r and r['failure_count'] >= 3:
                pause_task(task_id, 'consecutive_failures')
        return {'ok': False, 'error': str(e)}


def _backoff_next(failure_count):
    try:
        n = max(0, int(failure_count or 0))
    except Exception:
        n = 0
    seconds = min(3600, 60 * (2 ** min(n, 5)))
    return (datetime.now() + timedelta(seconds=seconds)).isoformat()


def _local_iso(value):
    try:
        if value.tzinfo is not None:
            return value.astimezone().replace(tzinfo=None).isoformat()
    except Exception:
        pass
    return value.isoformat()


def _compute_next_run(cron_expr, timezone='Asia/Shanghai'):
    text = str(cron_expr or "")
    if text.startswith("once|"):
        return text.split("|", 1)[1]
    if text.startswith("RRULE:"):
        from dateutil.rrule import rrulestr
        rule = rrulestr(text.split(":", 1)[1].strip(), dtstart=datetime.now())
        nxt = rule.after(datetime.now(), inc=True)
        if nxt is None:
            raise ValueError("RRULE has no next occurrence")
        return _local_iso(nxt)
    parts = text.split()
    try:
        from zoneinfo import ZoneInfo
        now = datetime.now(ZoneInfo(timezone or 'Asia/Shanghai'))
    except Exception:
        now = datetime.now()
    try:
        if len(parts) >= 5 and parts[1].startswith('*/') and parts[1][2:].isdigit():
            step = max(1, int(parts[1][2:]))
            minute = int(parts[0])
            nxt = now.replace(minute=minute, second=0, microsecond=0)
            while nxt <= now:
                nxt += timedelta(hours=step)
            return _local_iso(nxt)
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            minute = int(parts[0])
            hour = int(parts[1])
            nxt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if len(parts) >= 5 and parts[4].isdigit():
                target = int(parts[4])  # 0=Monday
                days_ahead = (target - now.weekday()) % 7
                nxt = nxt + timedelta(days=days_ahead)
            if nxt <= now:
                nxt += timedelta(days=7 if (len(parts) >= 5 and parts[4].isdigit()) else 1)
            return _local_iso(nxt)
    except Exception as e:
        print('[scheduled] _compute_next_run 失败: ' + str(e))
    return _local_iso(now + timedelta(days=1))

async def _notify_failure(task, result):
    try:
        from ..api_routes.ws_routes import broadcast_to_user
        user_id = int(task.get('user_id') or 0)
        params = json.loads(task.get('task_params') or '{}')
        cid = params.get('conversation_id')
        error = str((result or {}).get('error') or 'scheduled task failed')
        text = '⚠️ 定时任务失败：' + str(task.get('name') or task.get('id') or '') + '\n' + error[:500]
        # Loop breaker: two identical failures pause the task instead of retrying forever.
        try:
            with db_cursor() as _lc:
                _lc.execute(
                    "SELECT error FROM scheduled_task_runs WHERE task_id=? AND status='failed' "
                    "ORDER BY id DESC LIMIT 2", (str(task.get("id") or ""),))
                _last_errors = [str(r["error"] or "") for r in _lc.fetchall()]
            if len(_last_errors) >= 2 and _last_errors[0] == _last_errors[1] and _last_errors[0]:
                pause_task(str(task.get("id") or ""), "repeated_failure")
                text += "\n已自动暂停：连续两次相同失败，停止重试。"
        except Exception as _loop_exc:
            print("[sched] loop guard failed: " + str(_loop_exc))
        if cid:
            from ..db import db_cursor as _dbc
            with _dbc(commit=True) as cur:
                cur.execute("INSERT INTO messages(conversation_id,sender,content) VALUES(?, 'assistant', ?)",
                            (int(cid), text))
            await broadcast_to_user(user_id, {"type": "sases_new_message", "conversation_id": int(cid),
                                               "sender": "assistant", "content": text})
        else:
            await broadcast_to_user(user_id, {"type": "sases_schedule_failed",
                                               "task_id": str(task.get('id') or ''), "message": text})
        # Sub-AGI -> main AGI feedback path (existing /feedback/report endpoint).
        # Always make the first failure visible to the main AGI; escalation is deduped by correlation.
        try:
            with db_cursor() as _fc:
                _fc.execute("SELECT failure_count FROM scheduled_tasks WHERE id=?",
                            (str(task.get("id") or ""),))
                _frow = _fc.fetchone()
            _fails = int(_frow["failure_count"] or 0) if _frow else 0
        except Exception:
            _fails = 1
        print("[sched] reporting failure to main AGI (count=" + str(_fails) + ")")
        try:
            import os
            from pathlib import Path
            from agi.client_agent import report
            server = os.environ.get("SASES_AGI_URL", "http://127.0.0.1:8099").rstrip("/")
            token = os.environ.get("SASES_AGI_TOKEN", "").strip()
            if not token:
                token = Path("data/agi.fleet.token").read_text(encoding="utf-8").strip()
            if token:
                report(server, token, text[:500], severity="high",
                       correlation_id="schedule:" + str(task.get("id") or ""))
        except Exception as _rep_exc:
            print("[sched] main AGI feedback failed: " + str(_rep_exc))
    except Exception as exc:
        print('[sched] failure notify failed: ' + str(exc))


async def execute_task(task):
    try:
        with db_cursor() as _cur:
            _cur.execute(
                "SELECT id FROM scheduled_task_runs WHERE task_id=? AND status='running' "
                "AND created_at > ? ORDER BY id DESC LIMIT 1",
                (str(task.get('id') or ''), (datetime.now() - timedelta(hours=2)).isoformat()))
            _running = _cur.fetchone()
        if _running:
            return {"ok": False, "error": "already_running", "run_id": int(_running['id'])}
    except Exception:
        pass
    run_id = _start_run(task)
    if run_id is None:
        return {"ok": False, "error": "already_running"}
    try:
        result = await _execute_task_core(task)
        _finish_run(run_id, 'ok' if result.get('ok') else 'failed', result,
                    error=str(result.get('error') or ''))
        if not result.get('ok'):
            await _notify_failure(task, result)
        return result
    except Exception as exc:
        _finish_run(run_id, 'failed', {}, error=str(exc))
        raise
