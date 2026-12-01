"""Getting text out of an upload."""

import io
from pathlib import PurePath

from pypdf import PdfReader
from pypdf.errors import PdfReadError


class UnsupportedDocument(Exception):
    pass


class NoTextLayer(Exception):  # noqa: N818
    """A PDF with no text: almost always a scan or a photo. Needs OCR, which is out of scope."""


def extract_text(filename: str, content: bytes, max_pages: int) -> tuple[str, int]:
    """Return (text, page_count)."""
    suffix = PurePath(filename).suffix.lower()
    if suffix == ".txt":
        return content.decode("utf-8", errors="replace"), 1
    if suffix != ".pdf" and not content.startswith(b"%PDF"):
        raise UnsupportedDocument(f"{suffix or 'this file type'} is not supported; send a PDF")

    try:
        reader = PdfReader(io.BytesIO(content))
    except PdfReadError as exc:
        raise UnsupportedDocument(f"not a readable PDF: {exc}") from exc
    if reader.is_encrypted:
        raise UnsupportedDocument("the PDF is password protected")
    pages = len(reader.pages)
    if pages > max_pages:
        raise UnsupportedDocument(f"{pages} pages; the limit is {max_pages}")

    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    if len(text.strip()) < 20:
        raise NoTextLayer("no text layer found; this looks like a scanned image")
    return text, pages
