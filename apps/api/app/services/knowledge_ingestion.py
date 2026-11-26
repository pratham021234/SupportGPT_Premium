"""Modular, tenant-safe knowledge source validation, storage, parsing, and dependency status."""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

import docx
from fastapi import status
from pypdf import PdfReader

from app.core.config import Settings
from app.core.exceptions import AppError
from app.db.redis import check_redis_health
from app.integrations.vector.qdrant import QdrantHealthClient

KnowledgeSourceType = Literal["pdf", "docx", "txt", "markdown", "csv", "website", "faq"]

_EXT_TO_SOURCE_TYPE: dict[str, KnowledgeSourceType] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".txt": "txt",
    ".md": "markdown",
    ".markdown": "markdown",
    ".csv": "csv",
}

_ALLOWED_MIME_PREFIXES: dict[KnowledgeSourceType, tuple[str, ...]] = {
    "pdf": ("application/pdf", "application/octet-stream"),
    "docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    ),
    "txt": ("text/plain", "application/octet-stream"),
    "markdown": ("text/markdown", "text/x-markdown", "text/plain", "application/octet-stream"),
    "csv": ("text/csv", "application/csv", "text/plain", "application/octet-stream"),
    "website": (),
    "faq": (),
}


@dataclass(frozen=True, slots=True)
class ParsedChunk:
    """Extracted document chunk prepared for storage traceability."""

    title: str
    chunk_index: int
    content_text: str
    content_hash: str
    token_estimate: int


@dataclass(frozen=True, slots=True)
class IngestionDependencyReport:
    """Honest runtime status of Redis/Celery async worker and Qdrant vector DB."""

    redis_status: str
    qdrant_status: str
    async_worker_available: bool
    vector_index_available: bool
    message: str


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sanitize_filename(filename: str) -> str:
    """Strip directory components and reject unsafe or empty filenames."""
    base = Path(filename.replace("\\", "/")).name.strip()
    if not base or base in {".", ".."} or ".." in base:
        raise AppError(
            "Invalid filename supplied.",
            code="invalid_filename",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return base[:240]


def detect_file_source_type(
    filename: str, content_type: str | None
) -> tuple[KnowledgeSourceType, str]:
    """Validate uploaded extension against allowlist and compatible MIME types."""
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    source_type = _EXT_TO_SOURCE_TYPE.get(ext)
    if source_type is None:
        raise AppError(
            "Unsupported file type. Supported formats: PDF, DOCX, TXT, Markdown, and CSV.",
            code="unsupported_file_type",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if content_type:
        normalized_mime = content_type.split(";", 1)[0].strip().lower()
        allowed = _ALLOWED_MIME_PREFIXES[source_type]
        if allowed and normalized_mime not in allowed:
            raise AppError(
                f"File MIME type '{normalized_mime}' does not match '{ext}' upload.",
                code="invalid_file_mime",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
    return source_type, safe_name


def save_uploaded_bytes(
    *,
    settings: Settings,
    organization_id: UUID,
    extension: str,
    raw_bytes: bytes,
) -> str:
    """Persist uploaded bytes safely inside an org-scoped storage directory using UUID filenames."""
    root = (
        Path(settings.KNOWLEDGE_STORAGE_DIR).resolve()
        if settings.KNOWLEDGE_STORAGE_DIR.strip()
        else (Path(__file__).resolve().parents[2] / ".storage" / "knowledge").resolve()
    )
    org_dir = (root / str(organization_id)).resolve()
    if root not in org_dir.parents and org_dir != root:
        raise AppError(
            "Invalid storage path resolution.",
            code="unsafe_storage_path",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    org_dir.mkdir(parents=True, exist_ok=True)
    safe_ext = extension.lower() if extension.lower() in _EXT_TO_SOURCE_TYPE else ".bin"
    target = (org_dir / f"{uuid4().hex}{safe_ext}").resolve()
    target.relative_to(org_dir)
    target.write_bytes(raw_bytes)
    return str(target)


def chunk_text(
    title: str, raw_text: str, *, max_chars: int = 1200, overlap: int = 150
) -> list[ParsedChunk]:
    """Split extracted plain text deterministically into bounded chunks."""
    normalized = "\n".join(line.rstrip() for line in raw_text.splitlines()).strip()
    if not normalized:
        return []
    chunks: list[ParsedChunk] = []
    start = 0
    idx = 0
    length = len(normalized)
    while start < length:
        end = min(start + max_chars, length)
        slice_text = normalized[start:end].strip()
        if slice_text:
            chunks.append(
                ParsedChunk(
                    title=title,
                    chunk_index=idx,
                    content_text=slice_text,
                    content_hash=sha256_text(slice_text),
                    token_estimate=max(1, len(slice_text) // 4),
                )
            )
            idx += 1
        if end >= length:
            break
        start = max(start + max_chars - overlap, start + 1)
    return chunks


def extract_text_from_file(
    *,
    source_type: KnowledgeSourceType,
    raw_bytes: bytes,
    title: str,
) -> tuple[list[ParsedChunk], dict[str, object]]:
    """Extract real readable text from PDF, DOCX, TXT, Markdown, or CSV bytes."""
    if not raw_bytes:
        raise AppError(
            "Uploaded file is empty.",
            code="empty_file",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    metadata: dict[str, object] = {}
    if source_type in {"txt", "markdown"}:
        if b"\x00" in raw_bytes:
            raise AppError(
                "Text or Markdown file contains invalid binary null bytes.",
                code="invalid_file_content",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        try:
            text = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise AppError(
                "Text or Markdown file must be valid UTF-8.",
                code="invalid_file_encoding",
                status_code=status.HTTP_400_BAD_REQUEST,
            ) from exc
    elif source_type == "csv":
        try:
            decoded = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise AppError(
                "CSV file must be valid UTF-8.",
                code="invalid_file_encoding",
                status_code=status.HTTP_400_BAD_REQUEST,
            ) from exc
        rows = list(csv.reader(io.StringIO(decoded)))
        metadata["row_count"] = len(rows)
        text = "\n".join(" | ".join(cell.strip() for cell in row) for row in rows[:1000] if row)
    elif source_type == "pdf":
        if not raw_bytes.startswith(b"%PDF"):
            raise AppError(
                "Uploaded file does not have a valid PDF signature.",
                code="invalid_pdf_signature",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages = [(page.extract_text() or "").strip() for page in reader.pages]
            metadata["page_count"] = len(reader.pages)
            text = "\n\n".join(p for p in pages if p)
        except Exception as exc:
            raise AppError(
                "Unable to parse PDF file contents.",
                code="invalid_pdf_content",
                status_code=status.HTTP_400_BAD_REQUEST,
            ) from exc
    elif source_type == "docx":
        try:
            document = docx.Document(io.BytesIO(raw_bytes))
            parts = [p.text.strip() for p in document.paragraphs if p.text.strip()]
            for table in document.tables:
                for row in table.rows:
                    row_text = " | ".join(c.text.strip() for c in row.cells if c.text.strip())
                    if row_text:
                        parts.append(row_text)
            metadata["paragraph_count"] = len(document.paragraphs)
            text = "\n\n".join(parts)
        except Exception as exc:
            raise AppError(
                "Unable to parse DOCX document contents.",
                code="invalid_docx_content",
                status_code=status.HTTP_400_BAD_REQUEST,
            ) from exc
    else:
        raise AppError(
            "Unsupported file extraction format.",
            code="unsupported_file_type",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    chunks = chunk_text(title, text)
    if not chunks:
        raise AppError(
            "No extractable text was found in this document.",
            code="empty_extracted_text",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    metadata["extracted_chunk_count"] = len(chunks)
    return chunks, metadata


async def inspect_ingestion_dependencies(settings: Settings) -> IngestionDependencyReport:
    """Probe Redis/Celery broker and Qdrant readiness honestly without faking status."""
    redis_res = await check_redis_health(settings)
    qdrant_res = await QdrantHealthClient(settings).check_health()

    redis_state = redis_res[0]
    qdrant_state = qdrant_res[0]
    async_ok = redis_state == "healthy"
    qdrant_ok = qdrant_state == "healthy"

    if async_ok and qdrant_ok:
        msg = "Redis worker queue and Qdrant vector store are reachable."
    else:
        unavailable: list[str] = []
        if not async_ok:
            unavailable.append(f"Redis/Celery broker ({redis_res[2] or redis_state})")
        if not qdrant_ok:
            unavailable.append(f"Qdrant vector database ({qdrant_res[2] or qdrant_state})")
        msg = (
            "Knowledge source validated and staged locally; vector indexing is pending because "
            f"{' and '.join(unavailable)} is unavailable."
        )

    return IngestionDependencyReport(
        redis_status=redis_state,
        qdrant_status=qdrant_state,
        async_worker_available=async_ok,
        vector_index_available=qdrant_ok,
        message=msg,
    )
