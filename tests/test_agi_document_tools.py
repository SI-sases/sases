def test_document_read_unifies_office_and_pdf(tmp_path, monkeypatch):
    from docx import Document
    from agi.tools import build_default_registry
    monkeypatch.setenv("SASES_FS_ROOT", str(tmp_path))
    doc = Document(); doc.add_paragraph("unified"); doc.save(str(tmp_path / "a.docx"))
    reg = build_default_registry()
    out = reg.invoke("main", "document.read", {"path": "a.docx"})
    assert out["ok"] is True and "unified" in out["text"]
    assert "office.read" not in {t.id for t in reg.for_profile("main_supervisor")}
    assert "document.read" in {t.id for t in reg.for_profile("main_supervisor")}
