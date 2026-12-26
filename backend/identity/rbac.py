"""Papéis padrão de cada organização. Os códigos de permissão são inseridos por migration."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.identity.models import Organization, Permission, Role

SYSTEM_READ = "system.read"
AUDIT_READ = "audit.read"
ORGANIZATION_READ = "organization.read"
AGENTS_RUN = "agents.run"
AGENTS_MANAGE = "agents.manage"
USAGE_READ = "usage.read"
DATA_READ = "data.read"
INTEGRATIONS_MANAGE = "integrations.manage"
APPROVALS_READ = "approvals.read"
APPROVALS_DECIDE = "approvals.decide"
APPROVALS_MANAGE = "approvals.manage"
KNOWLEDGE_READ = "knowledge.read"
KNOWLEDGE_MANAGE = "knowledge.manage"

OWNER = "owner"
VIEWER = "viewer"

_ROLE_NAMES = {OWNER: "Proprietário", VIEWER: "Leitor"}
_VIEWER_PERMISSIONS = {SYSTEM_READ, ORGANIZATION_READ}


def create_default_roles(db: Session, organization: Organization) -> dict[str, Role]:
    permissions = list(db.scalars(select(Permission)))
    roles = {
        OWNER: Role(
            organization_id=organization.id,
            code=OWNER,
            name=_ROLE_NAMES[OWNER],
            permissions=permissions,
        ),
        VIEWER: Role(
            organization_id=organization.id,
            code=VIEWER,
            name=_ROLE_NAMES[VIEWER],
            permissions=[p for p in permissions if p.code in _VIEWER_PERMISSIONS],
        ),
    }
    db.add_all(roles.values())
    db.flush()
    return roles
