from pathlib import Path

import pytest
from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from app import resume_text


def test_scanned_pdf_uses_ocr_artifact_and_cleans_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = tmp_path / "synthetic-scan.pdf"
    Image.new("RGB", (480, 640), "white").save(original)
    outputs: list[Path] = []

    def simulate_ocr(args: list[str]) -> str:
        assert args[0] == "ocrmypdf"
        assert Path(args[-2]) == original
        converted = Path(args[-1])
        canvas = Canvas(str(converted))
        canvas.drawString(70, 700, "Synthetic Pharmacist with inpatient Epic experience")
        canvas.save()
        outputs.append(converted)
        return ""

    monkeypatch.setattr(resume_text, "command_output", simulate_ocr)
    assert "inpatient Epic experience" in resume_text.read_resume_text(original)
    assert len(outputs) == 1 and not outputs[0].exists()
    assert original.is_file()


@pytest.mark.parametrize("name", ["broken.pdf", "broken.docx"])
def test_invalid_resume_has_friendly_error(tmp_path: Path, name: str) -> None:
    document = tmp_path / name
    document.write_bytes(b"invalid data")
    with pytest.raises(resume_text.ExtractionError, match="Could not read"):
        resume_text.read_resume_text(document)
