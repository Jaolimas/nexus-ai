"""Liga cada missão ao workflow e à versão que a criaram."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("missions", sa.Column("workflow_code", sa.String(50)))
    op.add_column("missions", sa.Column("workflow_version", sa.Integer()))
    op.create_check_constraint(
        "workflow", "missions", "(workflow_code IS NULL) = (workflow_version IS NULL)"
    )
    op.create_index(
        "ix_missions_org_workflow", "missions", ["organization_id", "workflow_code", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_missions_org_workflow", table_name="missions")
    op.drop_constraint("workflow", "missions", type_="check")
    op.drop_column("missions", "workflow_version")
    op.drop_column("missions", "workflow_code")
