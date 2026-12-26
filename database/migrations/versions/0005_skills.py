"""Skills: versões publicadas, liberação por agente e a versão usada em cada etapa."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "skill_versions",
        sa.Column("skill_code", sa.String(50), nullable=False),
        sa.Column("version", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("input_schema", postgresql.JSONB(), nullable=False),
        sa.Column("output_schema", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("skill_code", "version", name="pk_skill_versions"),
        sa.CheckConstraint("version > 0", name="ck_skill_versions_version"),
    )
    op.create_table(
        "agent_skills",
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("skill_code", sa.String(50), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("agent_id", "skill_code", name="pk_agent_skills"),
        sa.ForeignKeyConstraint(
            ["agent_id"], ["agents.id"], name="fk_agent_skills_agent_id_agents"
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name="fk_agent_skills_updated_by_users"
        ),
    )
    op.add_column("agent_run_steps", sa.Column("skill_version", sa.Integer()))


def downgrade() -> None:
    op.drop_column("agent_run_steps", "skill_version")
    op.drop_table("agent_skills")
    op.drop_table("skill_versions")
