from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.core.errors import NotFound
from backend.organization.models import Agent, AgentStatus, Department


def list_departments(db: Session, organization_id: UUID) -> Sequence[Department]:
    return db.scalars(
        select(Department)
        .where(Department.organization_id == organization_id)
        .order_by(Department.position)
        .options(joinedload(Department.lead), selectinload(Department.agents))
    ).all()


def get_department(db: Session, organization_id: UUID, code: str) -> Department:
    department = db.scalar(
        select(Department)
        .where(Department.organization_id == organization_id, Department.code == code.upper())
        .options(joinedload(Department.lead), selectinload(Department.agents))
    )
    if department is None:
        raise NotFound("Este departamento não existe.")
    return department


def list_agents(
    db: Session,
    organization_id: UUID,
    *,
    search: str | None = None,
    department: str | None = None,
    status: AgentStatus | None = None,
    limit: int,
    offset: int,
) -> tuple[Sequence[Agent], int]:
    conditions = [Agent.organization_id == organization_id]
    if search and (term := search.strip()):
        conditions.append(
            or_(
                *(
                    column.icontains(term, autoescape=True)
                    for column in (Agent.name, Agent.employee_code, Agent.mission)
                )
            )
        )
    if department:
        conditions.append(Department.code == department.upper())
    if status:
        conditions.append(Agent.status == status)

    matching = select(Agent).join(Agent.department).where(*conditions)
    total = db.scalar(select(func.count()).select_from(matching.subquery())) or 0
    rows = db.scalars(
        matching.order_by(Department.position, Agent.employee_code)
        .options(joinedload(Agent.department), joinedload(Agent.manager))
        .limit(limit)
        .offset(offset)
    ).all()
    return rows, total


def get_agent(db: Session, organization_id: UUID, code: str) -> Agent:
    agent = db.scalar(
        select(Agent)
        .where(Agent.organization_id == organization_id, Agent.employee_code == code.upper())
        .options(
            joinedload(Agent.department), joinedload(Agent.manager), selectinload(Agent.reports)
        )
    )
    if agent is None:
        raise NotFound("Este funcionário não existe.")
    return agent
