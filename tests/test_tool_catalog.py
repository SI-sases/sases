from core.tools.catalog import ToolCatalog


def test_catalog_loads_agi_and_harness():
    c = ToolCatalog().load()
    names = {x.name for x in c.list(limit=500)}
    assert "fs" in names
    assert "tool.search" in names
    assert "http_download" in names


def test_catalog_search_and_describe():
    c = ToolCatalog().load()
    assert any(x.name == "http.download" for x in c.search("download"))
    d = c.describe("fs")
    assert d is not None and d.source == "agi"
    assert c.describe("no-such-tool") is None


def test_catalog_split_by_source():
    c = ToolCatalog().load()
    agi = c.list(source="agi", limit=500)
    harness = c.list(source="harness", limit=500)
    assert agi and harness
    assert all(x.source == "agi" for x in agi)
    assert all(x.source == "harness" for x in harness)
