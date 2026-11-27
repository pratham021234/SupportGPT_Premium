"""Unit tests for extractors, SSRF-safe URL fetching, Gemini embeddings, and Qdrant store."""

from __future__ import annotations

import io
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import docx
import httpx
import pytest
from pypdf import PdfWriter
from qdrant_client import models

from app.core.config import Settings
from app.integrations.ai.embeddings import (
    EmbeddingExecutionError,
    EmbeddingUnavailableError,
    GeminiEmbeddingProvider,
    get_embedding_provider,
    inspect_embedding_readiness,
)
from app.integrations.vector.qdrant_store import QdrantVectorStore, VectorChunkRecord
from app.services.knowledge_extractors import (
    ExtractionError,
    UrlFetchBlockedError,
    extract_knowledge_content,
    fetch_public_url_safely,
)

ORG_A = UUID("11111111-1111-1111-1111-111111111111")
ORG_B = UUID("22222222-2222-2222-2222-222222222222")
COL_A = UUID("33333333-3333-3333-3333-333333333333")
SRC_A = UUID("44444444-4444-4444-4444-444444444444")
DOC_A = UUID("55555555-5555-5555-5555-555555555555")
CHK_A = UUID("66666666-6666-6666-6666-666666666666")


def _build_pdf_bytes(*, text: str | None = None, password: str | None = None) -> bytes:
    """Create a minimal valid single-page PDF using pypdf + clean content stream."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    if text:
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        font_dict = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        font_ref = writer._add_object(font_dict)
        resources = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
        )
        page[NameObject("/Resources")] = resources
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1"))
        stream_ref = writer._add_object(stream)
        page[NameObject("/Contents")] = stream_ref
    if password is not None:
        writer.encrypt(password)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_extract_pdf_valid_encrypted_empty_and_corrupted() -> None:
    valid_pdf = _build_pdf_bytes(text="Enterprise SLA guarantees 99.95 uptime.")
    out = extract_knowledge_content(
        source_type="pdf",
        raw_bytes=valid_pdf,
        title="SLA Guide",
    )
    assert out.sections[0].page_number == 1
    assert "99.95 uptime" in out.normalized_text

    encrypted_pdf = _build_pdf_bytes(text="Secret", password="secret")
    with pytest.raises(ExtractionError) as exc_enc:
        extract_knowledge_content(source_type="pdf", raw_bytes=encrypted_pdf)
    assert exc_enc.value.error_code == "encrypted_document"

    empty_pdf = _build_pdf_bytes(text=None)
    with pytest.raises(ExtractionError) as exc_empty:
        extract_knowledge_content(source_type="pdf", raw_bytes=empty_pdf)
    assert exc_empty.value.error_code == "empty_content"

    with pytest.raises(ExtractionError) as exc_corrupt:
        extract_knowledge_content(source_type="pdf", raw_bytes=b"not-a-pdf-header")
    assert exc_corrupt.value.error_code == "corrupted_document"


def test_extract_docx_headings_tables_and_corrupt_rejection() -> None:
    doc = docx.Document()
    doc.add_heading("Billing Policies", level=1)
    doc.add_paragraph("Annual contracts support ACH bank transfers.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Tier"
    table.cell(0, 1).text = "SLA"
    table.cell(1, 0).text = "Enterprise"
    table.cell(1, 1).text = "15m"
    buf = io.BytesIO()
    doc.save(buf)

    out = extract_knowledge_content(source_type="docx", raw_bytes=buf.getvalue())
    assert "Billing Policies" in out.normalized_text
    assert "ACH bank transfers" in out.normalized_text
    assert "Enterprise | 15m" in out.normalized_text
    assert out.sections[0].heading_path == "Billing Policies"

    with pytest.raises(ExtractionError) as exc_corrupt:
        extract_knowledge_content(source_type="docx", raw_bytes=b"broken-zip-bytes")
    assert exc_corrupt.value.error_code == "corrupted_document"


def test_extract_markdown_html_csv_and_txt() -> None:
    md = b"---\ntitle: Security FAQ\n---\n# Auth\n## SAML\nEnable SSO.\n```bash\n# comment\n```\n"
    md_out = extract_knowledge_content(source_type="markdown", raw_bytes=md)
    assert md_out.title == "Security FAQ"
    assert any(s.heading_path == "Auth > SAML" for s in md_out.sections)
    assert "# comment" in md_out.normalized_text

    html = (
        b"<html><head><title>Help</title><script>alert(1)</script></head>"
        b"<body><nav>Nav Skip</nav><h1>SSO Setup</h1><p>Upload XML metadata.</p>"
        b"<footer>Copyright</footer></body></html>"
    )
    html_out = extract_knowledge_content(source_type="html", raw_bytes=html)
    assert html_out.title == "Help"
    assert "alert(1)" not in html_out.normalized_text
    assert "Nav Skip" not in html_out.normalized_text
    assert "Copyright" not in html_out.normalized_text
    assert "Upload XML metadata." in html_out.normalized_text

    csv_out = extract_knowledge_content(
        source_type="csv",
        raw_bytes=b"plan,price\nPro,99\n",
        title="Pricing",
    )
    assert "plan: Pro | price: 99" in csv_out.normalized_text

    with pytest.raises(ExtractionError) as exc_bin:
        extract_knowledge_content(source_type="txt", raw_bytes=b"hello\x00world")
    assert exc_bin.value.error_code == "corrupted_document"


@pytest.mark.asyncio
async def test_fetch_public_url_safely_blocks_ssrf_redirects_types_and_size() -> None:
    with pytest.raises(UrlFetchBlockedError):
        await fetch_public_url_safely("http://127.0.0.1/admin", resolve_dns=False)

    with pytest.raises(UrlFetchBlockedError):
        await fetch_public_url_safely("http://169.254.169.254/latest/meta-data", resolve_dns=False)

    with pytest.raises(UrlFetchBlockedError):
        await fetch_public_url_safely("https://user:pass@docs.example.com/guide", resolve_dns=False)

    # Redirect targeting internal IP must be rejected before following
    def redirect_to_internal(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://127.0.0.1:8080/secret"})

    with pytest.raises(UrlFetchBlockedError):
        await fetch_public_url_safely(
            "https://docs.example.com/start",
            resolve_dns=False,
            transport=httpx.MockTransport(redirect_to_internal),
        )

    # Unsupported content-type rejected
    def binary_resp(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "application/octet-stream"},
            content=b"bin",
        )

    with pytest.raises(UrlFetchBlockedError) as exc_ct:
        await fetch_public_url_safely(
            "https://docs.example.com/file.bin",
            resolve_dns=False,
            transport=httpx.MockTransport(binary_resp),
        )
    assert exc_ct.value.error_code == "unsupported_content_type"

    # Oversized stream rejected cleanly
    def oversized_resp(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "text/plain"},
            content=b"A" * 5000,
        )

    with pytest.raises(UrlFetchBlockedError) as exc_size:
        await fetch_public_url_safely(
            "https://docs.example.com/big.txt",
            max_bytes=1024,
            resolve_dns=False,
            transport=httpx.MockTransport(oversized_resp),
        )
    assert exc_size.value.error_code == "payload_too_large"

    # Valid safe public redirect to HTML page succeeds
    def valid_redirect(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"Location": "https://docs.example.com/new"})
        return httpx.Response(
            200,
            headers={"Content-Type": "text/html; charset=utf-8"},
            content=b"<h1>Handbook</h1><p>Welcome</p>",
        )

    res = await fetch_public_url_safely(
        "https://docs.example.com/old",
        resolve_dns=False,
        transport=httpx.MockTransport(valid_redirect),
    )
    assert res.final_url == "https://docs.example.com/new"
    assert res.redirect_count == 1
    assert b"Handbook" in res.raw_bytes


@pytest.mark.asyncio
async def test_gemini_embedding_provider_never_fakes_unconfigured_and_batches_safely() -> None:
    unconfigured = Settings(
        _env_file=None,
        GEMINI_API_KEY="",
        EMBEDDING_PROVIDER="gemini",
        EMBEDDING_DIMENSIONS=64,
    )
    readiness = inspect_embedding_readiness(unconfigured)
    assert readiness.configured is False
    assert readiness.status == "unconfigured"
    with pytest.raises(EmbeddingUnavailableError):
        get_embedding_provider(unconfigured)

    calls: list[dict[str, Any]] = []
    attempts = 0

    class FakeModels:
        def embed_content(self, *, model: str, contents: list[str], config: Any) -> Any:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise RuntimeError("429 Resource Exhausted rate limit")
            calls.append({"model": model, "contents": list(contents), "config": config})
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=[0.1, 0.2, 0.3, 0.4]) for _ in contents]
            )

    provider = GeminiEmbeddingProvider(
        api_key="test-key",
        dimensions=4,
        batch_size=2,
        client=SimpleNamespace(models=FakeModels()),
    )
    batch = await provider.embed_documents(["chunk 1", "chunk 2", "chunk 3"])
    assert batch.total_inputs == 3
    assert len(batch.vectors) == 3
    assert len(calls) == 2
    assert calls[0]["config"].task_type == "RETRIEVAL_DOCUMENT"

    q_vec = await provider.embed_query("reset password")
    assert len(q_vec) == 4
    assert calls[-1]["config"].task_type == "RETRIEVAL_QUERY"

    class BadDimModels:
        def embed_content(self, *, model: str, contents: list[str], config: Any) -> Any:
            return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1, 0.2])])

    bad_provider = GeminiEmbeddingProvider(
        api_key="test-key",
        dimensions=4,
        client=SimpleNamespace(models=BadDimModels()),
    )
    with pytest.raises(EmbeddingExecutionError):
        await bad_provider.embed_query("hello")


@pytest.mark.asyncio
async def test_qdrant_vector_store_enforces_tenant_filters_upserts_and_deletes() -> None:
    upserted: list[Any] = []
    queries: list[dict[str, Any]] = []
    deletes: list[Any] = []
    payload_indexes: list[str] = []

    class FakeQdrantClient:
        def collection_exists(self, name: str) -> bool:
            return False

        def create_collection(self, **kwargs: Any) -> None:
            return None

        def create_payload_index(self, *, collection_name: str, field_name: str, **kw: Any) -> None:
            payload_indexes.append(field_name)

        def upsert(self, *, collection_name: str, points: list[Any], wait: bool) -> None:
            upserted.extend(points)

        def query_points(self, **kwargs: Any) -> Any:
            queries.append(kwargs)
            return SimpleNamespace(
                points=[
                    SimpleNamespace(
                        id=str(CHK_A),
                        score=0.91,
                        payload={"organization_id": str(ORG_A), "content": "Valid tenant A"},
                    ),
                    # Simulated defense-in-depth mismatch
                    SimpleNamespace(
                        id="leak-id",
                        score=0.99,
                        payload={"organization_id": str(ORG_B), "content": "Tenant B leak"},
                    ),
                ]
            )

        def delete(self, *, collection_name: str, points_selector: Any, wait: bool) -> None:
            deletes.append(points_selector)

    settings = Settings(_env_file=None, QDRANT_COLLECTION_PREFIX="sgpt_test")
    fake_client = FakeQdrantClient()
    store = QdrantVectorStore(settings, client=fake_client, batch_size=1)

    await store.upsert_chunks(
        ORG_A,
        [
            VectorChunkRecord(
                stable_chunk_id="00000000-0000-0000-0000-000000000001",
                chunk_id=CHK_A,
                document_id=DOC_A,
                source_id=SRC_A,
                collection_id=COL_A,
                document_version=1,
                chunk_index=0,
                source_type="pdf",
                vector=[0.25, 0.25, 0.25, 0.25],
                content="Enterprise SLA rules",
                metadata={"title": "SLA"},
            )
        ],
    )
    assert len(upserted) == 1
    assert upserted[0].payload["organization_id"] == str(ORG_A)
    assert upserted[0].payload["is_active"] is True
    assert {"organization_id", "collection_id", "source_id", "document_id", "is_active"} <= set(
        payload_indexes
    )

    # Empty collection allowlist must return [] immediately without querying Qdrant
    empty_res = await store.search(
        organization_id=ORG_A,
        query_vector=[0.25, 0.25, 0.25, 0.25],
        collection_ids=[],
    )
    assert empty_res == []
    assert len(queries) == 0

    # Make collection_exists return True for search/delete
    fake_client.collection_exists = lambda _name: True  # type: ignore[method-assign]
    hits = await store.search(
        organization_id=ORG_A,
        query_vector=[0.25, 0.25, 0.25, 0.25],
        collection_ids=[COL_A],
        score_threshold=0.5,
    )
    assert len(hits) == 1
    assert hits[0].id == str(CHK_A)
    flt: models.Filter = queries[0]["query_filter"]
    assert any(
        isinstance(cond, models.FieldCondition)
        and cond.key == "organization_id"
        and getattr(cond.match, "value", None) == str(ORG_A)
        for cond in (flt.must or [])
    )

    await store.delete_by_document(ORG_A, DOC_A)
    assert len(deletes) == 1
