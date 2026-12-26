"""Missões: plano, tarefas, dependências, linha do tempo e vínculo com as execuções."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")
UUID_DEFAULT = sa.text("gen_random_uuid()")


def _id() -> sa.Column[object]:
    return sa.Column("id", sa.Uuid(), server_default=UUID_DEFAULT, nullable=False)


def _time(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True))


def _created_at() -> sa.Column[object]:
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False)


def _reference(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}")


def upgrade() -> None:
    op.create_table(
        "missions",
        _id(),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), server_default="planning", nullable=False),
        sa.Column("budget_usd", sa.Numeric(12, 6), nullable=False),
        sa.Column("plan_version", sa.Integer(), server_default="0", nullable=False),
        sa.Column("plan", postgresql.JSONB()),
        sa.Column("plan_review", postgresql.JSONB()),
        sa.Column("message", sa.String(500)),
        sa.Column("correlation_id", sa.Uuid()),
        sa.Column("execution_id", sa.Uuid()),
        _time("heartbeat_at"),
        _time("cancel_requested_at"),
        _time("finished_at"),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_missions"),
        _reference("missions", "organization_id", "organizations"),
        _reference("missions", "created_by", "users"),
        sa.CheckConstraint(
            "status IN ('planning', 'awaiting_approval', 'running', 'interrupted', "
            "'completed', 'partial', 'failed', 'cancelled')",
            name="ck_missions_status",
        ),
        sa.CheckConstraint(
            "(status IN ('completed', 'partial', 'failed', 'cancelled')) "
            "= (finished_at IS NOT NULL)",
            name="ck_missions_finished",
        ),
        sa.CheckConstraint("budget_usd > 0", name="ck_missions_budget"),
    )
    op.create_index("ix_missions_org_created", "missions", ["organization_id", "created_at"])

    op.create_table(
        "mission_tasks",
        _id(),
        sa.Column("mission_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("plan_version", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(10), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("acceptance_criteria", postgresql.JSONB(), nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("error_message", sa.String(500)),
        _time("completed_at"),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_mission_tasks"),
        _reference("mission_tasks", "mission_id", "missions"),
        _reference("mission_tasks", "agent_id", "agents"),
        sa.UniqueConstraint(
            "mission_id", "plan_version", "key", name="uq_mission_tasks_mission_id_plan_version_key"
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'in_review', 'completed', 'failed', 'skipped', "
            "'cancelled')",
            name="ck_mission_tasks_status",
        ),
    )
    op.create_table(
        "mission_task_dependencies",
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("depends_on_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("task_id", "depends_on_id", name="pk_mission_task_dependencies"),
        _reference("mission_task_dependencies", "task_id", "mission_tasks"),
        _reference("mission_task_dependencies", "depends_on_id", "mission_tasks"),
        sa.CheckConstraint(
            "task_id <> depends_on_id", name="ck_mission_task_dependencies_other_task"
        ),
    )
    op.create_table(
        "mission_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("mission_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(50), nullable=False),
        sa.Column("message", sa.String(500), nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_mission_events"),
        _reference("mission_events", "mission_id", "missions"),
    )
    op.create_index("ix_mission_events_mission_id_id", "mission_events", ["mission_id", "id"])

    op.add_column("agent_runs", sa.Column("mission_id", sa.Uuid()))
    op.add_column("agent_runs", sa.Column("mission_task_id", sa.Uuid()))
    op.add_column(
        "agent_runs",
        sa.Column("purpose", sa.String(20), server_default="direct", nullable=False),
    )
    op.add_column(
        "agent_runs", sa.Column("attempt", sa.Integer(), server_default="1", nullable=False)
    )
    op.add_column("agent_runs", sa.Column("briefing", postgresql.JSONB()))
    op.create_foreign_key(
        "fk_agent_runs_mission_id_missions", "agent_runs", "missions", ["mission_id"], ["id"]
    )
    op.create_foreign_key(
        "fk_agent_runs_mission_task_id_mission_tasks",
        "agent_runs",
        "mission_tasks",
        ["mission_task_id"],
        ["id"],
    )
    op.create_check_constraint(
        op.f("ck_agent_runs_purpose"),
        "agent_runs",
        "purpose IN ('direct', 'plan', 'plan_review', 'task', 'review', 'report')",
    )
    op.create_check_constraint(
        op.f("ck_agent_runs_mission"), "agent_runs", "(purpose = 'direct') = (mission_id IS NULL)"
    )
    op.create_index("ix_agent_runs_mission_id", "agent_runs", ["mission_id"])
    # As tabelas de checkpoint pertencem ao LangGraph, que as cria e atualiza neste schema.
    op.execute("CREATE SCHEMA langgraph")


def downgrade() -> None:
    op.execute("DROP SCHEMA langgraph CASCADE")
    op.drop_index("ix_agent_runs_mission_id", "agent_runs")
    op.drop_constraint(op.f("ck_agent_runs_mission"), "agent_runs")
    op.drop_constraint(op.f("ck_agent_runs_purpose"), "agent_runs")
    for column in ("briefing", "attempt", "purpose", "mission_task_id", "mission_id"):
        op.drop_column("agent_runs", column)
    op.drop_table("mission_events")
    op.drop_table("mission_task_dependencies")
    op.drop_table("mission_tasks")
    op.drop_table("missions")
