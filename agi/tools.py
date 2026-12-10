"""One tool registry shared by the main AGI and sub AGIs.

A tool is defined once.  Profiles decide which tools a role may see and call;
there are no duplicate main/sub implementations.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

Handler = Callable[[dict[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class ToolSpec:
    id: str
    handler: Handler
    risk: str
    profiles: frozenset[str]
    description: str = ""
    timeout: int = 10
    input_schema: dict[str, Any] | None = None
    approval_required: bool = False
    idempotent: bool = False
    hidden: bool = False
    action_risks: dict[str, str] | None = None

    def risk_for(self, args: dict | None) -> str:
        if not self.action_risks:
            return self.risk
        action = str((args or {}).get("action") or "").lower()
        return self.action_risks.get(action, self.risk)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}
        self._aliases: dict[str, tuple[str, dict[str, Any]]] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.id in self._tools:
            raise ValueError(f"duplicate tool: {spec.id}")
        self._tools[spec.id] = spec

    def register_alias(self, alias: str, target: str, defaults: dict[str, Any] | None = None) -> None:
        if alias in self._tools:
            raise ValueError(f"alias collides with tool: {alias}")
        if target not in self._tools:
            raise ValueError(f"alias target missing: {target}")
        self._aliases[alias] = (target, dict(defaults or {}))

    def get(self, tool_id: str) -> ToolSpec:
        try:
            return self._tools[tool_id]
        except KeyError as exc:
            raise KeyError(f"unknown tool: {tool_id}") from exc

    def for_profile(self, profile: str) -> list[ToolSpec]:
        return [t for t in self._tools.values() if profile in t.profiles and not t.hidden]

    def invoke(self, profile: str, tool_id: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        data = dict(args or {})
        canonical = tool_id
        if tool_id in self._aliases:
            canonical, defaults = self._aliases[tool_id]
            data = {**defaults, **data}
        spec = self.get(canonical)
        if profile not in spec.profiles:
            raise PermissionError(f"tool {tool_id} is not allowed for profile {profile}")
        if spec.input_schema:
            _validate_object(data, spec.input_schema)
        if spec.approval_required and not data.pop("_approved", False):
            return {"ok": False, "error": "approval_required", "tool": tool_id,
                    "risk": spec.risk}
        return spec.handler(data)


def _type_ok(value: Any, expected: str) -> bool:
    return {
        "string": isinstance(value, str),
        "integer": isinstance(value, int) and not isinstance(value, bool),
        "number": isinstance(value, (int, float)) and not isinstance(value, bool),
        "boolean": isinstance(value, bool),
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
    }.get(expected, True)


def _validate_object(data: dict[str, Any], schema: dict[str, Any]) -> None:
    if schema.get("type") != "object":
        return
    required = schema.get("required") or []
    missing = [key for key in required if key not in data]
    if missing:
        raise ValueError(f"missing required arguments: {', '.join(missing)}")
    properties = schema.get("properties") or {}
    for key, rule in properties.items():
        if key in data and rule.get("type") and not _type_ok(data[key], rule["type"]):
            raise ValueError(f"{key} must be {rule['type']}")


def _http_json(url: str, timeout: int = 10) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            return {"ok": True, "status": resp.status, "data": json.loads(resp.read().decode("utf-8") or "{}")}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:500]
        return {"ok": False, "status": exc.code, "error": body}
    except Exception as exc:  # noqa: BLE001 - returned as a tool result
        return {"ok": False, "status": 0, "error": f"{type(exc).__name__}: {exc}"}


def health(args: dict[str, Any]) -> dict[str, Any]:
    base = str(args.get("base_url") or "http://127.0.0.1:8001").rstrip("/")
    result = _http_json(base + "/health", int(args.get("timeout") or 10))
    result["base_url"] = base
    return result


def version(args: dict[str, Any]) -> dict[str, Any]:
    base = str(args.get("base_url") or "http://127.0.0.1:8001").rstrip("/")
    result = _http_json(base + "/version", int(args.get("timeout") or 10))
    result["base_url"] = base
    return result


def task_list(args: dict[str, Any]) -> dict[str, Any]:
    base = str(args.get("base_url") or "http://127.0.0.1:8001").rstrip("/")
    token = str(args.get("token") or "")
    req = urllib.request.Request(base + "/hq/tasks", headers={"Accept": "application/json"})
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return {"ok": True, "status": resp.status, "data": json.loads(resp.read().decode("utf-8") or "{}")}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "status": 0, "error": str(exc)}


def _api(method: str, args: dict[str, Any], path: str, body: dict | None = None,
         extra_headers: dict[str, str] | None = None) -> dict[str, Any]:
    base = str(args.get("base_url") or "http://127.0.0.1:8001").rstrip("/")
    token = str(args.get("token") or "")
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if extra_headers:
        headers.update(extra_headers)
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return {"ok": True, "status": resp.status, "data": json.loads(resp.read().decode("utf-8") or "{}")}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "status": exc.code, "error": exc.read().decode("utf-8", "replace")[:500]}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "status": 0, "error": f"{type(exc).__name__}: {exc}"}


def task_create(args: dict[str, Any]) -> dict[str, Any]:
    payload = args.get("payload") or {}
    return _api("POST", args, "/hq/campaigns", payload if isinstance(payload, dict) else {})


def task_claim(args: dict[str, Any]) -> dict[str, Any]:
    platform = str(args.get("platform") or "reddit")
    manual = "true" if args.get("manual", True) else "false"
    headers = {"X-SASES-Executor": str(args.get("executor") or "main-agi")}
    return _api("POST", args, f"/hq/tasks/claim?platform={platform}&manual={manual}", {}, headers)


def task_receipt(args: dict[str, Any]) -> dict[str, Any]:
    task_id = int(args.get("task_id") or 0)
    body = {
        "status": str(args.get("status") or "done"),
        "result": args.get("result") or {},
        "error": args.get("error") or "",
    }
    return _api("POST", args, f"/hq/tasks/{task_id}/receipt", body)


def _verify_candidate(args: dict[str, Any]) -> dict[str, Any]:
    from .staging import verify
    root = str(args.get("root") or "")
    if not root:
        return {"ok": False, "error": "root is required"}
    return verify(root, int(args.get("port") or 8030))


def _browser(args: dict[str, Any], action: str) -> dict[str, Any]:
    from . import browser
    return getattr(browser, action)(args)


def _recovery_plan(args: dict[str, Any]) -> dict[str, Any]:
    from .recovery import plan_failure
    return plan_failure(
        str(args.get("node_id") or "local"),
        int(args.get("task_id") or 0),
        int(args.get("attempts") or 0),
        str(args.get("reason") or ""),
    )


def _platform_check(args: dict[str, Any]) -> dict[str, Any]:
    from .platform_policy import check
    return check(str(args.get("url") or ""), str(args.get("action") or "open_for_human"),
                 bool(args.get("manual_approved")))


def _skill(args: dict[str, Any], action: str) -> dict[str, Any]:
    from . import skills
    if action == "list":
        return {"skills": skills.list_skills()}
    if action == "load":
        return skills.load_skill(str(args.get("name") or ""))
    if action == "evaluate":
        return skills.evaluate_skill(str(args.get("name") or ""))
    if action == "run":
        return skills.run_skill(str(args.get("name") or ""))
    raise ValueError(f"unknown skill action: {action}")


def _mcp(args: dict[str, Any], action: str) -> dict[str, Any]:
    from . import mcp_bridge
    if action == "servers":
        return mcp_bridge.list_servers()
    if action == "tools":
        return mcp_bridge.list_tools(int(args.get("server_id") or 0))
    if action == "call":
        return mcp_bridge.call(int(args.get("server_id") or 0), str(args.get("tool") or ""),
                               args.get("arguments") or {})
    raise ValueError(f"unknown mcp action: {action}")


def _planner(args: dict[str, Any], registry: "ToolRegistry") -> dict[str, Any]:
    from .planner import plan
    return plan(str(args.get("goal") or ""), registry,
                str(args.get("base_url") or "http://127.0.0.1:8001"),
                int(args.get("max_steps") or 5))


def _plugin(args: dict[str, Any], action: str) -> dict[str, Any]:
    from . import plugin_bridge
    if action == "list":
        return plugin_bridge.list_plugins()
    if action == "run":
        return plugin_bridge.run_tool(str(args.get("plugin_id") or ""),
                                      args.get("params") or {})
    raise ValueError(f"unknown plugin action: {action}")


def _platform_post(args: dict[str, Any]) -> dict[str, Any]:
    from . import repair_grants
    blocked = repair_grants.gate(args.get("incident_id"), "publish")
    if blocked:
        return blocked
    platform = str(args.get("platform") or "").lower()
    actions = {"reddit": "reddit_post", "douyin": "douyin_post",
               "bilibili": "bilibili_post", "youtube": "youtube_post"}
    if platform not in actions:
        return {"ok": False, "error": f"unknown platform: {platform}"}
    from . import budget
    key = "platform:" + platform
    if not budget.allow(key, "SASES_PLATFORM_DAILY_LIMIT"):
        return {"ok": False, "error": "platform_budget_exhausted", "platform": platform}
    payload = {k: v for k, v in args.items() if k != "platform"}
    result = _browser(payload, actions[platform])
    if result.get("ok") is not False:
        budget.spend(key)
    return result


def _browser_act(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action") or "").lower()
    if action == "open":
        return _browser({"url": args.get("url") or "", "wait_ms": args.get("wait_ms")}, "open_page")
    if action == "click":
        target = args.get("target") if isinstance(args.get("target"), dict) else {}
        if args.get("x") is not None and args.get("y") is not None:
            return _browser({"x": args.get("x"), "y": args.get("y")}, "click_at")
        if target.get("element_index") is not None:
            return _browser({"index": target.get("element_index")}, "click_element")
        if target.get("visual_instruction"):
            return _browser({"instruction": target.get("visual_instruction"),
                             "verify_target": target.get("verify_target"),
                             "verify_text": target.get("verify_text")}, "visual_click")
        return _browser({"target": target, "wait_ms": args.get("wait_ms")}, "click_target")
    if action == "fill":
        if isinstance(args.get("fields"), list):
            return _browser({"targets": args["fields"]}, "fill_targets")
        return _browser({"target": args.get("target") or {}, "value": args.get("value") or "",
                         "click": args.get("click")}, "fill_page")
    if action == "upload":
        return _browser({"target": args.get("target") or {}, "path": args.get("path") or ""}, "upload")
    if action == "wait":
        return _browser({"target": args.get("target") or {}}, "wait_for")
    if action == "extract":
        return _browser({"target": args.get("target") or {}}, "extract")
    return {"ok": False, "error": f"unknown browser action: {action}"}


def _node_action(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action") or "health")
    if action == "health":
        return health(args)
    if action == "version":
        return version(args)
    raise ValueError(f"unknown node action: {action}")


def _adapter(args: dict[str, Any], action: str) -> dict[str, Any]:
    from . import adapters
    if action == "list":
        return {"adapters": adapters.list_adapters()}
    if action == "run":
        return adapters.run(str(args.get("adapter") or ""), args.get("args") or {})
    raise ValueError(f"unknown adapter action: {action}")


def _support(args: dict[str, Any], action: str) -> dict[str, Any]:
    from . import support
    import sqlite3
    if action == "classify":
        return support.classify(str(args.get("query") or ""))
    if action == "search":
        return {"results": support.search(str(args.get("query") or ""), int(args.get("limit") or 3))}
    if action == "draft":
        return support.draft_reply(str(args.get("query") or ""))
    if action == "ticket":
        conn = sqlite3.connect(str(args.get("db") or "data/agi.db"))
        try:
            return support.create_ticket(conn, str(args.get("need") or ""),
                                         str(args.get("customer") or ""),
                                         str(args.get("source") or "chat"),
                                         str(args.get("platform") or ""),
                                         str(args.get("evidence") or ""))
        finally:
            conn.close()
    raise ValueError(f"unknown support action: {action}")


def _deploy_action(args: dict[str, Any]) -> dict[str, Any]:
    from .deploy import plan_promote, plan_rollback, plan_stage
    from . import repair_grants
    action = str(args.get("action") or "stage")
    if action in {"promote", "rollback"}:
        blocked = repair_grants.gate(args.get("incident_id"), "deploy")
        if blocked:
            return blocked
    if action == "stage":
        return plan_stage(str(args.get("node_id") or "local"), str(args.get("version") or "next"), int(args.get("port") or 8002))
    if action == "verify":
        return _verify_candidate(args)
    if action == "promote":
        return plan_promote(str(args.get("node_id") or "local"), str(args.get("version") or "next"))
    if action == "rollback":
        return plan_rollback(str(args.get("node_id") or "local"), str(args.get("version") or "previous"))
    raise ValueError(f"unknown deploy action: {action}")


def _skill_action(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action") or "list")
    if action not in {"list", "load", "run"}:
        raise ValueError(f"unknown skill action: {action}")
    return _skill(args, action)


def _subagent_action(args: dict[str, Any]) -> dict[str, Any]:
    from . import subagent_tools
    action = str(args.get("action") or "")
    handlers = {"spawn": subagent_tools.spawn, "wait": subagent_tools.wait,
                "message": subagent_tools.message, "cancel": subagent_tools.cancel,
                "trace": subagent_tools.trace}
    if action not in handlers:
        raise ValueError(f"unknown subagent action: {action}")
    return handlers[action](args)


def _task_action(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action") or "list")
    handlers = {"list": task_list, "create": task_create, "claim": task_claim, "receipt": task_receipt}
    if action not in handlers:
        raise ValueError(f"unknown task action: {action}")
    return handlers[action](args)


def _mcp_action(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action") or "servers")
    if action not in {"servers", "tools", "call"}:
        raise ValueError(f"unknown mcp action: {action}")
    return _mcp(args, action)


def _support_action(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action") or "classify")
    if action == "search":
        action = "search"
    if action not in {"classify", "search", "draft", "ticket"}:
        raise ValueError(f"unknown support action: {action}")
    return _support(args, action)


def build_default_registry() -> ToolRegistry:
    from .deploy import plan_promote, plan_rollback, plan_stage
    from . import artifact_tools, capabilities, context_compaction, document_tools, fs_tools, fs_unified, image_tools, local_bridge, ocr_tools, office_tools, pdf_tools, shell_tools, subagent_tools, web_tools

    registry = ToolRegistry()
    for tool_id, handler, description in (
        ("fs.list", fs_tools.list_dir, "List files under the configured workspace"),
        ("fs.read", fs_tools.read_file, "Read a text file under the configured workspace"),
        ("fs.grep", fs_tools.grep, "Search text under the configured workspace"),
        ("fs.glob", fs_tools.glob_files, "Find files under the configured workspace"),
        ("web.fetch", web_tools.fetch, "Fetch a public HTTP(S) page"),
        ("web.search", web_tools.search, "Search the public web"),
        ("office.read", office_tools.read, "Extract text from docx/xlsx/pptx"),
        ("pdf.read", pdf_tools.read, "Extract text from PDF"),
        ("image.read", image_tools.read, "Read image metadata"),
        ("artifact.present", artifact_tools.present, "Present a small file inline"),
        ("ocr.image", ocr_tools.image, "Extract text from an image via vision model"),
        ("ocr.pdf", ocr_tools.pdf, "OCR rendered PDF pages via vision model"),
    ):
        hidden = tool_id in {"office.read", "pdf.read", "image.read", "ocr.image", "ocr.pdf"} or tool_id.startswith("fs.")
        registry.register(ToolSpec(tool_id, handler, "read", frozenset({"main", "sub"}), description, hidden=hidden))
    registry.register(ToolSpec("document.read", document_tools.read, "read",
                               frozenset({"main", "sub"}), "Read Office/PDF/image, optional OCR"))
    for tool_id, handler, description in (
        ("fs.write", fs_tools.write_file, "Write a workspace file (approval required)"),
        ("fs.edit", fs_tools.edit_file, "Edit a workspace file (approval required)"),
        ("fs.mkdir", fs_tools.mkdir, "Create a workspace directory (approval required)"),
        ("fs.copy", fs_tools.copy_path, "Copy a workspace path (approval required)"),
        ("fs.move", fs_tools.move_path, "Move a workspace path (approval required)"),
        ("fs.delete", fs_tools.delete_path, "Delete a workspace path (approval required)"),
        ("shell.write", shell_tools.run_write, "Allowlisted mkdir/copy/move (approval required)"),
        ("office.write", office_tools.write, "Write docx/xlsx/pptx (approval required)"),
    ):
        registry.register(ToolSpec(tool_id, handler, "write", frozenset({"main", "sub"}), description,
                                   hidden=tool_id.startswith("fs.")))
    registry.register(ToolSpec("shell.run", shell_tools.run, "read", frozenset({"main", "sub"}),
                               "Run a read-only allowlisted shell command"))
    for tool_id, local_tool in (
        ("local.fs.list", "fs.list"),
        ("local.fs.read", "fs.read"),
        ("local.fs.grep", "fs.grep"),
        ("local.fs.glob", "fs.glob"),
        ("local.shell.run", "shell.run"),
        ("local.office.read", "office.read"),
        ("local.pdf.read", "pdf.read"),
        ("local.image.read", "image.read"),
        ("local.artifact.present", "artifact.present"),
        ("local.ocr.image", "ocr.image"),
        ("local.ocr.pdf", "ocr.pdf"),
        ("local.document.read", "document.read"),
    ):
        registry.register(ToolSpec(tool_id, lambda a, t=local_tool: local_bridge.run_readonly(t, a),
                                   "read", frozenset({"main"}),
                                   "Read-only local runtime " + local_tool,
                                   hidden=tool_id.startswith("local.")))
    for tool_id, local_tool in (
        ("local.fs.write", "fs.write"),
        ("local.fs.edit", "fs.edit"),
        ("local.fs.mkdir", "fs.mkdir"),
        ("local.fs.copy", "fs.copy"),
        ("local.fs.move", "fs.move"),
        ("local.fs.delete", "fs.delete"),
        ("local.shell.write", "shell.write"),
    ):
        registry.register(ToolSpec(tool_id, lambda a, t=local_tool: local_bridge.start(t, a),
                                   "write", frozenset({"main"}),
                                   "Queue a local write; local runtime requires approval",
                                   hidden=tool_id.startswith("local.")))
    registry.register(ToolSpec("node.health", health, "read", frozenset({"main", "sub"}),
                               "Read /health from a SASES node", hidden=True))
    def workflow_run(args: dict) -> dict:
        steps = args.get("steps")
        if not isinstance(steps, list) or not steps:
            return {"ok": False, "error": "steps is required"}
        if len(steps) > 20:
            return {"ok": False, "error": "workflow supports at most 20 nodes"}
        nodes = {}
        for index, step in enumerate(steps):
            node_id = str((step or {}).get("id") or index)
            if node_id in nodes:
                return {"ok": False, "error": f"duplicate workflow node: {node_id}"}
            nodes[node_id] = step
        pending = {node_id: set(str(x) for x in (step.get("depends_on") or []))
                   for node_id, step in nodes.items()}
        for node_id, deps in pending.items():
            missing = deps - set(nodes)
            if missing:
                return {"ok": False, "error": f"unknown dependency for {node_id}: {sorted(missing)}"}
        results = {}
        while pending:
            ready = [n for n, deps in pending.items() if not deps]
            if not ready:
                return {"ok": False, "error": "workflow cycle detected"}
            for node_id in ready:
                step = nodes[node_id]
                tool = str(step.get("tool") or "")
                if tool == "workflow.run":
                    return {"ok": False, "error": "recursive workflow is not allowed"}
                try:
                    spec = registry.get(tool) if tool else None
                except KeyError:
                    spec = None
                if not spec or spec.risk != "read":
                    return {"ok": False, "error": f"workflow only allows read tools: {tool}"}
                cargs = step.get("args") if isinstance(step.get("args"), dict) else {}
                try:
                    result = registry.invoke("main", tool, cargs)
                except Exception as exc:  # noqa: BLE001
                    result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
                results[node_id] = {"tool": tool, "result": result}
                if not result.get("ok"):
                    return {"ok": False, "results": results,
                            "error": f"workflow stopped at {node_id}"}
                pending.pop(node_id)
                for deps in pending.values():
                    deps.discard(node_id)
        return {"ok": True, "results": results}

    registry.register(ToolSpec("fs", fs_unified.run, "read", frozenset({"main", "sub"}),
                               "Unified filesystem action: list/read/grep/glob/write/edit/mkdir/copy/move/delete"))
    registry.register(ToolSpec("workflow.run", workflow_run, "read", frozenset({"main"}),
                               "Run a bounded read-only tool workflow"))
    def tool_search(args: dict) -> dict:
        q = str(args.get("query") or "").strip().lower()
        limit = max(1, min(int(args.get("limit") or 8), 20))
        family = str(args.get("family") or "").strip().lower()
        hits = []
        for spec in registry._tools.values():
            if spec.hidden:
                continue
            text = (spec.id + " " + spec.description).lower()
            if q and q not in text:
                continue
            if family and not spec.id.startswith(family + "."):
                continue
            hits.append({"name": spec.id, "risk": spec.risk,
                         "description": spec.description[:240]})
            if len(hits) >= limit:
                break
        return {"ok": True, "tools": hits}

    def tool_describe(args: dict) -> dict:
        name = str(args.get("name") or "").strip()
        try:
            spec = registry.get(name)
        except KeyError:
            return {"ok": False, "error_code": "E_TOOL_NOT_FOUND", "name": name}
        if spec.hidden:
            return {"ok": False, "error_code": "E_TOOL_NOT_FOUND", "name": name}
        return {"ok": True, "name": spec.id, "risk": spec.risk,
                "description": spec.description, "input_schema": spec.input_schema or {},
                "approval_required": spec.approval_required, "profiles": sorted(spec.profiles)}

    registry.register(ToolSpec("tool.search", tool_search, "read", frozenset({"main", "sub"}),
                               "Search visible tools by name/description"))
    registry.register(ToolSpec("tool.describe", tool_describe, "read", frozenset({"main", "sub"}),
                               "Read one visible tool schema"))
    # Canonical read-only filesystem aliases. Write aliases intentionally omitted:
    # they must go through fs.write risk/approval, not bypass it.
    for _alias, _action in (("fs.read", "read"), ("fs.list", "list"), ("fs.grep", "grep"),
                            ("file_read", "read"), ("dir_tree", "list"), ("grep_code", "grep")):
        try:
            registry.register_alias(_alias, "fs", {"action": _action})
        except ValueError:
            pass
    # Canonical bridges to existing harness modules. The bridge keeps their
    # implementation and result envelope; registry still owns profile/approval.
    def _harness(module_id: str, args: dict) -> dict:
        from . import harness_bridge
        return harness_bridge.invoke(module_id, args)

    registry.register(ToolSpec("http.download", lambda a: _harness("http_download", a), "write",
                               frozenset({"main", "sub"}), "Download a URL to a local path"))
    registry.register(ToolSpec("ui.capture", lambda a: _harness("screen_capture", a), "read",
                               frozenset({"main", "sub"}), "Capture the screen"))
    registry.register(ToolSpec("ui.click", lambda a: _harness("screen_click", a), "write",
                               frozenset({"main", "sub"}), "Click a screen coordinate"))
    registry.register(ToolSpec("ui.type", lambda a: _harness("screen_type", a), "write",
                               frozenset({"main", "sub"}), "Type text into the active window"))
    _verify_map = {"claim": "verify_claim", "evidence": "verify_evidence",
                   "patch": "verify_patch", "syntax": "verify_syntax", "ui": "verify_ui"}

    def _verify_run(args: dict) -> dict:
        kind = str(args.get("kind") or "").lower()
        module_id = _verify_map.get(kind)
        if not module_id:
            return {"ok": False, "error_code": "E_UNKNOWN", "error": "kind must be claim/evidence/patch/syntax/ui"}
        return _harness(module_id, {k: v for k, v in args.items() if k != "kind"})

    registry.register(ToolSpec("verify.run", _verify_run, "read", frozenset({"main", "sub"}),
                               "Run a verify action: claim/evidence/patch/syntax/ui"))
    for tool_id, handler, risk, desc in (
        ("subagent.spawn", subagent_tools.spawn, "write", "Spawn a child agent with explicit steps"),
        ("subagent.wait", subagent_tools.wait, "read", "Wait for a child agent"),
        ("subagent.message", subagent_tools.message, "write", "Send a steering message to a child agent"),
        ("subagent.cancel", subagent_tools.cancel, "write", "Cancel a child agent"),
        ("subagent.retry", subagent_tools.retry, "write", "Retry a failed child run"),
        ("subagent.trace", subagent_tools.trace, "read", "Read a child agent trace"),
    ):
        registry.register(ToolSpec(tool_id, handler, risk, frozenset({"main"}), desc, hidden=True))
    registry.register(ToolSpec("context.compact", lambda a: context_compaction.compact_text(
        str(a.get("text") or ""), int(a.get("max_head") or 4000), int(a.get("max_tail") or 1000)),
        "read", frozenset({"main", "sub"}), "Compact long text into head/tail plus artifact"))
    def _optimize(args: dict) -> dict:
        conn = sqlite3.connect(os.environ.get("SASES_AGI_DB", "data/agi.db"))
        try:
            return optimizer.analyze(conn, int(args.get("limit") or 20))
        finally:
            conn.close()

    registry.register(ToolSpec("optimize", _optimize, "read", frozenset({"main"}),
                               "Analyze incident failure patterns and suggest fixes"))
    registry.register(ToolSpec("capability.list", lambda a: capabilities.list_manifest(registry),
                               "read", frozenset({"main", "sub"}),
                               "List tool profiles and role-policy audit"))
    registry.register(ToolSpec("agent.trace", lambda a: _api(
        "GET", a, "/agents/" + str(a.get("agent_id") or "") + "/trace"), "read",
        frozenset({"main", "sub"}), "Read a child agent tool trace", hidden=True))
    registry.register(ToolSpec("node.version", version, "read", frozenset({"main", "sub"}),
                               "Read /version from a SASES node", hidden=True))
    registry.register(ToolSpec("task.list", task_list, "read", frozenset({"main", "sub"}),
                               "List HQ tasks with an executor token", hidden=True))
    registry.register(ToolSpec("task.create", task_create, "write", frozenset({"main"}),
                               "Create an HQ campaign (admin token)", hidden=True))
    registry.register(ToolSpec("task.claim", task_claim, "write", frozenset({"main", "sub"}),
                               "Claim one manual HQ task", hidden=True))
    registry.register(ToolSpec("task.receipt", task_receipt, "write", frozenset({"main", "sub"}),
                               "Submit a task receipt", hidden=True))
    registry.register(ToolSpec("browser.open", lambda a: _browser(a, "open_page"), "read",
                               frozenset({"main", "sub"}), "Open a URL in the CDP browser", hidden=True))
    registry.register(ToolSpec("browser.snapshot", lambda a: _browser(a, "snapshot"), "read",
                               frozenset({"main", "sub"}), "Read the current browser page snapshot"))
    registry.register(ToolSpec("browser.act", _browser_act, "write",
                               frozenset({"main", "sub"}),
                               "Unified browser action: open/click/fill/upload/wait/extract"))
    registry.register(ToolSpec("platform.post", _platform_post, "write", frozenset({"sub"}),
                               "Platform post dispatcher: bilibili/youtube/douyin/reddit"))
    registry.register(ToolSpec("browser.fill", lambda a: _browser(a, "fill_page"), "write",
                               frozenset({"main", "sub"}), "Fill selectors and optionally click", hidden=True))
    registry.register(ToolSpec("browser.wait_for", lambda a: _browser(a, "wait_for"), "read",
                               frozenset({"main", "sub"}), "Wait for a selector/role/text target", hidden=True))
    registry.register(ToolSpec("browser.extract", lambda a: _browser(a, "extract"), "read",
                               frozenset({"main", "sub"}), "Extract text or value from a target", hidden=True))
    registry.register(ToolSpec("browser.upload", lambda a: _browser(a, "upload"), "write",
                               frozenset({"main", "sub"}), "Set a file on an upload input", hidden=True))
    registry.register(ToolSpec("browser.click_target", lambda a: _browser(a, "click_target"), "write",
                               frozenset({"main", "sub"}), "Click by selector/role/name/text with fallback", hidden=True))
    registry.register(ToolSpec("browser.fill_targets", lambda a: _browser(a, "fill_targets"), "write",
                               frozenset({"main", "sub"}), "Fill fields by selector/role/label/text with fallback", hidden=True))
    registry.register(ToolSpec("browser.click_element", lambda a: _browser(a, "click_element"), "write",
                               frozenset({"main", "sub"}), "Click the center of a snapshot element bbox", hidden=True))
    registry.register(ToolSpec("browser.visual_click", lambda a: _browser(a, "visual_click"), "write",
                               frozenset({"main", "sub"}), "Locate a target with a vision model and click it", hidden=True))
    registry.register(ToolSpec("browser.click_at", lambda a: _browser(a, "click_at"), "write",
                               frozenset({"main", "sub"}), "Click viewport coordinates from a screenshot", hidden=True))
    registry.register(ToolSpec("browser.click", lambda a: _browser(a, "click_page"), "write",
                               frozenset({"main", "sub"}), "Click a selector and screenshot", hidden=True))
    registry.register(ToolSpec("browser.reddit_post", lambda a: _browser(a, "reddit_post"), "write",
                               frozenset({"main"}), "Fill and optionally submit a Reddit post", hidden=True))
    registry.register(ToolSpec("browser.douyin_post", lambda a: _browser(a, "douyin_post"), "write",
                               frozenset({"main"}), "Upload and optionally publish a Douyin image post", hidden=True))
    registry.register(ToolSpec("browser.bilibili_post", lambda a: _browser(a, "bilibili_post"), "write",
                               frozenset({"main"}), "Upload and optionally publish a Bilibili video", hidden=True))
    registry.register(ToolSpec("browser.youtube_post", lambda a: _browser(a, "youtube_post"), "write",
                               frozenset({"main"}), "Upload and optionally publish a YouTube video", hidden=True))
    registry.register(ToolSpec("recovery.plan", lambda a: _recovery_plan(a), "read",
                               frozenset({"main"}), "Plan retry or reroute after a failure"))
    registry.register(ToolSpec("platform.policy", lambda a: _platform_check(a), "read",
                               frozenset({"main", "sub"}), "Check platform automation policy"))
    registry.register(ToolSpec("skill.list", lambda a: _skill(a, "list"), "read",
                               frozenset({"main", "sub"}), "List versioned skills", hidden=True))
    registry.register(ToolSpec("skill.load", lambda a: _skill(a, "load"), "read",
                               frozenset({"main", "sub"}), "Load a skill", hidden=True))
    registry.register(ToolSpec("skill.run", lambda a: _skill(a, "run"), "read",
                               frozenset({"main", "sub"}), "Activate a skill's instructions", hidden=True))
    registry.register(ToolSpec("skill.evaluate", lambda a: _skill(a, "evaluate"), "read",
                               frozenset({"main"}), "Static skill evaluation"))
    registry.register(ToolSpec("mcp.servers", lambda a: _mcp(a, "servers"), "read",
                               frozenset({"main"}), "List MCP servers (disabled by default)", hidden=True))
    registry.register(ToolSpec("mcp.tools", lambda a: _mcp(a, "tools"), "read",
                               frozenset({"main"}), "List MCP tools (disabled by default)", hidden=True))
    registry.register(ToolSpec("mcp.call", lambda a: _mcp(a, "call"), "write",
                               frozenset({"main"}), "Call an MCP tool (disabled by default)", hidden=True))
    registry.register(ToolSpec("planner.plan", lambda a: _planner(a, registry), "read",
                               frozenset({"main"}), "Plan a read-only tool sequence"))
    registry.register(ToolSpec("plugin.list", lambda a: _plugin(a, "list"), "read",
                               frozenset({"main"}), "List plugins (disabled by default)"))
    registry.register(ToolSpec("plugin.run", lambda a: _plugin(a, "run"), "write",
                               frozenset({"main"}), "Run a tool plugin (disabled by default)"))
    registry.register(ToolSpec("adapter.list", lambda a: _adapter(a, "list"), "read",
                               frozenset({"sub"}), "List platform adapters"))
    registry.register(ToolSpec("adapter.run", lambda a: _adapter(a, "run"), "write",
                               frozenset({"sub"}), "Run one platform adapter"))
    registry.register(ToolSpec("support.classify", lambda a: _support(a, "classify"), "read",
                               frozenset({"main", "sub"}), "Classify a support request", hidden=True))
    registry.register(ToolSpec("support.kb_search", lambda a: _support(a, "search"), "read",
                               frozenset({"main", "sub"}), "Search the support knowledge base", hidden=True))
    registry.register(ToolSpec("support.draft", lambda a: _support(a, "draft"), "read",
                               frozenset({"main", "sub"}), "Draft an answer from the knowledge base", hidden=True))
    registry.register(ToolSpec("support.ticket", lambda a: _support(a, "ticket"), "write",
                               frozenset({"main", "sub"}), "Create a support ticket", hidden=True))
    registry.register(ToolSpec("node", _node_action, "read", frozenset({"main", "sub"}),
                               "Node action: health/version"))
    registry.register(ToolSpec("task", _task_action, "write", frozenset({"main", "sub"}),
                               "Task action: list/create/claim/receipt"))
    registry.register(ToolSpec("mcp", _mcp_action, "write", frozenset({"main"}),
                               "MCP action: servers/tools/call"))
    registry.register(ToolSpec("support", _support_action, "write", frozenset({"main", "sub"}),
                               "Support action: classify/search/draft/ticket"))
    registry.register(ToolSpec("deploy.stage", lambda a: plan_stage(
        str(a.get("node_id") or "local"), str(a.get("version") or "next"), int(a.get("port") or 8002)),
        "deploy", frozenset({"main"}), "Plan a staging deploy (dry run)", hidden=True))
    registry.register(ToolSpec("deploy.verify", lambda a: _verify_candidate(a),
        "deploy", frozenset({"main"}), "Run a candidate package on an alternate port", hidden=True))
    registry.register(ToolSpec("deploy.promote", lambda a: plan_promote(
        str(a.get("node_id") or "local"), str(a.get("version") or "next")),
        "deploy", frozenset({"main"}), "Plan a promote (approval required)", hidden=True))
    registry.register(ToolSpec("deploy.rollback", lambda a: plan_rollback(
        str(a.get("node_id") or "local"), str(a.get("version") or "previous")),
        "deploy", frozenset({"main"}), "Plan a rollback (approval required)", hidden=True))
    from dataclasses import replace
    action_risks = {
        "browser.act": {"open": "read", "wait": "read", "extract": "read",
                        "click": "write", "fill": "write", "upload": "write"},
        "task": {"list": "read", "claim": "write", "create": "write", "receipt": "write"},
        "support": {"classify": "read", "search": "read", "draft": "read", "ticket": "write"},
        "fs": {"list": "read", "read": "read", "grep": "read", "glob": "read",
               "write": "write", "edit": "write", "mkdir": "write",
               "copy": "write", "move": "write", "delete": "write"},
        "mcp": {"servers": "read", "tools": "read", "call": "write"},
        "subagent": {"wait": "read", "trace": "read", "spawn": "write",
                     "message": "write", "cancel": "write"},
    }
    for tool_id, risks in action_risks.items():
        spec = registry._tools.get(tool_id)
        if spec:
            registry._tools[tool_id] = replace(spec, action_risks=risks)
    from .capabilities import SUPERVISOR_ALLOWED
    for tool_id in SUPERVISOR_ALLOWED:
        spec = registry._tools.get(tool_id)
        if spec:
            registry._tools[tool_id] = replace(
                spec, profiles=spec.profiles | {"main_supervisor"})
    registry.register(ToolSpec("deploy", _deploy_action, "deploy", frozenset({"main"}),
                               "Deploy action: stage/verify/promote/rollback"))
    registry.register(ToolSpec("skill", _skill_action, "read", frozenset({"main", "sub"}),
                               "Skill action: list/load/run"))
    registry.register(ToolSpec("subagent", _subagent_action, "write", frozenset({"main"}),
                               "Subagent action: spawn/wait/message/cancel/trace"))
    return registry
