"""Small intent normalizer for the operator chat."""
from __future__ import annotations

EXECUTE = ("执行", "继续", "下一个", "开始", "跑", "按优先级", "按建议",
           "接着", "go", "continue", "proceed", "next")
STATUS = ("状态", "到哪", "现在", "现状", "进度", "情况", "怎么样")
PLAN = ("计划", "优先级", "下一步", "怎么做", "方案", "建议")
OPTIMIZE = ("优化", "怎么优化", "哪里可以优化", "审计", "audit", "self-check")


def classify(text: str) -> str:
    low = (text or "").strip().lower()
    if not low:
        return "status"
    if any(word in low for word in OPTIMIZE):
        return "optimize"
    if any(word in low for word in EXECUTE):
        return "execute"
    if any(word in low for word in STATUS):
        return "status"
    if any(word in low for word in PLAN):
        return "plan"
    return "plan"


def classify_llm(text: str, history: list | None = None) -> str:
    fallback = classify(text)
    import os as _os0
    if _os0.environ.get("SASES_OPERATOR_LLM", "1") == "0" or not _os0.environ.get("DEEPSEEK_API_KEY"):
        return fallback
    try:
        import json as _json
        import os as _os
        from openai import OpenAI
        client = OpenAI(api_key=_os.environ.get("DEEPSEEK_API_KEY", ""),
                        base_url=_os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
        resp = client.chat.completions.create(
            model=_os.environ.get("MODEL_NAME", "deepseek-chat"),
            messages=[{"role": "system", "content": "Return one word: status, plan, execute, stop."},
                      {"role": "user", "content": text},
                      {"role": "assistant", "content": "recent history: " +
                       " | ".join(str(m.get("text") or "")[:80] for m in (history or [])[-4:])}],
            temperature=0, max_tokens=8, timeout=10)
        value = str(resp.choices[0].message.content or "").strip().lower()
        return value if value in {"status", "plan", "execute", "stop"} else fallback
    except Exception:
        return fallback
