"""Organização: departamentos, agentes, hierarquia e permissão de leitura."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")
UUID_DEFAULT = sa.text("gen_random_uuid()")


def upgrade() -> None:
    op.create_table(
        "departments",
        sa.Column("id", sa.Uuid(), server_default=UUID_DEFAULT, nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("lead_id", sa.Uuid()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_departments"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_departments_organization_id_organizations",
        ),
        sa.UniqueConstraint("organization_id", "code", name="uq_departments_organization_id_code"),
    )
    op.create_table(
        "agents",
        sa.Column("id", sa.Uuid(), server_default=UUID_DEFAULT, nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("employee_code", sa.String(30), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("role", sa.String(30), nullable=False),
        sa.Column("mission", sa.String(500), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("manager_id", sa.Uuid()),
        sa.Column("status", sa.String(30), server_default="planned", nullable=False),
        sa.Column(
            "configuration",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_agents"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_agents_organization_id_organizations",
        ),
        sa.ForeignKeyConstraint(
            ["department_id"], ["departments.id"], name="fk_agents_department_id_departments"
        ),
        sa.ForeignKeyConstraint(["manager_id"], ["agents.id"], name="fk_agents_manager_id_agents"),
        sa.UniqueConstraint(
            "organization_id", "employee_code", name="uq_agents_organization_id_employee_code"
        ),
        sa.CheckConstraint("status IN ('planned', 'active', 'paused')", name="ck_agents_status"),
        sa.CheckConstraint("role IN ('executive', 'lead', 'specialist')", name="ck_agents_role"),
        sa.CheckConstraint("manager_id <> id", name="ck_agents_not_own_manager"),
    )
    op.create_index("ix_agents_department_id", "agents", ["department_id"])
    op.create_index("ix_agents_manager_id", "agents", ["manager_id"])
    op.create_foreign_key(
        "fk_departments_lead_id_agents", "departments", "agents", ["lead_id"], ["id"]
    )

    op.execute(
        "INSERT INTO permissions (code, description) "
        "VALUES ('organization.read', 'Ver departamentos e funcionários')"
    )
    op.execute(
        "INSERT INTO role_permissions (role_id, permission_code) "
        "SELECT id, 'organization.read' FROM roles WHERE code IN ('owner', 'viewer')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM permissions WHERE code = 'organization.read'")
    op.drop_constraint("fk_departments_lead_id_agents", "departments", type_="foreignkey")
    op.drop_table("agents")
    op.drop_table("departments")
