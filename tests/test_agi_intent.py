from agi.intent import classify


def test_operator_intent_synonyms():
    for text in ("继续", "执行", "下一个", "开始", "按优先级执行", "go", "continue"):
        assert classify(text) == "execute"
    assert classify("现在到哪了") == "status"
    assert classify("下一步计划") == "plan"


def test_optimize_intent():
    assert classify("哪里可以优化") == "optimize"
    assert classify("审计一下") == "optimize"
