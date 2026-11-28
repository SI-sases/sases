"""Small intent normalizer for the operator chat."""
from __future__ import annotations

EXECUTE = ("执行", "继续", "下一个", "开始", "跑", "按优先级", "按建议",
           "接着", "go", "continue", "proceed", "next")
STATUS = ("状态", "到哪", "现在", "现状", "进度", "情况", "怎么样")
PLAN = ("计划", "优先级", "下一步", "怎么做", "方案", "建议")


def classify(text: str) -> str:
    low = (text or "").strip().lower()
    if not low:
        return "status"
    if any(word in low for word in EXECUTE):
        return "execute"
    if any(word in low for word in STATUS):
        return "status"
    if any(word in low for word in PLAN):
        return "plan"
    return "plan"
