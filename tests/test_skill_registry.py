from core.services import skill_registry


def test_list_skills_contains_sases_control():
    names = {s["name"] for s in skill_registry.list_skills()}
    assert "sases-control" in names


def test_load_skill_rejects_traversal():
    try:
        skill_registry.load_skill("../SKILL")
    except KeyError:
        return
    raise AssertionError("traversal should be rejected")


def test_save_and_delete_skill(tmp_path, monkeypatch):
    from core.services import skill_registry
    monkeypatch.setattr(skill_registry, "SKILLS", tmp_path)
    skill_registry.save_skill("demo-skill", "---\nname: demo-skill\ndescription: demo\n---\nbody")
    assert any(s["name"] == "demo-skill" for s in skill_registry.list_skills())
    skill_registry.delete_skill("demo-skill")
    assert not (tmp_path / "demo-skill").exists()
