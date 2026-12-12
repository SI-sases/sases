import json
import os
import urllib.request

from jose import jwt

from core.auth_service import SECRET_KEY


def run(params):
    goal = str(params.get("goal") or "").strip()
    if not goal:
        return {"ok": False, "error": "goal_required"}
    base = os.environ.get("SASES_LOCAL_URL", "http://127.0.0.1:8001").rstrip("/")
    user_id = int(params.get("user_id") or 1)
    agent_id = str(params.get("agent_id") or "").strip()
    conversation_id = params.get("conversation_id")
    max_steps = int(params.get("max_steps") or 8)
    token = jwt.encode({"sub": str(user_id)}, SECRET_KEY, algorithm="HS256")

    def post(path, body):
        req = urllib.request.Request(
            base + path,
            data=json.dumps(body).encode(),
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode())

    if not conversation_id:
        conv = post("/messages/conversations", {"agent_id": agent_id, "title": "SASES task"})
        conversation_id = conv["conversation_id"]
    body = {
        "conversation_id": int(conversation_id),
        "content": goal,
        "max_steps": max_steps,
    }
    if agent_id:
        body["agent_id"] = agent_id
    result = post("/messages/send", body)
    return {
        "ok": True,
        "conversation_id": int(conversation_id),
        "agent_id": agent_id,
        "run_id": result.get("run_id"),
        "reply": str(result.get("assistant_reply") or result)[:2000],
    }
