from pathlib import Path

from docx import Document

from app.connectors import LocalFolderConnector
from app.resume_rules import parse_rules
from app.resume_text import read_resume_text


def test_pilot_excludes_sibling_hidden_temp_and_recycle(tmp_path: Path) -> None:
    for name in ("DB/a b/r.pdf", "DB/.ignored/r.doc", "DB/$RECYCLE.BIN/r.pdf",
                 "DB/~$office.docx", "DB/images.png", "sibling/resume.doc"):
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch()
    source = LocalFolderConnector(tmp_path)
    assert [item.item_id for item in source.discover_folder(source.root / "DB").items] == [
        "DB/a b/r.pdf"]


def test_word_with_old_extension(tmp_path: Path) -> None:
    file = tmp_path / "misc.doc"
    doc = Document()
    doc.add_paragraph("Synthetic Candidate")
    doc.save(str(file))
    assert read_resume_text(file) == "Synthetic Candidate"


def test_contact_and_credential_headers() -> None:
    parsed = parse_rules("Taylor Example, LVN, TX\n+1 (202) 555-0100\nDallas, TX")
    assert (parsed.name, parsed.phone, parsed.licenses) == ("Taylor Example", "2025550100", ["LVN"])
    parsed = parse_rules("Taylor Example | demo@example.test\nCT Tech")
    assert parsed.name == "Taylor Example" and parsed.current_title == "CT Technologist"
    assert parse_rules("Taylor Example\nRad Tech").profession == "Radiologic Technologist"
    assert parse_rules("Taylor Example\nCNA, TX").licenses == ["CNA"]
    assert parse_rules("Taylor Example demo@example.test\nRN, TX").licenses == ["RN"]
    assert parse_rules("Taylor Example\nPosition\nAdministrative Assistant").industry == "Non-IT"
