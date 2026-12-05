"""Document parser for .pdf, .docx, .md, and .txt research proposals."""

from __future__ import annotations

import io
import os
import re
import zlib
from typing import Optional
from fastapi import HTTPException, UploadFile

from app.config import get_settings
from app.models.schemas import UploadResponse

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".md", ".txt"}


def _clean_text(text: str) -> str:
    """Normalize line endings and excessive whitespace while preserving paragraphs."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _humanize_filename(filename: str) -> str:
    """Convert a filename stem like 'my_research-proposal.pdf' into 'My Research Proposal'."""
    stem = os.path.splitext(os.path.basename(filename or "Uploaded Proposal"))[0]
    cleaned = re.sub(r"[_\-]+", " ", stem).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        return "Uploaded Research Proposal"
    return cleaned.title() if cleaned.islower() or cleaned.isupper() else cleaned


def derive_proposal_title(content: str, filename: str, metadata_title: Optional[str] = None) -> str:
    """Derive a clean human-readable proposal title from headings, first line, metadata, or filename."""
    # 1. Explicit Markdown heading (# Title / ## Title)
    for line in content.splitlines()[:25]:
        stripped = line.strip()
        if not stripped:
            continue
        heading_match = re.match(r"^#{1,3}\s+(.+)$", stripped)
        if heading_match:
            candidate = re.sub(r"[*_`#]+", "", heading_match.group(1)).strip()
            if 4 <= len(candidate) <= 180:
                return candidate

    # 2. Document metadata title if meaningful (ignore generic Word/LaTeX defaults)
    if metadata_title:
        meta_clean = " ".join(metadata_title.split()).strip()
        generic_titles = {"document", "untitled", "microsoft word", "proposal", "paper"}
        if 4 <= len(meta_clean) <= 180 and meta_clean.lower() not in generic_titles:
            return meta_clean

    # 3. Clean first short non-bullet line
    for line in content.splitlines()[:10]:
        stripped = re.sub(r"^[#*>\-\s]+", "", line.strip()).strip()
        stripped = re.sub(r"[*_`]+", "", stripped).strip()
        if not stripped:
            continue
        if 6 <= len(stripped) <= 150 and not re.match(r"^(abstract|introduction|table of contents|page \d+)$", stripped, re.I):
            # If it's a single concise title line (not a long multi-sentence paragraph)
            if stripped.count(". ") == 0:
                return stripped.rstrip(":.")
        break

    # 4. Fallback to cleaned filename stem
    return _humanize_filename(filename)


def _fallback_extract_pdf_text(data: bytes) -> str:
    """Minimal pure-Python fallback extractor for simple PDF streams when pypdf is unavailable."""
    if not data.startswith(b"%PDF"):
        raise ValueError("Invalid PDF header.")
    chunks: list[str] = []

    def _unescape_pdf_str(raw: bytes) -> str:
        text = raw.decode("latin-1", errors="ignore")
        text = text.replace(r"\(", "(").replace(r"\)", ")").replace(r"\\", "\\")
        text = text.replace(r"\n", "\n").replace(r"\r", "\n").replace(r"\t", " ")
        return text

    def _scan_stream(stream_bytes: bytes) -> None:
        # Match literal text strings in Tj / TJ operators
        for m in re.finditer(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)\s*Tj", stream_bytes):
            s = _unescape_pdf_str(m.group(1)).strip()
            if s:
                chunks.append(s)
        for m in re.finditer(rb"\[(.*?)\]\s*TJ", stream_bytes, flags=re.DOTALL):
            parts = [
                _unescape_pdf_str(p.group(1))
                for p in re.finditer(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)", m.group(1))
            ]
            joined = "".join(parts).strip()
            if joined:
                chunks.append(joined)

    # Scan uncompressed streams and FlateDecode streams
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, flags=re.DOTALL):
        raw_stream = m.group(1)
        try:
            decompressed = zlib.decompress(raw_stream)
            _scan_stream(decompressed)
        except Exception:
            _scan_stream(raw_stream)

    if not chunks:
        _scan_stream(data)
    return "\n".join(chunks)


def _extract_pdf_text(data: bytes) -> tuple[str, Optional[str]]:
    """Extract text and optional metadata title from PDF bytes via pypdf (with fallback)."""
    if not data.lstrip().startswith(b"%PDF"):
        raise HTTPException(
            status_code=400,
            detail="Uploaded .pdf file is not a valid PDF document (missing %PDF header).",
        )
    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(io.BytesIO(data))
        if getattr(reader, "is_encrypted", False):
            try:
                reader.decrypt("")
            except Exception as exc:
                raise HTTPException(
                    status_code=400,
                    detail="PDF is password-protected and cannot be read. Please upload an unlocked PDF.",
                ) from exc

        pages: list[str] = []
        for page in reader.pages:
            page_text = (page.extract_text() or "").strip()
            if page_text:
                pages.append(page_text)
        meta_title: Optional[str] = None
        try:
            if reader.metadata and getattr(reader.metadata, "title", None):
                meta_title = str(reader.metadata.title)
        except Exception:
            pass
        return "\n\n".join(pages), meta_title
    except ImportError:
        return _fallback_extract_pdf_text(data), None
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to parse PDF document: {exc}",
        ) from exc


def _extract_docx_text(data: bytes) -> tuple[str, Optional[str]]:
    """Extract paragraphs AND tables in document order from DOCX bytes via python-docx."""
    from docx import Document  # type: ignore

    try:
        doc = Document(io.BytesIO(data))
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to parse DOCX document: {exc}",
        ) from exc

    parts: list[str] = []
    ordered_ok = False
    try:
        from docx.oxml.table import CT_Tbl  # type: ignore
        from docx.oxml.text.paragraph import CT_P  # type: ignore
        from docx.table import Table  # type: ignore
        from docx.text.paragraph import Paragraph  # type: ignore

        body = doc.element.body
        if body is not None:
            for child in body.iterchildren():
                if isinstance(child, CT_P):
                    para = Paragraph(child, doc)
                    text = para.text.strip()
                    if not text:
                        continue
                    style_name = (para.style.name or "").lower() if para.style else ""
                    if style_name.startswith("heading 1") or style_name == "title":
                        parts.append(f"# {text}")
                    elif style_name.startswith("heading 2"):
                        parts.append(f"## {text}")
                    elif style_name.startswith("heading 3"):
                        parts.append(f"### {text}")
                    else:
                        parts.append(text)
                elif isinstance(child, CT_Tbl):
                    table = Table(child, doc)
                    row_lines: list[str] = []
                    for row in table.rows:
                        cells = [" ".join(c.text.split()) for c in row.cells]
                        if any(cells):
                            row_lines.append(" | ".join(cells))
                    if row_lines:
                        parts.append("\n".join(row_lines))
            ordered_ok = True
    except Exception:
        parts = []

    if not ordered_ok:
        for para in doc.paragraphs:
            if para.text.strip():
                parts.append(para.text.strip())
        for table in doc.tables:
            for row in table.rows:
                cells = [" ".join(c.text.split()) for c in row.cells if c.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))

    meta_title: Optional[str] = None
    try:
        if doc.core_properties and doc.core_properties.title:
            meta_title = str(doc.core_properties.title)
    except Exception:
        pass

    return "\n\n".join(parts), meta_title


def extract_document_from_bytes(filename: str, data: bytes) -> tuple[str, str, str]:
    """Validate and extract plain text + derived title from supported document formats.

    Returns (format_name, title, cleaned_text).
    """
    settings = get_settings()
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of {settings.max_upload_bytes // (1024 * 1024)} MB.",
        )

    _, ext = os.path.splitext(filename or "")
    ext = ext.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{ext or 'unknown'}'. Supported formats: .pdf, .docx, .md, .txt.",
        )

    fmt = ext.lstrip(".")
    meta_title: Optional[str] = None
    try:
        if ext == ".pdf":
            raw_text, meta_title = _extract_pdf_text(data)
        elif ext == ".docx":
            raw_text, meta_title = _extract_docx_text(data)
        else:
            try:
                raw_text = data.decode("utf-8")
            except UnicodeDecodeError:
                raw_text = data.decode("latin-1", errors="replace")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to parse {fmt.upper()} document: {exc}",
        ) from exc

    cleaned = _clean_text(raw_text)
    if not cleaned:
        if ext == ".pdf":
            raise HTTPException(
                status_code=400,
                detail="No extractable text found in PDF (it may be a scanned image-only PDF). Please upload a text-based PDF, DOCX, Markdown, or TXT file.",
            )
        raise HTTPException(
            status_code=400,
            detail=f"No readable text could be extracted from '{filename}'.",
        )
    if len(cleaned) < 20:
        raise HTTPException(
            status_code=400,
            detail="Extracted document text is too short (minimum 20 characters required).",
        )

    title = derive_proposal_title(cleaned, filename, metadata_title=meta_title)
    return fmt, title, cleaned


def extract_text_from_bytes(filename: str, data: bytes) -> tuple[str, str]:
    """Backwards-compatible helper returning (format_name, cleaned_text)."""
    fmt, _, cleaned = extract_document_from_bytes(filename, data)
    return fmt, cleaned


async def parse_uploaded_file(file: UploadFile) -> UploadResponse:
    """Read an uploaded FastAPI UploadFile and extract structured proposal title & text."""
    filename = file.filename or "proposal.txt"
    data = await file.read()
    fmt, title, cleaned = extract_document_from_bytes(filename, data)
    return UploadResponse(
        filename=filename,
        format=fmt,
        title=title,
        content=cleaned,
        char_count=len(cleaned),
    )
