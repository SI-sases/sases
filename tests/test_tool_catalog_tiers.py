from core.tools.catalog import ToolCatalog


def test_catalog_core_is_small_and_contains_basics():
    c = ToolCatalog().load()
    names = {x.name for x in c.core()}
    assert "fs" in names
    assert "tool.search" in names
    assert len(names) <= 50


def test_catalog_lazy_excludes_core():
    c = ToolCatalog().load()
    core = {x.name for x in c.core()}
    lazy = {x.name for x in c.lazy()}
    assert core
    assert lazy
    assert not (core & lazy)
