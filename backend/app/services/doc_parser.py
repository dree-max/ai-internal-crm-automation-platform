from pathlib import Path
from pypdf import PdfReader


def extract_text_from_file(file_path: Path) -> str:
    """Extract plain text from PDF or text-based client documents."""
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(str(file_path))
        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append(f"[Page {idx}]\n{text}")
        return "\n\n".join(pages)

    if suffix in {".txt", ".md", ".csv", ".json"}:
        return file_path.read_text(encoding="utf-8", errors="replace")

    return file_path.read_text(encoding="utf-8", errors="replace")
