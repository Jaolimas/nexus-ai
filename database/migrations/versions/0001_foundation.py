"""Fundação: pgvector, identidade, RBAC, auditoria e eventos de segurança."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")
EMPTY_JSON = sa.text("'{}'::jsonb")


def _id() -> sa.Column[object]:
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def _created_at() -> sa.Column[object]:
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False)


def _fk(table: str, column: str, target: str, ondelete: str | None = None) -> sa.Constraint:
    target_table = target.split(".")[0]
    return sa.ForeignKeyConstraint(
        [column], [target], name=f"fk_{table}_{column}_{target_table}", ondelete=ondelete
    )


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "organizations",
        _id(),
        sa.Column("name", sa.String(150), nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_organizations"),
    )
    permissions = op.create_table(
        "permissions",
        sa.Column("code", sa.String(100), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.PrimaryKeyConstraint("code", name="pk_permissions"),
    )
    op.bulk_insert(
        permissions,
        [
            {"code": "system.read", "description": "Ver o estado do sistema"},
            {"code": "audit.read", "description": "Consultar a trilha de auditoria"},
        ],
    )
    op.create_table(
        "roles",
        _id(),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_roles"),
        _fk("roles", "organization_id", "organizations.id"),
        sa.UniqueConstraint("organization_id", "code", name="uq_roles_organization_id_code"),
    )
    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("permission_code", sa.String(100), nullable=False),
        sa.PrimaryKeyConstraint("role_id", "permission_code", name="pk_role_permissions"),
        _fk("role_permissions", "role_id", "roles.id", "CASCADE"),
        _fk("role_permissions", "permission_code", "permissions.code", "CASCADE"),
    )
    op.create_table(
        "users",
        _id(),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("display_name", sa.String(150), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        _fk("users", "organization_id", "organizations.id"),
    )
    op.create_index("ix_users_organization_id", "users", ["organization_id"])
    op.create_index("uq_users_email_lower", "users", [sa.text("lower(email)")], unique=True)
    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "role_id", name="pk_user_roles"),
        _fk("user_roles", "user_id", "users.id", "CASCADE"),
        _fk("user_roles", "role_id", "roles.id", "RESTRICT"),
    )
    op.create_index("ix_user_roles_role_id", "user_roles", ["role_id"])
    op.create_table(
        "user_sessions",
        _id(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("ip_address", postgresql.INET()),
        sa.Column("user_agent", sa.String(255)),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_user_sessions"),
        _fk("user_sessions", "user_id", "users.id", "CASCADE"),
        sa.UniqueConstraint("token_hash", name="uq_user_sessions_token_hash"),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])

    op.create_table(
        "audit_logs",
        _id(),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("actor_type", sa.String(30), nullable=False),
        sa.Column("actor_id", sa.Uuid()),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("entity_type", sa.String(100)),
        sa.Column("entity_id", sa.Uuid()),
        sa.Column("details", postgresql.JSONB(), server_default=EMPTY_JSON, nullable=False),
        sa.Column("correlation_id", sa.Uuid()),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
        _fk("audit_logs", "organization_id", "organizations.id"),
        sa.CheckConstraint(
            "actor_type IN ('user', 'agent', 'system')", name="ck_audit_logs_actor_type"
        ),
    )
    op.create_index(
        "ix_audit_logs_org_created", "audit_logs", ["organization_id", "created_at", "id"]
    )
    op.create_index("ix_audit_logs_correlation_id", "audit_logs", ["correlation_id"])
    op.execute(
        """
        CREATE FUNCTION reject_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs is append-only' USING ERRCODE = 'insufficient_privilege';
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_logs_append_only
        BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_logs
        FOR EACH STATEMENT EXECUTE FUNCTION reject_audit_change()
        """
    )

    op.create_table(
        "security_events",
        _id(),
        sa.Column("organization_id", sa.Uuid()),
        sa.Column("user_id", sa.Uuid()),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False),
        sa.Column("ip_address", postgresql.INET()),
        sa.Column("details", postgresql.JSONB(), server_default=EMPTY_JSON, nullable=False),
        sa.Column("correlation_id", sa.Uuid()),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name="pk_security_events"),
        _fk("security_events", "organization_id", "organizations.id"),
        _fk("security_events", "user_id", "users.id", "SET NULL"),
        sa.CheckConstraint(
            "severity IN ('info', 'warning', 'critical')", name="ck_security_events_severity"
        ),
    )
    op.create_index("ix_security_events_created_at", "security_events", ["created_at"])


def downgrade() -> None:
    for table in (
        "security_events",
        "audit_logs",
        "user_sessions",
        "user_roles",
        "users",
        "role_permissions",
        "roles",
        "permissions",
        "organizations",
    ):
        op.drop_table(table)
    op.execute("DROP FUNCTION reject_audit_change()")
    op.execute("DROP EXTENSION vector")
