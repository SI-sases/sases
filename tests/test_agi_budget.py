from agi import budget


def test_daily_budget(tmp_path, monkeypatch):
    monkeypatch.setenv("SASES_BUDGET_FILE", str(tmp_path / "b.json"))
    monkeypatch.setenv("SASES_DAILY_TASK_LIMIT", "2")
    assert budget.allow("tasks", "SASES_DAILY_TASK_LIMIT") is True
    budget.spend("tasks")
    budget.spend("tasks")
    assert budget.allow("tasks", "SASES_DAILY_TASK_LIMIT") is False
