"""Runtime role-prompt injection for agent_loop experiments."""
from __future__ import annotations


def suffix_for(role, task_type="agent_loop", subject=""):
    """Return prompt suffix and experiment arm. Never mutates runtime rules."""
    if not role:
        return {"suffix": "", "experiment_id": None, "arm": "control"}
    parts = []
    try:
        from . import prompt_registry
        active = prompt_registry.active_or_canary(role)
        if active and active.get("content"):
            parts.append(str(active["content"]))
    except Exception:
        pass
    try:
        from . import agent_experiment_service as ex
        a = ex.assign(role, task_type, subject or role)
        if a.get("experiment_id"):
            exp = ex.active_for(role, task_type)
            if a.get("arm") == "candidate" and exp and exp.get("candidate_prompt"):
                parts.append(str(exp["candidate_prompt"]))
            return {"suffix": ("\n\n" + "\n\n".join(parts)) if parts else "",
                    "experiment_id": a["experiment_id"], "arm": a["arm"]}
    except Exception:
        pass
    return {"suffix": ("\n\n" + "\n\n".join(parts)) if parts else "", "experiment_id": None, "arm": "control"}
