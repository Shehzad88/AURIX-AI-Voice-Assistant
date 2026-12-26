"""Bounded text extraction for common local document formats."""

from __future__ import annotations

from pathlib import Path


MAX_DOCUMENT_BYTES = 5 * 1024 * 1024
MAX_EXTRACTED_CHARS = 12000


def read_document(path: str | Path) -> str:
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError("The requested document does not exist.")
    if file_path.stat().st_size > MAX_DOCUMENT_BYTES:
        raise ValueError("That document is larger than the 5 MB reading limit.")
    suffix = file_path.suffix.casefold()
    if suffix in {".txt", ".md", ".csv", ".json", ".log", ".py", ".ini", ".yaml", ".yml", ".html"}:
        text = file_path.read_text(encoding="utf-8", errors="replace")
    elif suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as error:
            raise RuntimeError("Reading PDF files needs pypdf. Install it with: python -m pip install pypdf") from error
        reader = PdfReader(str(file_path))
        text = "\n".join(page.extract_text() or "" for page in reader.pages[:30])
    elif suffix == ".docx":
        try:
            from docx import Document
        except ImportError as error:
            raise RuntimeError("Reading Word files needs python-docx. Install it with: python -m pip install python-docx") from error
        document = Document(str(file_path))
        text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    elif suffix == ".xlsx":
        try:
            from openpyxl import load_workbook
        except ImportError as error:
            raise RuntimeError("Reading Excel files needs openpyxl. Install it with: python -m pip install openpyxl") from error
        workbook = load_workbook(file_path, read_only=True, data_only=True)
        text = "\n".join(
            " | ".join(str(value) for value in row if value is not None)
            for sheet in workbook.worksheets[:5]
            for row in sheet.iter_rows(max_row=100, values_only=True)
        )
        workbook.close()
    elif suffix == ".pptx":
        try:
            from pptx import Presentation
        except ImportError as error:
            raise RuntimeError("Reading PowerPoint files needs python-pptx. Install it with: python -m pip install python-pptx") from error
        presentation = Presentation(str(file_path))
        text = "\n".join(
            shape.text for slide in presentation.slides[:30]
            for shape in slide.shapes if getattr(shape, "has_text_frame", False)
        )
    else:
        raise ValueError("Reading is supported for text, Markdown, CSV, JSON, PDF, DOCX, XLSX, and PPTX files.")
    return text[:MAX_EXTRACTED_CHARS]
