"""Documentos, memória com aprovação, buscas e a marca de execuções com dados reservados."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from backend.core.database import Vector

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERMISSIONS = {
    "knowledge.read": "Pesquisar a base de documentos e ver a memória",
    "knowledge.manage": "Enviar, classificar e apagar documentos, e validar memórias",
}
CODES = ", ".join(f"'{code}'" for code in PERMISSIONS)
DIMENSION = 384


def _id() -> sa.Column[object]:
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def _time(name: str, *, now: bool = False) -> sa.Column[object]:
    default = sa.text("now()") if now else None
    return sa.Column(name, sa.DateTime(timezone=True), server_default=default, nullable=not now)


def _reference(
    table: str, column: str, target: str, ondelete: str | None = None
) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}", ondelete=ondelete
    )


def _searchable() -> list[sa.Column[object]]:
    return [
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(DIMENSION)),
        sa.Column("embedding_model", sa.String(100)),
        sa.Column(
            "words",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('portuguese', content)", persisted=True),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "documents",
        _id(),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("source", sa.String(300), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("media_type", sa.String(20), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("classification", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), server_default="active", nullable=False),
        sa.Column("masked", sa.Integer(), server_default="0", nullable=False),
        _time("expires_at"),
        _time("deleted_at"),
        _time("created_at", now=True),
        sa.PrimaryKeyConstraint("id", name="pk_documents"),
        _reference("documents", "organization_id", "organizations"),
        _reference("documents", "uploaded_by", "users"),
        sa.CheckConstraint(
            "classification IN ('internal', 'confidential', 'restricted')", name="classification"
        ),
        sa.CheckConstraint("status IN ('active', 'deleted')", name="status"),
        sa.CheckConstraint("(status = 'deleted') = (deleted_at IS NOT NULL)", name="deleted"),
    )
    op.create_index("ix_documents_org_created", "documents", ["organization_id", "created_at"])
    op.create_index(
        "uq_documents_org_hash",
        "documents",
        ["organization_id", "content_hash"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "document_departments",
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("document_id", "department_id", name="pk_document_departments"),
        _reference("document_departments", "document_id", "documents", "CASCADE"),
        _reference("document_departments", "department_id", "departments"),
    )
    op.create_table(
        "document_chunks",
        _id(),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("page", sa.SmallInteger()),
        sa.Column("section", sa.String(200)),
        *_searchable(),
        _time("created_at", now=True),
        sa.PrimaryKeyConstraint("id", name="pk_document_chunks"),
        _reference("document_chunks", "document_id", "documents", "CASCADE"),
    )
    op.create_index(
        "uq_document_chunks_document_position",
        "document_chunks",
        ["document_id", "position"],
        unique=True,
    )
    op.create_index(
        "ix_document_chunks_words", "document_chunks", ["words"], postgresql_using="gin"
    )
    table = "agent_memories"
    op.create_table(
        table,
        _id(),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("scope", sa.String(20), nullable=False),
        sa.Column("agent_id", sa.Uuid()),
        sa.Column("department_id", sa.Uuid()),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("proposed_by", sa.Uuid()),
        sa.Column("run_id", sa.Uuid()),
        sa.Column("mission_id", sa.Uuid()),
        sa.Column("replaces_id", sa.Uuid()),
        sa.Column("decided_by", sa.Uuid()),
        _time("decided_at"),
        _time("expires_at"),
        _time("updated_at", now=True),
        *_searchable(),
        _time("created_at", now=True),
        sa.PrimaryKeyConstraint("id", name="pk_agent_memories"),
        _reference(table, "organization_id", "organizations"),
        _reference(table, "agent_id", "agents"),
        _reference(table, "department_id", "departments"),
        _reference(table, "proposed_by", "agents"),
        _reference(table, "run_id", "agent_runs"),
        _reference(table, "mission_id", "missions"),
        _reference(table, "replaces_id", "agent_memories"),
        _reference(table, "decided_by", "users"),
        sa.CheckConstraint("scope IN ('agent', 'department', 'company')", name="scope"),
        sa.CheckConstraint("kind IN ('preference', 'learning', 'decision', 'fact')", name="kind"),
        sa.CheckConstraint(
            "status IN ('proposed', 'active', 'rejected', 'superseded', 'deleted')", name="status"
        ),
        sa.CheckConstraint(
            "(scope = 'agent') = (agent_id IS NOT NULL) "
            "AND (scope = 'department') = (department_id IS NOT NULL)",
            name="scope_target",
        ),
        sa.CheckConstraint("status <> 'active' OR decided_by IS NOT NULL", name="approved"),
    )
    op.create_index("ix_agent_memories_org_status", table, ["organization_id", "status"])
    op.create_index("ix_agent_memories_words", table, ["words"], postgresql_using="gin")

    op.add_column(
        "agent_runs",
        sa.Column("confidential", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "agent_runs",
        sa.Column(
            "memories",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column("agent_runs", _time("trace_exported_at"))
    op.add_column("missions", _time("trace_exported_at"))

    permissions = sa.table("permissions", sa.column("code"), sa.column("description"))
    op.bulk_insert(
        permissions, [{"code": code, "description": text} for code, text in PERMISSIONS.items()]
    )
    op.execute(
        "INSERT INTO role_permissions (role_id, permission_code) "  # noqa: S608
        "SELECT roles.id, permissions.code FROM roles CROSS JOIN permissions "
        f"WHERE roles.code = 'owner' AND permissions.code IN ({CODES})"
    )


def downgrade() -> None:
    op.execute(f"DELETE FROM permissions WHERE code IN ({CODES})")  # noqa: S608
    op.drop_column("missions", "trace_exported_at")
    for column in ("trace_exported_at", "memories", "confidential"):
        op.drop_column("agent_runs", column)
    op.drop_table("agent_memories")
    op.drop_table("document_chunks")
    op.drop_table("document_departments")
    op.drop_table("documents")
