from pathlib import Path

from pypdf import PdfReader

from app.config import settings


class DocumentParseError(ValueError):
    """Raised when a document cannot be turned into usable text."""


TEXT_SUFFIXES = {".txt", ".md", ".csv", ".json", ".log"}


def extract_text_from_file(file_path: Path, *, max_pages: int | None = None) -> tuple[str, int]:
    """Extract plain text from a client document.

    Returns ``(text, page_count)``. Raises :class:`DocumentParseError` for
    unsupported or empty documents so the workflow can record a real failure
    instead of silently storing nothing.
    """
    if not file_path.exists():
        raise DocumentParseError("Uploaded file is missing from storage.")

    suffix = file_path.suffix.lower()
    page_limit = max_pages or settings.max_pdf_pages

    if suffix == ".pdf":
        try:
            reader = PdfReader(str(file_path))
        except Exception as exc:  # malformed / encrypted PDF
            raise DocumentParseError(f"Could not read PDF: {exc}") from exc

        total_pages = len(reader.pages)
        if total_pages > page_limit:
            raise DocumentParseError(
                f"PDF has {total_pages} pages, above the {page_limit}-page processing limit."
            )

        pages: list[str] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append(f"[Page {idx}]\n{text}")
        extracted = "\n\n".join(pages)
        if not extracted.strip():
            raise DocumentParseError("No extractable text found. The PDF may be a scanned image.")
        return extracted, total_pages

    if suffix in TEXT_SUFFIXES:
        text = file_path.read_text(encoding="utf-8", errors="replace")
        if not text.strip():
            raise DocumentParseError("The document is empty.")
        return text, 1

    raise DocumentParseError(
        f"Unsupported file type '{suffix or 'unknown'}'. Allowed: PDF, TXT, MD, CSV, JSON."
    )
