"""Segundo fator, organização de demonstração e fila para o processo de trabalho."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_INDEXES = (
    ("ix_agent_runs_org_finished", "agent_runs", ["organization_id", "finished_at"], None),
    (
        "ix_agent_runs_running",
        "agent_runs",
        ["organization_id", "deadline_at"],
        "status = 'running'",
    ),
    ("ix_missions_org_finished", "missions", ["organization_id", "finished_at"], None),
    ("ix_missions_working", "missions", ["organization_id"], "status IN ('planning', 'running')"),
    (
        "ix_agent_run_steps_data_record_id",
        "agent_run_steps",
        ["data_record_id"],
        "data_record_id IS NOT NULL",
    ),
    ("ix_integration_calls_created_at", "integration_calls", ["created_at"], None),
    (
        "ix_integration_calls_record_id",
        "integration_calls",
        ["record_id"],
        "record_id IS NOT NULL",
    ),
)


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("users", sa.Column("mfa_secret", sa.String(255)))
    op.add_column("users", sa.Column("mfa_enabled_at", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("mfa_last_step", sa.BigInteger()))
    op.create_table(
        "mfa_recovery_codes",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code_hash"),
    )
    op.create_index("ix_mfa_recovery_codes_user_id", "mfa_recovery_codes", ["user_id"])

    op.add_column("agent_runs", sa.Column("queued_at", sa.DateTime(timezone=True)))
    op.add_column("missions", sa.Column("queued_at", sa.DateTime(timezone=True)))
    op.add_column("missions", sa.Column("queued_resume", JSONB()))
    for table in ("agent_runs", "missions"):
        op.create_index(
            f"ix_{table}_queued",
            table,
            ["queued_at"],
            postgresql_where=sa.text("queued_at IS NOT NULL"),
        )

    # Medidos com `python -m scripts.benchmark`; veja docs/operations.md.
    for name, table, columns, where in _INDEXES:
        op.create_index(name, table, columns, postgresql_where=sa.text(where) if where else None)


def downgrade() -> None:
    for name, table, *_ in _INDEXES:
        op.drop_index(name, table_name=table)
    for table in ("missions", "agent_runs"):
        op.drop_index(f"ix_{table}_queued", table_name=table)
    op.drop_column("missions", "queued_resume")
    op.drop_column("missions", "queued_at")
    op.drop_column("agent_runs", "queued_at")
    op.drop_table("mfa_recovery_codes")
    op.drop_column("users", "mfa_last_step")
    op.drop_column("users", "mfa_enabled_at")
    op.drop_column("users", "mfa_secret")
    op.drop_column("organizations", "is_demo")
