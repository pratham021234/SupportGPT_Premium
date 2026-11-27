"""Format-specific document extractors and SSRF-hardened URL acquisition."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit
from uuid import UUID

import docx
import httpx
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

from app.core.config import Settings
from app.core.exceptions import AppError
from app.services.knowledge_chunker import ExtractedSection, normalize_extracted_text
from app.services.url_security import validate_public_website_url

_EXT_SOURCE_TYPES: dict[str, str] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".txt": "txt",
    ".md": "markdown",
    ".markdown": "markdown",
    ".csv": "csv",
    ".html": "html",
    ".htm": "html",
}

_SOURCE_CONTENT_TYPES: dict[str, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain; charset=utf-8",
    "markdown": "text/markdown; charset=utf-8",
    "csv": "text/csv; charset=utf-8",
    "html": "text/html; charset=utf-8",
    "url": "text/html; charset=utf-8",
    "website": "text/html; charset=utf-8",
    "faq": "text/plain; charset=utf-8",
    "manual": "text/plain; charset=utf-8",
}

ALLOWED_URL_CONTENT_TYPES: frozenset[str] = frozenset(
    {
        "text/html",
        "application/xhtml+xml",
        "text/plain",
        "text/markdown",
        "text/x-markdown",
        "text/csv",
        "application/csv",
    }
)

_REDIRECT_STATUS_CODES = frozenset({301, 302, 303, 307, 308})
_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


class ExtractionError(ValueError):
    """Structured error raised when document extraction or validation fails."""

    def __init__(self, message: str, *, error_code: str = "extraction_failed") -> None:
        super().__init__(message)
        self.error_code = error_code


class UrlFetchBlockedError(ExtractionError):
    """Raised when SSRF, redirect, or content-policy rules block URL fetching."""

    def __init__(self, message: str, *, error_code: str = "url_blocked") -> None:
        super().__init__(message, error_code=error_code)


class UrlFetchFailedError(ExtractionError):
    """Raised when a valid public URL fails due to HTTP/network issues."""

    def __init__(self, message: str, *, error_code: str = "url_fetch_failed") -> None:
        super().__init__(message, error_code=error_code)


@dataclass(frozen=True)
class UrlFetchResult:
    """Result of SSRF-hardened URL acquisition."""

    initial_url: str
    final_url: str
    content_type: str
    status_code: int
    raw_bytes: bytes
    fetched_at: datetime
    redirect_count: int


@dataclass(frozen=True)
class ExtractionOutput:
    """Normalized structural extraction result ready for deterministic chunking."""

    sections: list[ExtractedSection]
    normalized_text: str
    excerpt: str
    title: str | None
    content_type: str
    char_count: int
    metadata: dict[str, Any] = field(default_factory=dict)


def detect_upload_source_type(filename: str) -> str:
    """Resolve uploaded file extension into canonical source_type."""
    suffix = Path(filename.strip()).suffix.lower()
    if suffix not in _EXT_SOURCE_TYPES:
        allowed = ", ".join(sorted(_EXT_SOURCE_TYPES))
        raise ExtractionError(
            f"Unsupported file extension '{suffix or 'none'}'. Supported: {allowed}.",
            error_code="unsupported_format",
        )
    return _EXT_SOURCE_TYPES[suffix]


def infer_content_type(source_type: str, explicit_content_type: str | None = None) -> str:
    """Return canonical MIME content_type string for a document."""
    if explicit_content_type and explicit_content_type.strip():
        return explicit_content_type.strip().split(";")[0].lower()
    return _SOURCE_CONTENT_TYPES.get(source_type.lower(), "text/plain; charset=utf-8")


def _validate_url_and_credentials(raw_url: str, *, resolve_dns: bool) -> str:
    parsed = urlsplit(raw_url.strip())
    if parsed.username or parsed.password:
        raise UrlFetchBlockedError(
            "Embedded URL credentials are not allowed.",
            error_code="ssrf_blocked",
        )
    try:
        return validate_public_website_url(raw_url, resolve_dns=resolve_dns)
    except (ValueError, AppError) as exc:
        raise UrlFetchBlockedError(str(exc), error_code="ssrf_blocked") from exc


async def fetch_public_url_safely(
    raw_url: str,
    *,
    timeout_seconds: float = 10.0,
    max_bytes: int = 2_097_152,
    max_redirects: int = 5,
    resolve_dns: bool = True,
    transport: httpx.AsyncBaseTransport | None = None,
) -> UrlFetchResult:
    """Fetch a public HTTP/HTTPS URL validating every redirect target against SSRF."""
    initial_url = _validate_url_and_credentials(raw_url, resolve_dns=resolve_dns)
    current_url = initial_url
    redirects = 0

    client_kwargs: dict[str, Any] = {
        "follow_redirects": False,
        "timeout": httpx.Timeout(timeout_seconds),
        "headers": {
            "User-Agent": "SupportGPT-KnowledgeCrawler/1.0 (+https://supportgpt.local)",
            "Accept": "text/html,text/plain,text/markdown,text/csv;q=0.9,*/*;q=0.1",
        },
    }
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:
        while True:
            try:
                async with client.stream("GET", current_url) as response:
                    if response.status_code in _REDIRECT_STATUS_CODES:
                        location = response.headers.get("location")
                        if not location:
                            raise UrlFetchFailedError(
                                "Redirect response missing Location header.",
                                error_code="invalid_redirect",
                            )
                        redirects += 1
                        if redirects > max_redirects:
                            raise UrlFetchBlockedError(
                                f"Too many HTTP redirects (>{max_redirects}) while fetching URL.",
                                error_code="too_many_redirects",
                            )
                        next_url = urljoin(current_url, location)
                        current_url = _validate_url_and_credentials(
                            next_url,
                            resolve_dns=resolve_dns,
                        )
                        continue

                    if response.status_code >= 400:
                        raise UrlFetchFailedError(
                            f"Remote server returned HTTP {response.status_code}.",
                            error_code=f"http_{response.status_code}",
                        )

                    raw_ct = response.headers.get("content-type", "")
                    media_type = raw_ct.split(";")[0].strip().lower()
                    if media_type not in ALLOWED_URL_CONTENT_TYPES:
                        raise UrlFetchBlockedError(
                            f"Unsupported URL content-type '{media_type or 'missing'}'.",
                            error_code="unsupported_content_type",
                        )

                    content_len_hdr = response.headers.get("content-length")
                    if content_len_hdr:
                        try:
                            if int(content_len_hdr) > max_bytes:
                                raise UrlFetchBlockedError(
                                    f"URL response exceeds maximum allowed size ({max_bytes} B).",
                                    error_code="payload_too_large",
                                )
                        except ValueError:
                            pass

                    buffer = bytearray()
                    async for chunk in response.aiter_bytes(chunk_size=16_384):
                        buffer.extend(chunk)
                        if len(buffer) > max_bytes:
                            raise UrlFetchBlockedError(
                                f"URL response stream exceeds max size ({max_bytes} B).",
                                error_code="payload_too_large",
                            )

                    return UrlFetchResult(
                        initial_url=initial_url,
                        final_url=str(response.url) if response.url else current_url,
                        content_type=media_type,
                        status_code=response.status_code,
                        raw_bytes=bytes(buffer),
                        fetched_at=datetime.now(UTC),
                        redirect_count=redirects,
                    )
            except (UrlFetchBlockedError, UrlFetchFailedError):
                raise
            except httpx.TimeoutException as exc:
                raise UrlFetchFailedError(
                    "Timed out waiting for remote URL response.",
                    error_code="url_timeout",
                ) from exc
            except httpx.HTTPError as exc:
                raise UrlFetchFailedError(
                    f"HTTP error while fetching remote URL: {type(exc).__name__}.",
                    error_code="url_network_error",
                ) from exc


def _decode_utf8_text(raw_bytes: bytes) -> str:
    if b"\x00" in raw_bytes[:4096]:
        raise ExtractionError(
            "Binary null bytes detected inside text document.",
            error_code="corrupted_document",
        )
    try:
        return raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ExtractionError(
            "Document is not valid UTF-8 encoded text.",
            error_code="decoding_error",
        ) from exc


def _extract_pdf_sections(raw_bytes: bytes, doc_title: str | None) -> ExtractionOutput:
    if not raw_bytes:
        raise ExtractionError("Uploaded PDF file is empty.", error_code="empty_content")
    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise ExtractionError(
            "PDF file is corrupted or unreadable.",
            error_code="corrupted_document",
        ) from exc

    if reader.is_encrypted:
        raise ExtractionError(
            "Encrypted or password-protected PDF documents cannot be ingested.",
            error_code="encrypted_document",
        )

    sections: list[ExtractedSection] = []
    label = doc_title or "Document"
    for page_idx, page in enumerate(reader.pages, start=1):
        try:
            page_text = normalize_extracted_text(page.extract_text() or "")
        except Exception as exc:
            raise ExtractionError(
                f"Failed extracting text from PDF page {page_idx}.",
                error_code="corrupted_document",
            ) from exc
        if page_text:
            sections.append(
                ExtractedSection(
                    text=page_text,
                    heading_path=f"{label} > Page {page_idx}",
                    section_title=f"Page {page_idx}",
                    page_number=page_idx,
                )
            )

    if not sections:
        raise ExtractionError(
            "PDF contains no extractable text (it may be scanned or image-only).",
            error_code="empty_content",
        )

    full_text = "\n\n".join(s.text for s in sections)
    return ExtractionOutput(
        sections=sections,
        normalized_text=full_text,
        excerpt=full_text[:1500],
        title=doc_title,
        content_type="application/pdf",
        char_count=len(full_text),
        metadata={"page_count": len(reader.pages), "extracted_pages": len(sections)},
    )


def _heading_level(style_name: str | None) -> int | None:
    if not style_name:
        return None
    normalized = style_name.strip().lower()
    if normalized.startswith("heading "):
        suffix = normalized.replace("heading ", "").strip()
        if suffix.isdigit():
            return max(1, min(6, int(suffix)))
    if normalized == "title":
        return 1
    return None


def _extract_docx_sections(raw_bytes: bytes, doc_title: str | None) -> ExtractionOutput:
    if not raw_bytes:
        raise ExtractionError("Uploaded DOCX file is empty.", error_code="empty_content")
    try:
        document = docx.Document(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise ExtractionError(
            "DOCX file is corrupted or unreadable.",
            error_code="corrupted_document",
        ) from exc

    sections: list[ExtractedSection] = []
    heading_stack: list[tuple[int, str]] = []
    buffer: list[str] = []

    def _current_heading_info() -> tuple[str | None, str | None]:
        if not heading_stack:
            return (doc_title, doc_title)
        path = " > ".join(item[1] for item in heading_stack)
        return (path, heading_stack[-1][1])

    def _flush() -> None:
        if not buffer:
            return
        joined = normalize_extracted_text("\n\n".join(buffer))
        buffer.clear()
        if joined:
            path, title = _current_heading_info()
            sections.append(
                ExtractedSection(text=joined, heading_path=path, section_title=title)
            )

    for child in document.element.body.iterchildren():
        if isinstance(child, CT_P):
            para = Paragraph(child, document)
            text = normalize_extracted_text(para.text)
            if not text:
                continue
            level = _heading_level(para.style.name if para.style else None)
            if level is not None:
                _flush()
                heading_stack = [item for item in heading_stack if item[0] < level]
                heading_stack.append((level, text))
                buffer.append(text)
            else:
                buffer.append(text)
        elif isinstance(child, CT_Tbl):
            table = Table(child, document)
            for row in table.rows:
                cells = [normalize_extracted_text(c.text) for c in row.cells]
                row_text = " | ".join(c for c in cells if c)
                if row_text:
                    buffer.append(row_text)

    _flush()
    if not sections:
        raise ExtractionError(
            "DOCX document contains no extractable text.",
            error_code="empty_content",
        )

    full_text = "\n\n".join(s.text for s in sections)
    return ExtractionOutput(
        sections=sections,
        normalized_text=full_text,
        excerpt=full_text[:1500],
        title=doc_title or (heading_stack[0][1] if heading_stack else None),
        content_type=_SOURCE_CONTENT_TYPES["docx"],
        char_count=len(full_text),
        metadata={"section_count": len(sections)},
    )


def _strip_frontmatter(raw_text: str) -> tuple[str, str | None]:
    lines = raw_text.splitlines()
    if len(lines) >= 3 and lines[0].strip() == "---":
        for idx in range(1, min(len(lines), 40)):
            if lines[idx].strip() == "---":
                fm_title: str | None = None
                for fm_line in lines[1:idx]:
                    if fm_line.lower().startswith("title:"):
                        fm_title = fm_line.split(":", 1)[1].strip().strip("'\"") or None
                        break
                return ("\n".join(lines[idx + 1 :]), fm_title)
    return (raw_text, None)


def _extract_markdown_sections(raw_bytes: bytes, doc_title: str | None) -> ExtractionOutput:
    raw_text = _decode_utf8_text(raw_bytes)
    body, fm_title = _strip_frontmatter(raw_text)
    effective_title = doc_title or fm_title

    sections: list[ExtractedSection] = []
    heading_stack: list[tuple[int, str]] = []
    buffer: list[str] = []
    in_fence = False

    def _flush() -> None:
        if not buffer:
            return
        joined = normalize_extracted_text("\n".join(buffer))
        buffer.clear()
        if joined:
            path = " > ".join(h[1] for h in heading_stack) if heading_stack else effective_title
            sec_title = heading_stack[-1][1] if heading_stack else effective_title
            sections.append(
                ExtractedSection(text=joined, heading_path=path, section_title=sec_title)
            )

    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            buffer.append(line)
            continue
        if not in_fence:
            match = _MD_HEADING_RE.match(stripped)
            if match:
                _flush()
                level = len(match.group(1))
                heading_text = match.group(2).strip()
                heading_stack = [item for item in heading_stack if item[0] < level]
                heading_stack.append((level, heading_text))
                if not effective_title and level == 1:
                    effective_title = heading_text
                buffer.append(heading_text)
                continue
        buffer.append(line)

    _flush()
    if not sections:
        raise ExtractionError("Markdown document contains no text.", error_code="empty_content")

    full_text = "\n\n".join(s.text for s in sections)
    return ExtractionOutput(
        sections=sections,
        normalized_text=full_text,
        excerpt=full_text[:1500],
        title=effective_title,
        content_type="text/markdown; charset=utf-8",
        char_count=len(full_text),
        metadata={"section_count": len(sections)},
    )


class _StructuredHTMLParser(HTMLParser):
    """Strip unsafe/chrome HTML tags and emit heading-aware sections."""

    _SKIP_TAGS = frozenset(
        {"script", "style", "noscript", "svg", "nav", "footer", "aside", "template", "iframe"}
    )
    _BLOCK_TAGS = frozenset(
        {"p", "div", "section", "article", "li", "tr", "blockquote", "pre", "br", "hr"}
    )

    def __init__(self, default_title: str | None) -> None:
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.in_title = False
        self.active_heading_level: int | None = None
        self.heading_buf: list[str] = []
        self.title_buf: list[str] = []
        self.default_title = default_title
        self.heading_stack: list[tuple[int, str]] = []
        self.buffer: list[str] = []
        self.sections: list[ExtractedSection] = []

    def _flush_section(self) -> None:
        raw = "".join(self.buffer)
        self.buffer.clear()
        cleaned = normalize_extracted_text(raw)
        if cleaned:
            path = (
                " > ".join(item[1] for item in self.heading_stack)
                if self.heading_stack
                else self.extracted_title
            )
            title = self.heading_stack[-1][1] if self.heading_stack else self.extracted_title
            self.sections.append(
                ExtractedSection(text=cleaned, heading_path=path, section_title=title)
            )

    @property
    def extracted_title(self) -> str | None:
        title_str = normalize_extracted_text("".join(self.title_buf))
        return title_str or self.default_title

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in self._SKIP_TAGS:
            self.skip_depth += 1
            return
        if self.skip_depth > 0:
            return
        if lower == "title":
            self.in_title = True
            return
        if len(lower) == 2 and lower.startswith("h") and lower[1] in "123456":
            self._flush_section()
            self.active_heading_level = int(lower[1])
            self.heading_buf.clear()
            return
        if lower in self._BLOCK_TAGS:
            self.buffer.append("\n\n")
        elif lower in {"td", "th"}:
            self.buffer.append(" | ")

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in self._SKIP_TAGS:
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if self.skip_depth > 0:
            return
        if lower == "title":
            self.in_title = False
            return
        if (
            self.active_heading_level is not None
            and len(lower) == 2
            and lower.startswith("h")
            and lower[1] in "123456"
        ):
            heading_text = normalize_extracted_text("".join(self.heading_buf))
            level = self.active_heading_level
            self.active_heading_level = None
            self.heading_buf.clear()
            if heading_text:
                self.heading_stack = [item for item in self.heading_stack if item[0] < level]
                self.heading_stack.append((level, heading_text))
                self.buffer.append(f"{heading_text}\n\n")
            return
        if lower in self._BLOCK_TAGS:
            self.buffer.append("\n\n")

    def handle_data(self, data: str) -> None:
        if self.skip_depth > 0:
            return
        if self.in_title:
            self.title_buf.append(data)
            return
        if self.active_heading_level is not None:
            self.heading_buf.append(data)
            return
        self.buffer.append(data)

    def finalize(self) -> tuple[list[ExtractedSection], str | None]:
        self._flush_section()
        return (self.sections, self.extracted_title)


def _extract_html_sections(raw_bytes: bytes, doc_title: str | None) -> ExtractionOutput:
    raw_text = _decode_utf8_text(raw_bytes)
    parser = _StructuredHTMLParser(default_title=doc_title)
    parser.feed(raw_text)
    parser.close()
    sections, resolved_title = parser.finalize()
    if not sections:
        raise ExtractionError(
            "HTML document contains no extractable text after removing markup.",
            error_code="empty_content",
        )
    full_text = "\n\n".join(s.text for s in sections)
    return ExtractionOutput(
        sections=sections,
        normalized_text=full_text,
        excerpt=full_text[:1500],
        title=resolved_title,
        content_type="text/html; charset=utf-8",
        char_count=len(full_text),
        metadata={"section_count": len(sections)},
    )


def _extract_csv_sections(raw_bytes: bytes, doc_title: str | None) -> ExtractionOutput:
    raw_text = _decode_utf8_text(raw_bytes)
    reader = csv.reader(io.StringIO(raw_text))
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        raise ExtractionError("CSV document contains no rows.", error_code="empty_content")

    headers = [normalize_extracted_text(h) or f"col_{idx + 1}" for idx, h in enumerate(rows[0])]
    records: list[str] = []
    data_rows = rows[1:] if len(rows) > 1 else rows
    for row in data_rows:
        pairs = [
            f"{headers[idx] if idx < len(headers) else f'col_{idx + 1}'}: {val.strip()}"
            for idx, val in enumerate(row)
            if val.strip()
        ]
        if pairs:
            records.append(" | ".join(pairs))

    if not records:
        raise ExtractionError(
            "CSV document has no non-empty data cells.",
            error_code="empty_content",
        )

    full_text = "\n\n".join(records)
    return ExtractionOutput(
        sections=[
            ExtractedSection(
                text=full_text,
                heading_path=doc_title or "CSV Dataset",
                section_title=doc_title or "CSV Dataset",
            )
        ],
        normalized_text=full_text,
        excerpt=full_text[:1500],
        title=doc_title,
        content_type="text/csv; charset=utf-8",
        char_count=len(full_text),
        metadata={"row_count": len(data_rows)},
    )


def _extract_plain_text_sections(
    raw_bytes: bytes,
    doc_title: str | None,
    *,
    content_type: str,
) -> ExtractionOutput:
    raw_text = _decode_utf8_text(raw_bytes)
    normalized = normalize_extracted_text(raw_text)
    if not normalized:
        raise ExtractionError("Text document is empty.", error_code="empty_content")

    return ExtractionOutput(
        sections=[
            ExtractedSection(
                text=normalized,
                heading_path=doc_title,
                section_title=doc_title,
            )
        ],
        normalized_text=normalized,
        excerpt=normalized[:1500],
        title=doc_title,
        content_type=content_type,
        char_count=len(normalized),
        metadata={},
    )


def extract_knowledge_content(
    *,
    source_type: str,
    raw_bytes: bytes,
    title: str | None = None,
    content_type: str | None = None,
) -> ExtractionOutput:
    """Extract normalized structural sections from uploaded bytes or fetched URL payload."""
    normalized_type = source_type.strip().lower()
    inferred_ct = infer_content_type(normalized_type, content_type)

    if normalized_type == "pdf":
        return _extract_pdf_sections(raw_bytes, title)
    if normalized_type == "docx":
        return _extract_docx_sections(raw_bytes, title)
    if normalized_type == "markdown" or "markdown" in inferred_ct:
        return _extract_markdown_sections(raw_bytes, title)
    if normalized_type == "html" or "html" in inferred_ct:
        return _extract_html_sections(raw_bytes, title)
    if normalized_type == "csv" or "csv" in inferred_ct:
        return _extract_csv_sections(raw_bytes, title)
    if normalized_type in {"txt", "text", "faq", "manual", "url", "website"}:
        return _extract_plain_text_sections(raw_bytes, title, content_type=inferred_ct)

    raise ExtractionError(
        f"Unsupported knowledge source_type '{source_type}'.",
        error_code="unsupported_format",
    )


def save_extracted_text_artifact(
    settings: Settings,
    *,
    organization_id: UUID,
    document_id: UUID,
    document_version: int,
    normalized_text: str,
) -> str:
    """Persist normalized extracted text under org-scoped storage outside SQL blobs."""
    root = Path(settings.KNOWLEDGE_STORAGE_DIR).resolve()
    target_dir = (root / str(organization_id) / "extracted").resolve()
    if root not in target_dir.parents and target_dir != root:
        raise ValueError("Invalid knowledge extracted storage path.")
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = (target_dir / f"{document_id}_v{document_version}.txt").resolve()
    target_path.write_text(normalized_text, encoding="utf-8")
    return str(target_path)
