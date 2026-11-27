"""Unit tests for deterministic heading- and paragraph-aware knowledge chunking."""

from __future__ import annotations

from uuid import UUID

from app.services.knowledge_chunker import (
    ChunkingConfig,
    ExtractedSection,
    chunk_sections,
    compute_stable_chunk_id,
    normalize_extracted_text,
)

ORG_ID = UUID("11111111-1111-1111-1111-111111111111")
DOC_ID = UUID("22222222-2222-2222-2222-222222222222")


def test_chunker_empty_and_whitespace_sections_return_empty() -> None:
    chunks = chunk_sections(
        [
            ExtractedSection(text=""),
            ExtractedSection(text="   \n\t\r\n   "),
        ],
        organization_id=ORG_ID,
        document_id=DOC_ID,
    )
    assert chunks == []


def test_chunker_preserves_short_document_as_single_chunk() -> None:
    chunks = chunk_sections(
        [
            ExtractedSection(
                text="Password reset links expire after 15 minutes.",
                heading_path="Authentication > Reset",
                section_title="Reset",
                page_number=1,
            )
        ],
        organization_id=ORG_ID,
        document_id=DOC_ID,
        config=ChunkingConfig(chunk_size=900, chunk_overlap=120, min_chunk_chars=40),
    )
    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.chunk_index == 0
    assert chunk.chunk_text == "Password reset links expire after 15 minutes."
    assert chunk.heading_path == "Authentication > Reset"
    assert chunk.section_title == "Reset"
    assert chunk.page_number == 1
    assert chunk.start_char == 0
    assert chunk.end_char == len(chunk.chunk_text)


def test_chunker_packs_paragraphs_and_preserves_section_boundaries() -> None:
    sections = [
        ExtractedSection(
            text="First SLA response happens in 15 minutes.\n\nSecond escalation runs at 4 hours.",
            heading_path="SLA > Enterprise",
            section_title="Enterprise",
            page_number=2,
        ),
        ExtractedSection(
            text="Refund requests within 30 days go to billing operations.",
            heading_path="Billing > Refunds",
            section_title="Refunds",
            page_number=3,
        ),
    ]
    chunks = chunk_sections(
        sections,
        organization_id=ORG_ID,
        document_id=DOC_ID,
        config=ChunkingConfig(chunk_size=500, chunk_overlap=80),
    )
    assert len(chunks) == 2
    assert chunks[0].heading_path == "SLA > Enterprise"
    assert chunks[0].page_number == 2
    assert "First SLA" in chunks[0].chunk_text
    assert "Second escalation" in chunks[0].chunk_text
    assert chunks[1].heading_path == "Billing > Refunds"
    assert chunks[1].page_number == 3
    assert chunks[1].start_char > chunks[0].end_char


def test_chunker_splits_oversized_paragraph_without_cutting_words() -> None:
    words = [f"policyword{i:03d}" for i in range(60)]
    long_para = " ".join(words)
    chunks = chunk_sections(
        [ExtractedSection(text=long_para, heading_path="Policies")],
        organization_id=ORG_ID,
        document_id=DOC_ID,
        config=ChunkingConfig(chunk_size=140, chunk_overlap=30),
    )
    assert len(chunks) >= 4
    for chunk in chunks:
        assert len(chunk.chunk_text) <= 140
        assert not chunk.chunk_text.startswith("policyword") or chunk.chunk_text.split()[0] in words
        for token in chunk.chunk_text.split():
            assert token in words, f"Token cut mid-word: {token}"


def test_chunker_handles_unbreakable_token_without_infinite_loop() -> None:
    token = "X" * 520
    chunks = chunk_sections(
        [ExtractedSection(text=token)],
        organization_id=ORG_ID,
        document_id=DOC_ID,
        config=ChunkingConfig(chunk_size=150, chunk_overlap=40),
    )
    assert len(chunks) >= 4
    assert all(1 <= len(c.chunk_text) <= 150 for c in chunks)
    assert chunks[0].chunk_text == "X" * 150


def test_chunker_applies_deterministic_overlap_when_paragraphs_overflow() -> None:
    p1 = "Alpha billing grace period gives enterprise customers fourteen days."
    p2 = "Beta enterprise invoices are generated on the first calendar day monthly."
    chunks = chunk_sections(
        [ExtractedSection(text=f"{p1}\n\n{p2}")],
        organization_id=ORG_ID,
        document_id=DOC_ID,
        config=ChunkingConfig(chunk_size=110, chunk_overlap=35),
    )
    assert len(chunks) == 2
    assert p1 in chunks[0].chunk_text
    assert p2 in chunks[1].chunk_text
    # Tail words from chunk 0 overlap cleanly into chunk 1 when combined fits <= 110
    assert "days." in chunks[1].chunk_text


def test_chunker_is_deterministic_and_stable_id_changes_with_version() -> None:
    sections = [
        ExtractedSection(
            text="Enable SAML SSO from Workspace Settings > Security.",
            heading_path="Security > SSO",
            section_title="SSO",
        )
    ]
    run1 = chunk_sections(sections, organization_id=ORG_ID, document_id=DOC_ID, document_version=1)
    run2 = chunk_sections(sections, organization_id=ORG_ID, document_id=DOC_ID, document_version=1)
    run_v2 = chunk_sections(
        sections, organization_id=ORG_ID, document_id=DOC_ID, document_version=2
    )

    assert len(run1) == 1
    assert run1[0].stable_chunk_id == run2[0].stable_chunk_id
    assert run1[0].content_hash == run2[0].content_hash
    assert run1[0].stable_chunk_id != run_v2[0].stable_chunk_id
    assert UUID(run1[0].stable_chunk_id)
    assert (
        compute_stable_chunk_id(
            organization_id=ORG_ID,
            document_id=DOC_ID,
            document_version=1,
            chunk_index=0,
            content_hash=run1[0].content_hash,
        )
        == run1[0].stable_chunk_id
    )


def test_normalize_and_chunk_handles_unicode_and_excess_whitespace() -> None:
    raw = "Café   Policy — Tier 1\r\n\r\n\r\nSupport responds in 東京 (Tokyo) \x0024/7."
    normalized = normalize_extracted_text(raw)
    assert "\x00" not in normalized
    assert "\n\n\n" not in normalized
    chunks = chunk_sections(
        [ExtractedSection(text=normalized, heading_path="Global Support")],
        organization_id=ORG_ID,
        document_id=DOC_ID,
    )
    assert len(chunks) == 1
    assert "Café Policy — Tier 1" in chunks[0].chunk_text
    assert "東京 (Tokyo) 24/7." in chunks[0].chunk_text
    assert chunks[0].token_count >= 8
