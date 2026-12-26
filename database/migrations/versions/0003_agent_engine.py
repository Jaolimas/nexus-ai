"""Motor de agentes: execuções, passos, uso de IA e permissões."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")
UUID_DEFAULT = sa.text("gen_random_uuid()")
PERMISSIONS = {
    "agents.run": "Dar tarefas aos agentes e ver os resultados",
    "agents.manage": "Ativar e pausar agentes",
    "usage.read": "Ver uso e custos de IA",
}


def _id() -> sa.Column[object]:
    return sa.Column("id", sa.Uuid(), server_default=UUID_DEFAULT, nullable=False)


def _created_at() -> sa.Column[object]:
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False)


def _reference(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}")


def upgrade() -> None:
    op.create_table(
        "agent_runs",
        _id(),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("parent_run_id", sa.Uuid()),
        sa.Column("root_run_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(30), server_default="running", nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("result", postgresql.JSONB()),
        sa.Column("error_code", sa.String(50)),
        sa.Column("error_message", sa.String(500)),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("definition_version", sa.Integer(), nullable=False),
        sa.Column("instructions_hash", sa.String(16), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("correlation_id", sa.Uuid()),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_agent_runs"),
        _reference("agent_runs", "organization_id", "organizations"),
        _reference("agent_runs", "agent_id", "agents"),
        _reference("agent_runs", "requested_by", "users"),
        _reference("agent_runs", "parent_run_id", "agent_runs"),
        _reference("agent_runs", "root_run_id", "agent_runs"),
        sa.CheckConstraint(
            "status IN ('running', 'completed', 'needs_review', 'blocked', 'failed', 'cancelled')",
            name="ck_agent_runs_status",
        ),
        sa.CheckConstraint(
            "(status = 'running') = (finished_at IS NULL)", name="ck_agent_runs_finished"
        ),
    )
    op.create_index("ix_agent_runs_org_created", "agent_runs", ["organization_id", "created_at"])
    op.create_index("ix_agent_runs_root_run_id", "agent_runs", ["root_run_id"])
    op.create_index("ix_agent_runs_agent_id", "agent_runs", ["agent_id"])

    op.create_table(
        "agent_run_steps",
        _id(),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("tool", sa.String(100), nullable=False),
        sa.Column("arguments", postgresql.JSONB(), nullable=False),
        sa.Column("result", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("child_run_id", sa.Uuid()),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_agent_run_steps"),
        _reference("agent_run_steps", "run_id", "agent_runs"),
        _reference("agent_run_steps", "child_run_id", "agent_runs"),
        sa.UniqueConstraint("run_id", "position", name="uq_agent_run_steps_run_id_position"),
        sa.CheckConstraint("status IN ('ok', 'error', 'denied')", name="ck_agent_run_steps_status"),
    )

    op.create_table(
        "llm_usage",
        _id(),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        *(
            sa.Column(name, sa.Integer(), nullable=False)
            for name in (
                "input_tokens",
                "output_tokens",
                "cached_tokens",
                "cache_write_tokens",
                "reasoning_tokens",
                "latency_ms",
            )
        ),
        sa.Column("estimated_cost", sa.Numeric(12, 6), nullable=False),
        sa.Column("currency", sa.String(3), server_default="USD", nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error_code", sa.String(50)),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_llm_usage"),
        _reference("llm_usage", "organization_id", "organizations"),
        _reference("llm_usage", "run_id", "agent_runs"),
        _reference("llm_usage", "agent_id", "agents"),
        sa.CheckConstraint("status IN ('ok', 'error')", name="ck_llm_usage_status"),
    )
    op.create_index("ix_llm_usage_org_created", "llm_usage", ["organization_id", "created_at"])
    op.create_index("ix_llm_usage_run_id", "llm_usage", ["run_id"])

    permissions = sa.table("permissions", sa.column("code"), sa.column("description"))
    op.bulk_insert(
        permissions,
        [{"code": code, "description": text} for code, text in PERMISSIONS.items()],
    )
    op.execute(
        "INSERT INTO role_permissions (role_id, permission_code) "
        "SELECT roles.id, permissions.code FROM roles CROSS JOIN permissions "
        "WHERE roles.code = 'owner' "
        "AND permissions.code IN ('agents.run', 'agents.manage', 'usage.read')"
    )


def downgrade() -> None:
    op.drop_table("llm_usage")
    op.drop_table("agent_run_steps")
    op.drop_table("agent_runs")
    op.execute(
        "DELETE FROM permissions WHERE code IN ('agents.run', 'agents.manage', 'usage.read')"
    )
