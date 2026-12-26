"""Integrações: dados coletados com origem, consultas, liberação e permissões."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERMISSIONS = {
    "data.read": "Consultar fontes externas de dados",
    "integrations.manage": "Ligar, desligar e testar integrações",
}


def _id() -> sa.Column[object]:
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def _time(name: str, *, nullable: bool, now: bool = False) -> sa.Column[object]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("now()") if now else None,
        nullable=nullable,
    )


def _reference(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}")


def upgrade() -> None:
    op.create_table(
        "data_records",
        _id(),
        sa.Column("connector", sa.String(50), nullable=False),
        sa.Column("connector_version", sa.Integer(), nullable=False),
        sa.Column("query_key", sa.String(64), nullable=False),
        sa.Column("query", postgresql.JSONB(), nullable=False),
        sa.Column("source_url", sa.String(1000), nullable=False),
        _time("fetched_at", nullable=False),
        _time("published_at", nullable=True),
        sa.Column("raw", postgresql.JSONB(), nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        sa.Column("warnings", postgresql.JSONB(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_data_records"),
    )
    op.create_index(
        "ix_data_records_query", "data_records", ["connector", "query_key", "fetched_at"]
    )
    op.create_table(
        "integration_calls",
        _id(),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("connector", sa.String(50), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error_code", sa.String(50)),
        sa.Column("record_id", sa.Uuid()),
        sa.Column("duration_ms", sa.Integer()),
        _time("created_at", nullable=False, now=True),
        sa.PrimaryKeyConstraint("id", name="pk_integration_calls"),
        _reference("integration_calls", "organization_id", "organizations"),
        _reference("integration_calls", "record_id", "data_records"),
        sa.CheckConstraint(
            "status IN ('running', 'ok', 'empty', 'error', 'cache', 'stale')",
            name="ck_integration_calls_status",
        ),
    )
    op.create_index(
        "ix_integration_calls_connector_created", "integration_calls", ["connector", "created_at"]
    )
    op.create_table(
        "integration_settings",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("connector", sa.String(50), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        _time("updated_at", nullable=False, now=True),
        sa.PrimaryKeyConstraint("organization_id", "connector", name="pk_integration_settings"),
        _reference("integration_settings", "organization_id", "organizations"),
        _reference("integration_settings", "updated_by", "users"),
    )
    op.add_column("agent_run_steps", sa.Column("data_record_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_agent_run_steps_data_record_id_data_records",
        "agent_run_steps",
        "data_records",
        ["data_record_id"],
        ["id"],
    )
    permissions = sa.table("permissions", sa.column("code"), sa.column("description"))
    op.bulk_insert(
        permissions, [{"code": code, "description": text} for code, text in PERMISSIONS.items()]
    )
    op.execute(
        "INSERT INTO role_permissions (role_id, permission_code) "
        "SELECT roles.id, permissions.code FROM roles CROSS JOIN permissions "
        "WHERE roles.code = 'owner' "
        "AND permissions.code IN ('data.read', 'integrations.manage')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM permissions WHERE code IN ('data.read', 'integrations.manage')")
    op.drop_column("agent_run_steps", "data_record_id")
    op.drop_table("integration_settings")
    op.drop_table("integration_calls")
    op.drop_table("data_records")
