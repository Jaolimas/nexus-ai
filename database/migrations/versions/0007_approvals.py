"""Aprovações: pedidos imutáveis, políticas, permissões e a espera de uma missão por ações."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERMISSIONS = {
    "approvals.read": "Ver ações que esperam aprovação e o histórico",
    "approvals.decide": "Aprovar, recusar e corrigir ações",
    "approvals.manage": "Ligar e desligar tipos de ação",
}
CODES = ", ".join(f"'{code}'" for code in PERMISSIONS)
MISSION_STATUS = (
    "status IN ('planning', 'awaiting_approval', {extra}'running', 'interrupted', "
    "'completed', 'partial', 'failed', 'cancelled')"
)


def _time(name: str, *, nullable: bool, now: bool = False) -> sa.Column[object]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("now()") if now else None,
        nullable=nullable,
    )


def _reference(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=f"fk_{table}_{column}_{target}")


def _uuid(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def upgrade() -> None:
    table = "approval_requests"
    op.create_table(
        table,
        _uuid("id"),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("mission_id", sa.Uuid()),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("revised_by", sa.Uuid()),
        sa.Column("replaces_id", sa.Uuid()),
        sa.Column("action_type", sa.String(50), nullable=False),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("risk", sa.String(20), nullable=False),
        sa.Column("risk_reasons", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        _time("expires_at", nullable=False),
        sa.Column("decided_by", sa.Uuid()),
        _time("decided_at", nullable=True),
        sa.Column("comment", sa.String(1000)),
        _uuid("idempotency_key"),
        _time("finished_at", nullable=True),
        sa.Column("outcome", sa.String(1000)),
        sa.Column("correlation_id", sa.Uuid()),
        _time("created_at", nullable=False, now=True),
        sa.PrimaryKeyConstraint("id", name="pk_approval_requests"),
        _reference(table, "organization_id", "organizations"),
        _reference(table, "agent_id", "agents"),
        _reference(table, "run_id", "agent_runs"),
        _reference(table, "mission_id", "missions"),
        _reference(table, "revised_by", "users"),
        _reference(table, "replaces_id", "approval_requests"),
        _reference(table, "decided_by", "users"),
        sa.CheckConstraint(
            "status IN ('pending', 'executing', 'executed', 'failed', 'uncertain', 'rejected', "
            "'expired', 'invalidated', 'superseded', 'cancelled', 'blocked')",
            name="ck_approval_requests_status",
        ),
        sa.CheckConstraint(
            "risk IN ('low', 'medium', 'high', 'critical')", name="ck_approval_requests_risk"
        ),
        sa.CheckConstraint(
            "status NOT IN ('executing', 'executed', 'failed', 'uncertain', 'rejected') "
            "OR (decided_by IS NOT NULL AND decided_at IS NOT NULL)",
            name="ck_approval_requests_decided",
        ),
    )
    op.create_index("ix_approval_requests_org_created", table, ["organization_id", "created_at"])
    op.create_index("ix_approval_requests_mission_id", table, ["mission_id"])
    op.create_index(
        "uq_approval_requests_run_position",
        table,
        ["run_id", "position"],
        unique=True,
        postgresql_where=sa.text("replaces_id IS NULL"),
    )
    op.create_index("uq_approval_requests_replaces_id", table, ["replaces_id"], unique=True)
    # O que foi proposto não muda, e um estado final não volta atrás, nem por erro da aplicação.
    op.execute(
        """
        CREATE FUNCTION guard_approval_request() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'approval_requests cannot be deleted'
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF (OLD.id, OLD.organization_id, OLD.agent_id, OLD.run_id, OLD.mission_id,
                OLD.position, OLD.replaces_id, OLD.action_type, OLD.description, OLD.reason,
                OLD.payload, OLD.payload_hash, OLD.risk, OLD.risk_reasons, OLD.expires_at,
                OLD.idempotency_key, OLD.created_at)
               IS DISTINCT FROM
               (NEW.id, NEW.organization_id, NEW.agent_id, NEW.run_id, NEW.mission_id,
                NEW.position, NEW.replaces_id, NEW.action_type, NEW.description, NEW.reason,
                NEW.payload, NEW.payload_hash, NEW.risk, NEW.risk_reasons, NEW.expires_at,
                NEW.idempotency_key, NEW.created_at)
               OR (OLD.decided_by IS NOT NULL AND OLD.decided_by IS DISTINCT FROM NEW.decided_by)
            THEN
                RAISE EXCEPTION 'approval_requests: the proposed action is immutable'
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF NEW.status <> OLD.status AND NOT (
                (OLD.status = 'pending' AND NEW.status IN (
                    'executing', 'rejected', 'expired', 'invalidated', 'superseded', 'cancelled'))
                OR (OLD.status = 'executing'
                    AND NEW.status IN ('executed', 'failed', 'uncertain'))
                OR (OLD.status IN ('expired', 'failed', 'invalidated')
                    AND NEW.status = 'superseded'))
            THEN
                RAISE EXCEPTION 'approval_requests: % cannot become %', OLD.status, NEW.status
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            RETURN NEW;
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER approval_requests_guard BEFORE UPDATE OR DELETE ON approval_requests
        FOR EACH ROW EXECUTE FUNCTION guard_approval_request()
        """
    )
    op.create_table(
        "approval_policies",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("action_type", sa.String(50), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        _time("updated_at", nullable=False, now=True),
        sa.PrimaryKeyConstraint("organization_id", "action_type", name="pk_approval_policies"),
        _reference("approval_policies", "organization_id", "organizations"),
        _reference("approval_policies", "updated_by", "users"),
    )
    op.drop_constraint("ck_missions_status", "missions", type_="check")
    op.create_check_constraint(
        "ck_missions_status", "missions", MISSION_STATUS.format(extra="'awaiting_actions', ")
    )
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
    op.execute("UPDATE missions SET status = 'interrupted' WHERE status = 'awaiting_actions'")
    op.drop_constraint("ck_missions_status", "missions", type_="check")
    op.create_check_constraint("ck_missions_status", "missions", MISSION_STATUS.format(extra=""))
    op.drop_table("approval_policies")
    op.drop_table("approval_requests")
    op.execute("DROP FUNCTION guard_approval_request()")
