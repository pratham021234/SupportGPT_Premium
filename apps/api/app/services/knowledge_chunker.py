"""Deterministic heading- and paragraph-aware chunker for SupportGPT knowledge RAG."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

_MULTISPACE_RE = re.compile(r"[ \t\f\v]+")
_MULTINEWLINE_RE = re.compile(r"\n{3,}")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class ChunkingConfig:
    """Bounded deterministic chunking configuration."""

    chunk_size: int = 900
    chunk_overlap: int = 120
    min_chunk_chars: int = 40
    embedding_version: str = "gemini-embedding-001:v1"

    def normalized(self) -> ChunkingConfig:
        """Clamp config bounds so overlap is strictly smaller than chunk size."""
        size = max(100, self.chunk_size)
        overlap = max(0, min(self.chunk_overlap, size // 2))
        min_chars = max(1, min(self.min_chunk_chars, size))
        return ChunkingConfig(
            chunk_size=size,
            chunk_overlap=overlap,
            min_chunk_chars=min_chars,
            embedding_version=self.embedding_version,
        )


@dataclass(frozen=True)
class ExtractedSection:
    """Normalized structural section produced by a document extractor."""

    text: str
    heading_path: str | None = None
    section_title: str | None = None
    page_number: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class GeneratedChunk:
    """Deterministic chunk ready for PostgreSQL persistence and vector indexing."""

    chunk_index: int
    stable_chunk_id: str
    chunk_text: str
    content_hash: str
    token_count: int
    char_count: int
    start_char: int
    end_char: int
    heading_path: str | None
    section_title: str | None
    page_number: int | None
    chunk_metadata: dict[str, Any] = field(default_factory=dict)


def normalize_extracted_text(text: str) -> str:
    """Normalize line endings and whitespace while preserving paragraph boundaries."""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    lines = [_MULTISPACE_RE.sub(" ", line).strip() for line in cleaned.split("\n")]
    joined = "\n".join(lines).strip()
    return _MULTINEWLINE_RE.sub("\n\n", joined)


def sha256_text(text: str) -> str:
    """Return canonical UTF-8 SHA-256 hex digest."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def estimate_token_count(text: str) -> int:
    """Conservative word/character-aware token count estimate without external tokenizers."""
    words = len(text.split())
    char_est = math.ceil(len(text) / 4)
    return max(1, max(words, char_est))


def compute_stable_chunk_id(
    *,
    organization_id: UUID | str,
    document_id: UUID | str,
    document_version: int,
    chunk_index: int,
    content_hash: str,
) -> str:
    """Compute a deterministic UUIDv5 usable in Postgres AND as Qdrant point UUID."""
    seed = (
        f"sgpt-chunk:{organization_id}:{document_id}:"
        f"{document_version}:{chunk_index}:{content_hash}"
    )
    return str(uuid5(NAMESPACE_URL, seed))


def _split_long_token(token: str, chunk_size: int, overlap: int) -> list[str]:
    """Slice a single unbreakable token without ever looping or losing characters."""
    if len(token) <= chunk_size:
        return [token]
    slices: list[str] = []
    step = max(1, chunk_size - overlap)
    start = 0
    while start < len(token):
        end = min(len(token), start + chunk_size)
        slices.append(token[start:end])
        if end >= len(token):
            break
        start += step
    return slices


def _split_oversized_block(block: str, chunk_size: int, overlap: int) -> list[str]:
    """Split a paragraph above chunk_size on sentence boundaries, then words."""
    if len(block) <= chunk_size:
        return [block]

    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(block) if s.strip()]
    units: list[str] = []
    for sentence in sentences:
        if len(sentence) <= chunk_size:
            units.append(sentence)
            continue
        words = sentence.split(" ")
        current = ""
        for word in words:
            if not word:
                continue
            if len(word) > chunk_size:
                if current:
                    units.append(current)
                    current = ""
                units.extend(_split_long_token(word, chunk_size, overlap))
                continue
            candidate = word if not current else f"{current} {word}"
            if len(candidate) <= chunk_size:
                current = candidate
            else:
                units.append(current)
                current = word
        if current:
            units.append(current)

    return _pack_units_with_overlap(units, separator=" ", chunk_size=chunk_size, overlap=overlap)


def _word_safe_overlap_tail(text: str, overlap: int) -> str:
    """Take at most `overlap` trailing characters aligned to a word/paragraph boundary."""
    if overlap <= 0 or len(text) <= overlap:
        return ""
    candidate = text[-overlap:]
    first_space = candidate.find(" ")
    first_newline = candidate.find("\n")
    cuts = [idx for idx in (first_space, first_newline) if idx > 0]
    if cuts:
        cut = min(cuts)
        tail = candidate[cut:].strip()
        if tail:
            return tail
    return candidate.strip()


def _pack_units_with_overlap(
    units: list[str],
    *,
    separator: str,
    chunk_size: int,
    overlap: int,
) -> list[str]:
    """Pack text units <= chunk_size while optionally carrying clean overlap tails."""
    if not units:
        return []
    chunks: list[str] = []
    current = ""
    for unit in units:
        piece = unit.strip()
        if not piece:
            continue
        if not current:
            current = piece
            continue
        candidate = f"{current}{separator}{piece}"
        if len(candidate) <= chunk_size:
            current = candidate
            continue

        chunks.append(current)
        tail = _word_safe_overlap_tail(current, overlap)
        if tail and len(f"{tail}{separator}{piece}") <= chunk_size:
            current = f"{tail}{separator}{piece}"
        else:
            current = piece

    if current:
        chunks.append(current)
    return chunks


def chunk_sections(
    sections: list[ExtractedSection],
    *,
    organization_id: UUID | str,
    document_id: UUID | str,
    document_version: int = 1,
    config: ChunkingConfig | None = None,
) -> list[GeneratedChunk]:
    """Chunk normalized sections into deterministic chunks preserving provenance."""
    cfg = (config or ChunkingConfig()).normalized()
    raw_items: list[tuple[str, ExtractedSection]] = []

    for section in sections:
        normalized = normalize_extracted_text(section.text)
        if not normalized:
            continue
        paragraphs = [p.strip() for p in normalized.split("\n\n") if p.strip()]
        units: list[str] = []
        for para in paragraphs:
            if len(para) <= cfg.chunk_size:
                units.append(para)
            else:
                units.extend(
                    _split_oversized_block(para, cfg.chunk_size, cfg.chunk_overlap),
                )
        packed = _pack_units_with_overlap(
            units,
            separator="\n\n",
            chunk_size=cfg.chunk_size,
            overlap=cfg.chunk_overlap,
        )
        for chunk_str in packed:
            raw_items.append((chunk_str, section))

    if not raw_items:
        return []

    generated: list[GeneratedChunk] = []
    cursor = 0
    for idx, (chunk_str, section) in enumerate(raw_items):
        start_char = cursor
        end_char = start_char + len(chunk_str)
        cursor = end_char + 2
        content_hash = sha256_text(chunk_str)
        stable_id = compute_stable_chunk_id(
            organization_id=organization_id,
            document_id=document_id,
            document_version=document_version,
            chunk_index=idx,
            content_hash=content_hash,
        )
        meta: dict[str, Any] = dict(section.metadata)
        if cfg.embedding_version:
            meta.setdefault("embedding_version", cfg.embedding_version)
        generated.append(
            GeneratedChunk(
                chunk_index=idx,
                stable_chunk_id=stable_id,
                chunk_text=chunk_str,
                content_hash=content_hash,
                token_count=estimate_token_count(chunk_str),
                char_count=len(chunk_str),
                start_char=start_char,
                end_char=end_char,
                heading_path=section.heading_path,
                section_title=section.section_title,
                page_number=section.page_number,
                chunk_metadata=meta,
            )
        )
    return generated
