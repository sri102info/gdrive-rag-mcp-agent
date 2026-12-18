import os
from pypdf import PdfReader
from docx import Document

TEXT_EXTENSIONS = (".md", ".txt", ".sh", ".py", ".sql", ".json", ".yaml", ".yml", ".csv", ".log")
SUPPORTED_EXTENSIONS = TEXT_EXTENSIONS + (".pdf", ".docx")


def extract_text(filepath: str) -> str:
    ext = os.path.splitext(filepath)[1].lower()

    if ext in TEXT_EXTENSIONS:
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read()

    if ext == ".pdf":
        reader = PdfReader(filepath)
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    if ext == ".docx":
        doc = Document(filepath)
        return "\n".join(p.text for p in doc.paragraphs)

    raise ValueError(f"Unsupported file type: {ext}")