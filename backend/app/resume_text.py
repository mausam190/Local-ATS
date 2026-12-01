from functools import lru_cache
from pathlib import Path
from subprocess import CalledProcessError, TimeoutExpired, run
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import BadZipFile, ZipFile

import pdfplumber
from docx import Document
from docx.opc.exceptions import OpcError
from legacy_doc import LegacyDocError  # type: ignore[import-untyped]
from legacy_doc import extract_text as legacy_text
from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException


class ExtractionError(RuntimeError):
    pass


def command_output(args: list[str]) -> str:
    try:
        completed = run(args, check=True, capture_output=True, timeout=180)
    except (OSError, CalledProcessError, TimeoutExpired) as exc:
        raise ExtractionError("Document conversion failed") from exc
    return completed.stdout.decode("utf-8", errors="replace")


@lru_cache(maxsize=1)
def local_ocr() -> Any:
    from rapidocr_onnxruntime import RapidOCR  # type: ignore[import-untyped]
    return RapidOCR()


def pdf_text(path: Path) -> str:
    with pdfplumber.open(path) as document:
        if len(document.pages) > 100:
            raise ExtractionError("Resume exceeds the 100-page limit")
        pages = [page.extract_text() or "" for page in document.pages]
    if all(len(page.strip()) >= 20 for page in pages):
        return "\n\n".join(pages)
    with TemporaryDirectory(prefix="ats-ocr-") as folder:
        output = Path(folder) / "ocr.pdf"
        try:
            command_output(["ocrmypdf", "--skip-text", "--jobs", "1", str(path), str(output)])
        except ExtractionError as exc:
            if not isinstance(exc.__cause__, FileNotFoundError):
                raise
            import numpy as np
            with pdfplumber.open(path) as document:
                for index, page in enumerate(document.pages):
                    if len(pages[index].strip()) >= 20:
                        continue
                    if page.width * page.height > 2000000:
                        raise ExtractionError("Page exceeds OCR size limit")
                    image = page.to_image(resolution=150).original.convert("RGB")
                    result, _ = local_ocr()(np.asarray(image)[:, :, ::-1].copy())
                    if result:
                        pages[index] = "\n".join(row[1] for row in result)
            return "\n\n".join(pages)
        with pdfplumber.open(output) as document:
            return "\n\n".join(page.extract_text() or "" for page in document.pages)


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        text = pdf_text(path)
    elif suffix == ".docx" or (suffix == ".doc" and path.read_bytes()[:4] == b"PK\x03\x04"):
        with ZipFile(path) as archive:
            members = archive.infolist()
            if len(members) > 10000 or sum(item.file_size for item in members) > 100 * 1024 * 1024:
                raise ExtractionError("Word document exceeds the extraction size limit")
        document = Document(str(path))
        parts = [paragraph.text for paragraph in document.paragraphs]
        for table in document.tables:
            parts.extend(" | ".join(cell.text for cell in row.cells) for row in table.rows)
        text = "\n".join(parts)
    elif suffix == ".doc":
        try:
            text = legacy_text(path.read_bytes()).text
        except LegacyDocError as exc:
            try:
                text = command_output(["antiword", str(path)])
            except ExtractionError:
                raise ExtractionError("Legacy Word document could not be decoded") from exc
    elif suffix in {".png", ".jpg", ".jpeg", ".tif", ".tiff"}:
        text = command_output(["tesseract", str(path), "stdout"])
    else:
        raise ExtractionError("Unsupported document type")
    return text.replace("\x00", "").strip()



def read_resume_text(path: Path) -> str:
    try:
        return extract_text(path)
    except (BadZipFile, OpcError, MalformedPDFException, PdfminerException) as exc:
        raise ExtractionError("Could not read the document format") from exc
