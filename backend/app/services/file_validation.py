"""Content-level validation for uploaded documents.

The suffix allowlist stops obvious executables, but a file named ``brief.pdf``
can still be HTML, a script or random binary. These checks look at the actual
bytes before anything is written to disk or handed to the parser.
"""

from pathlib import Path

PDF_MAGIC = b"%PDF-"
# Some generators prepend junk/comments before the header; accept a small lead-in.
PDF_MAGIC_SEARCH_WINDOW = 1024
# Enough to catch NUL bytes that indicate binary content in a "text" upload.
BINARY_PROBE_BYTES = 8192

TEXT_SUFFIXES = {".txt", ".md", ".csv", ".json"}
PDF_SUFFIXES = {".pdf"}


class UnsupportedUpload(ValueError):
    """Raised when file content does not match the declared file type."""


def _looks_binary(payload: bytes) -> bool:
    probe = payload[:BINARY_PROBE_BYTES]
    return b"\x00" in probe


def validate_upload_content(filename: str, payload: bytes) -> None:
    """Validate the bytes of an upload against its (already allowlisted) suffix."""
    suffix = Path(filename).suffix.lower()

    if suffix in PDF_SUFFIXES:
        head = payload[:PDF_MAGIC_SEARCH_WINDOW]
        if PDF_MAGIC not in head:
            raise UnsupportedUpload(
                "That file is named .pdf but does not contain a PDF document. "
                "Export or print it to PDF and upload it again."
            )
        return

    if suffix in TEXT_SUFFIXES:
        if _looks_binary(payload):
            raise UnsupportedUpload(
                f"That file is named {suffix} but contains binary data. "
                "Upload a plain-text document."
            )
        return

    # Suffix allowlisting is enforced by the route; this is defence in depth.
    raise UnsupportedUpload(f"Unsupported file type '{suffix or 'unknown'}'.")
