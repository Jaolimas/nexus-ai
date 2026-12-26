from typing import Annotated, Self
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from apps.api.dependencies.core import DbDep, require_permission
from backend.identity.models import UserSession
from backend.identity.rbac import ORGANIZATION_READ
from backend.organization import service
from backend.organization.models import Agent, AgentRole, AgentStatus, Department

router = APIRouter(tags=["organization"])

ReaderDep = Annotated[UserSession, Depends(require_permission(ORGANIZATION_READ))]


class AgentRef(BaseModel):
    code: str
    name: str
    role: AgentRole
    status: AgentStatus

    @classmethod
    def from_agent(cls, agent: Agent) -> Self:
        return cls(code=agent.employee_code, name=agent.name, role=agent.role, status=agent.status)


class DepartmentRef(BaseModel):
    code: str
    name: str


class DepartmentSummary(DepartmentRef):
    description: str
    lead: AgentRef | None
    agents: list[AgentRef]

    @classmethod
    def from_department(cls, department: Department) -> Self:
        return cls(
            code=department.code,
            name=department.name,
            description=department.description,
            lead=AgentRef.from_agent(department.lead) if department.lead else None,
            agents=[AgentRef.from_agent(agent) for agent in department.agents],
        )


class AgentSummary(AgentRef):
    id: UUID
    mission: str
    department: DepartmentRef
    manager: AgentRef | None

    @classmethod
    def from_agent(cls, agent: Agent) -> Self:
        return cls(**_summary_fields(agent))


class AgentDetail(AgentSummary):
    reports: list[AgentRef]

    @classmethod
    def from_agent(cls, agent: Agent) -> Self:
        return cls(
            **_summary_fields(agent),
            reports=[AgentRef.from_agent(report) for report in agent.reports],
        )


class AgentPage(BaseModel):
    items: list[AgentSummary]
    total: int


def _summary_fields(agent: Agent) -> dict[str, object]:
    return {
        "id": agent.id,
        "code": agent.employee_code,
        "name": agent.name,
        "role": agent.role,
        "status": agent.status,
        "mission": agent.mission,
        "department": DepartmentRef(code=agent.department.code, name=agent.department.name),
        "manager": AgentRef.from_agent(agent.manager) if agent.manager else None,
    }


@router.get("/departments")
def read_departments(db: DbDep, session: ReaderDep) -> list[DepartmentSummary]:
    rows = service.list_departments(db, session.user.organization_id)
    return [DepartmentSummary.from_department(row) for row in rows]


@router.get("/departments/{code}")
def read_department(code: str, db: DbDep, session: ReaderDep) -> DepartmentSummary:
    return DepartmentSummary.from_department(
        service.get_department(db, session.user.organization_id, code)
    )


@router.get("/agents")
def read_agents(
    db: DbDep,
    session: ReaderDep,
    q: Annotated[str | None, Query(max_length=100)] = None,
    department: Annotated[str | None, Query(max_length=20)] = None,
    status: AgentStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> AgentPage:
    rows, total = service.list_agents(
        db,
        session.user.organization_id,
        search=q,
        department=department,
        status=status,
        limit=limit,
        offset=offset,
    )
    return AgentPage(items=[AgentSummary.from_agent(row) for row in rows], total=total)


@router.get("/agents/{code}")
def read_agent(code: str, db: DbDep, session: ReaderDep) -> AgentDetail:
    return AgentDetail.from_agent(service.get_agent(db, session.user.organization_id, code))
