"""Create a synthetic collection for an empty local pilot folder."""

import argparse
from pathlib import Path
from shutil import copyfile

from docx import Document
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen.canvas import Canvas

PROFILES = (
    ("Licensed Vocational Nurse", "Dallas, TX", "Acute Care, Epic, Wound Care", "LVN, BLS"),
    ("Clinical Pharmacist", "Tulsa, OK", "Inpatient, Epic, IV Therapy", "IV Certification"),
    ("Pharmacist", "Wichita, KS", "Acute Care, Epic, IV Therapy", "Pharmacist License"),
    ("Software Engineer", "Austin, TX", "Python, SQL, Docker", "AWS"),
    ("Systems Administrator", "Phoenix, AZ", "Linux, Azure", "CompTIA Security+"),
    ("Accountant", "Columbus, OH", "Bookkeeping, Microsoft Excel", "CPA"),
    ("Project Manager", "Boston, MA", "Project Management, Microsoft Excel", "PMP"),
)


def create_document(path: Path, lines: list[str], scanned: bool) -> None:
    if path.suffix == ".docx":
        word = Document()
        for line in lines:
            word.add_paragraph(line)
        word.save(str(path))
    elif scanned:
        image = Image.new("RGB", (1275, 1650), "white")
        ImageDraw.Draw(image).multiline_text(
            (100, 110), "\n".join(lines), font=ImageFont.load_default(size=29),
            fill="black", spacing=15,
        )
        image.save(path, "PDF", resolution=150)
    else:
        canvas = Canvas(str(path))
        text = canvas.beginText(55, 750)
        text.setFont("Helvetica", 13)
        for line in lines:
            text.textLine(line)
        canvas.drawText(text)
        canvas.save()


def generate(root: Path, count: int) -> None:
    if root.exists() and any(root.iterdir()):
        raise ValueError("Use an empty destination for generated resumes")
    root.mkdir(parents=True, exist_ok=True)
    for index in range(count):
        title, city, skills, certifications = PROFILES[index % len(PROFILES)]
        suffix_letters = "".join(chr(65 + index // (26 ** power) % 26) for power in range(5))
        name = f"Synthetic Applicant{suffix_letters}"
        folder = root / f"box-{index % 13:02d}" / f"batch-{index % 4}" / "unclassified"
        folder.mkdir(parents=True, exist_ok=True)
        suffix = ".docx" if index % 3 == 1 else ".pdf"
        path = folder / f"invoice-{count - index:06d}{suffix}"
        history = ["Example Employer A | 2013–2017", "Example Employer B | 2020–2025"]
        if index % 5 != 0:
            history[1] = "Example Employer B | 2017–2025"
        lines = [name, f"applicant{index:05d}@example.test", "(202) 555-0100", city, title,
                 "8 years of experience", "Employment", *history, "Skills", skills,
                 "Certifications", certifications, "Education", "Example College"]
        # Make the phone unique enough for deduplication tests while retaining reserved 555 numbers.
        lines[2] = f"({200 + index // 100 % 800}) 555-{100 + index % 100:04d}"
        create_document(path, lines, scanned=index % 3 == 2)
        if index % 21 == 0:
            duplicate = root / "duplicate-box"
            duplicate.mkdir(exist_ok=True)
            copyfile(path, duplicate / f"duplicate-{index:06d}{suffix}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--count", type=int, default=210)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be at least 1")
    generate(args.destination, args.count)
