"""extend enterprise knowledge models, chunks, ingestion jobs, retrieval logs & RAG RBAC permissions

Revision ID: 0008_enterprise_knowledge_rag
Revises: 0007_tickets_sla_escalations
Create Date: 2026-11-27 15:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core.rbac import PERMISSION_BY_KEY, SYSTEM_ROLE_TEMPLATES, deterministic_rbac_id

revision: str = "0008_enterprise_knowledge_rag"
down_revision: str | Sequence[str] | None = "0007_tickets_sla_escalations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_PERMISSION_KEYS: tuple[str, ...] = (
    "knowledge.manage_sources",
    "knowledge.upload",
    "knowledge.reprocess",
    "knowledge.manage_collections",
    "knowledge.inspect_chunks",
    "knowledge.search",
    "knowledge.manage_index",
)


def upgrade() -> None:
    op.create_table(
        "knowledge_collections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=1000), nullable=False),
        sa.Column("color", sa.String(length=32), nullable=False),
        sa.Column("icon", sa.String(length=40), nullable=False),
        sa.Column("visibility", sa.String(length=24), nullable=False),
        sa.Column("allowed_role_ids", sa.JSON(), nullable=False),
        sa.Column("is_archived", sa.Boolean(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_knowledge_collections_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_knowledge_collections_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_collections")),
        sa.UniqueConstraint("organization_id", "slug", name="uq_knowledge_collections_org_slug"),
    )
    op.create_index(
        "ix_knowledge_collections_org_arch",
        "knowledge_collections",
        ["organization_id", "is_archived"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_collections_organization_id"),
        "knowledge_collections",
        ["organization_id"],
        unique=False,
    )

    op.add_column("knowledge_sources", sa.Column("collection_id", sa.Uuid(), nullable=True))
    op.add_column(
        "knowledge_sources",
        sa.Column("description", sa.String(length=1000), server_default="", nullable=False),
    )
    op.add_column(
        "knowledge_sources",
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "knowledge_sources",
        sa.Column("last_attempted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "knowledge_sources",
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "knowledge_sources",
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        op.f("ix_knowledge_sources_collection_id"),
        "knowledge_sources",
        ["collection_id"],
        unique=False,
    )
    op.create_foreign_key(
        op.f("fk_knowledge_sources_collection_id_knowledge_collections"),
        "knowledge_sources",
        "knowledge_collections",
        ["collection_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column("knowledge_documents", sa.Column("collection_id", sa.Uuid(), nullable=True))
    op.add_column(
        "knowledge_documents",
        sa.Column(
            "content_type", sa.String(length=120), server_default="text/plain", nullable=False
        ),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("extracted_text_path", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("char_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("chunk_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column(
            "processing_state", sa.String(length=32), server_default="pending", nullable=False
        ),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("indexing_state", sa.String(length=32), server_default="pending", nullable=False),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("embedding_model", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("embedding_dimensions", sa.Integer(), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("embedding_version", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("document_version", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("is_current", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("error_code", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("error_message", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("last_indexed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        op.f("ix_knowledge_documents_collection_id"),
        "knowledge_documents",
        ["collection_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_documents_processing_state"),
        "knowledge_documents",
        ["processing_state"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_documents_indexing_state"),
        "knowledge_documents",
        ["indexing_state"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_documents_is_current"),
        "knowledge_documents",
        ["is_current"],
        unique=False,
    )
    op.create_foreign_key(
        op.f("fk_knowledge_documents_collection_id_knowledge_collections"),
        "knowledge_documents",
        "knowledge_collections",
        ["collection_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("collection_id", sa.Uuid(), nullable=True),
        sa.Column("stable_chunk_id", sa.String(length=128), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("document_version", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("content_text", sa.Text(), nullable=False),
        sa.Column("content_checksum", sa.String(length=128), nullable=False),
        sa.Column("char_count", sa.Integer(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("section_heading", sa.String(length=300), nullable=True),
        sa.Column("location_metadata", sa.JSON(), nullable=False),
        sa.Column("embedding_model", sa.String(length=120), nullable=True),
        sa.Column("embedding_version", sa.String(length=64), nullable=True),
        sa.Column("indexing_state", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["collection_id"],
            ["knowledge_collections.id"],
            name=op.f("fk_knowledge_chunks_collection_id_knowledge_collections"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["knowledge_documents.id"],
            name=op.f("fk_knowledge_chunks_document_id_knowledge_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_knowledge_chunks_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["knowledge_sources.id"],
            name=op.f("fk_knowledge_chunks_source_id_knowledge_sources"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_chunks")),
        sa.UniqueConstraint("organization_id", "stable_chunk_id", name="uq_knowledge_chunks_org_stable"),
    )
    op.create_index(
        "ix_knowledge_chunks_org_doc_idx",
        "knowledge_chunks",
        ["organization_id", "document_id", "chunk_index"],
        unique=False,
    )
    op.create_index(
        "ix_knowledge_chunks_org_active_idx",
        "knowledge_chunks",
        ["organization_id", "is_active", "indexing_state"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_chunks_collection_id"),
        "knowledge_chunks",
        ["collection_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_chunks_content_checksum"),
        "knowledge_chunks",
        ["content_checksum"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_chunks_document_id"),
        "knowledge_chunks",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_chunks_organization_id"),
        "knowledge_chunks",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_chunks_source_id"),
        "knowledge_chunks",
        ["source_id"],
        unique=False,
    )

    op.create_table(
        "knowledge_ingestion_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("stage", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("safe_error_message", sa.String(length=500), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("max_retries", sa.Integer(), nullable=False),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("worker_task_id", sa.String(length=128), nullable=True),
        sa.Column("correlation_id", sa.String(length=128), nullable=True),
        sa.Column("job_metadata", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["knowledge_documents.id"],
            name=op.f("fk_knowledge_ingestion_jobs_document_id_knowledge_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_knowledge_ingestion_jobs_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["knowledge_sources.id"],
            name=op.f("fk_knowledge_ingestion_jobs_source_id_knowledge_sources"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_ingestion_jobs")),
    )
    op.create_index(
        "ix_knowledge_jobs_org_src_created",
        "knowledge_ingestion_jobs",
        ["organization_id", "source_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_knowledge_jobs_org_status",
        "knowledge_ingestion_jobs",
        ["organization_id", "status", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_ingestion_jobs_document_id"),
        "knowledge_ingestion_jobs",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_ingestion_jobs_organization_id"),
        "knowledge_ingestion_jobs",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_ingestion_jobs_source_id"),
        "knowledge_ingestion_jobs",
        ["source_id"],
        unique=False,
    )

    op.create_table(
        "knowledge_retrieval_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("query_text", sa.Text(), nullable=False),
        sa.Column("collection_id", sa.Uuid(), nullable=True),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("top_k", sa.Integer(), nullable=False),
        sa.Column("similarity_threshold", sa.Float(), nullable=False),
        sa.Column("result_count", sa.Integer(), nullable=False),
        sa.Column("top_score", sa.Float(), nullable=True),
        sa.Column("insufficient_evidence", sa.Boolean(), nullable=False),
        sa.Column("retrieval_status", sa.String(length=40), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("detail", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_knowledge_retrieval_logs_actor_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_knowledge_retrieval_logs_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_retrieval_logs")),
    )
    op.create_index(
        "ix_knowledge_retrieval_org_gap_created",
        "knowledge_retrieval_logs",
        ["organization_id", "insufficient_evidence", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_knowledge_retrieval_logs_organization_id"),
        "knowledge_retrieval_logs",
        ["organization_id"],
        unique=False,
    )

    for perm_key in _NEW_PERMISSION_KEYS:
        pdef = PERMISSION_BY_KEY[perm_key]
        perm_id = str(deterministic_rbac_id("perm", pdef.key))
        op.execute(
            sa.text(
                """
                INSERT INTO permissions (id, key, resource, action, access_level, description)
                VALUES (CAST(:pid AS UUID), :key, :resource, :action, :access_level, :description)
                ON CONFLICT (key) DO NOTHING
                """
            ).bindparams(
                pid=perm_id,
                key=pdef.key,
                resource=pdef.resource,
                action=pdef.action,
                access_level=pdef.access_level,
                description=pdef.description,
            )
        )

    for rdef in SYSTEM_ROLE_TEMPLATES:
        role_id = str(deterministic_rbac_id("role", rdef.slug))
        for perm_key in _NEW_PERMISSION_KEYS:
            if perm_key in rdef.permissions:
                rp_id = str(deterministic_rbac_id("role_perm", f"{rdef.slug}:{perm_key}"))
                perm_id = str(deterministic_rbac_id("perm", perm_key))
                op.execute(
                    sa.text(
                        """
                        INSERT INTO role_permissions (id, role_id, permission_id)
                        SELECT CAST(:rpid AS UUID), CAST(:rid AS UUID), CAST(:pid AS UUID)
                        WHERE EXISTS (SELECT 1 FROM roles WHERE id = CAST(:rid AS UUID))
                          AND NOT EXISTS (
                              SELECT 1 FROM role_permissions
                              WHERE role_id = CAST(:rid AS UUID)
                                AND permission_id = CAST(:pid AS UUID)
                          )
                        """
                    ).bindparams(rpid=rp_id, rid=role_id, pid=perm_id)
                )


def downgrade() -> None:
    for perm_key in _NEW_PERMISSION_KEYS:
        perm_id = str(deterministic_rbac_id("perm", perm_key))
        op.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_id = CAST(:pid AS UUID)").bindparams(
                pid=perm_id
            )
        )
        op.execute(
            sa.text("DELETE FROM permissions WHERE id = CAST(:pid AS UUID)").bindparams(pid=perm_id)
        )

    op.drop_index(op.f("ix_knowledge_retrieval_logs_organization_id"), table_name="knowledge_retrieval_logs")
    op.drop_index("ix_knowledge_retrieval_org_gap_created", table_name="knowledge_retrieval_logs")
    op.drop_table("knowledge_retrieval_logs")

    op.drop_index(op.f("ix_knowledge_ingestion_jobs_source_id"), table_name="knowledge_ingestion_jobs")
    op.drop_index(op.f("ix_knowledge_ingestion_jobs_organization_id"), table_name="knowledge_ingestion_jobs")
    op.drop_index(op.f("ix_knowledge_ingestion_jobs_document_id"), table_name="knowledge_ingestion_jobs")
    op.drop_index("ix_knowledge_jobs_org_status", table_name="knowledge_ingestion_jobs")
    op.drop_index("ix_knowledge_jobs_org_src_created", table_name="knowledge_ingestion_jobs")
    op.drop_table("knowledge_ingestion_jobs")

    op.drop_index(op.f("ix_knowledge_chunks_source_id"), table_name="knowledge_chunks")
    op.drop_index(op.f("ix_knowledge_chunks_organization_id"), table_name="knowledge_chunks")
    op.drop_index(op.f("ix_knowledge_chunks_document_id"), table_name="knowledge_chunks")
    op.drop_index(op.f("ix_knowledge_chunks_content_checksum"), table_name="knowledge_chunks")
    op.drop_index(op.f("ix_knowledge_chunks_collection_id"), table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_org_active_idx", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_org_doc_idx", table_name="knowledge_chunks")
    op.drop_table("knowledge_chunks")

    op.drop_constraint(
        op.f("fk_knowledge_documents_collection_id_knowledge_collections"),
        "knowledge_documents",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_knowledge_documents_is_current"), table_name="knowledge_documents")
    op.drop_index(op.f("ix_knowledge_documents_indexing_state"), table_name="knowledge_documents")
    op.drop_index(op.f("ix_knowledge_documents_processing_state"), table_name="knowledge_documents")
    op.drop_index(op.f("ix_knowledge_documents_collection_id"), table_name="knowledge_documents")
    for col in (
        "last_indexed_at",
        "deleted_at",
        "archived_at",
        "error_message",
        "error_code",
        "is_current",
        "document_version",
        "embedding_version",
        "embedding_dimensions",
        "embedding_model",
        "indexing_state",
        "processing_state",
        "chunk_count",
        "char_count",
        "extracted_text_path",
        "content_type",
        "collection_id",
    ):
        op.drop_column("knowledge_documents", col)

    op.drop_constraint(
        op.f("fk_knowledge_sources_collection_id_knowledge_collections"),
        "knowledge_sources",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_knowledge_sources_collection_id"), table_name="knowledge_sources")
    for col in (
        "archived_at",
        "version",
        "last_attempted_at",
        "last_error_code",
        "description",
        "collection_id",
    ):
        op.drop_column("knowledge_sources", col)

    op.drop_index(op.f("ix_knowledge_collections_organization_id"), table_name="knowledge_collections")
    op.drop_index("ix_knowledge_collections_org_arch", table_name="knowledge_collections")
    op.drop_table("knowledge_collections")
