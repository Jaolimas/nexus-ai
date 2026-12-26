from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.dependencies.core import AgentsDep, DbDep, MissionsDep
from apps.api.routes.agents import ManagerDep, RunnerDep
from apps.api.routes.missions import BudgetField, MissionCreated, MissionSummary, summarize
from apps.api.routes.organization import AgentRef
from backend.core.errors import InvalidRequest, NotFound
from backend.identity.rbac import AGENTS_MANAGE
from backend.missions.models import Mission
from backend.organization.models import Agent
from backend.workflows.registry import WorkflowInput, WorkflowTemplate, load_workflows

router = APIRouter(prefix="/workflows", tags=["workflows"])


class WorkflowSummary(BaseModel):
    code: str
    version: int
    name: str
    purpose: str
    deliverable: str
    tasks: int
    team: int
    inactive: int
    runs: int


class WorkflowStep(BaseModel):
    key: str
    title: str
    objective: str
    agent: AgentRef
    depends_on: list[str]
    criteria: list[str]
    required: bool


class WorkflowDetail(BaseModel):
    code: str
    version: int
    name: str
    purpose: str
    deliverable: str
    notice: str | None
    inputs: list[WorkflowInput]
    tasks: list[WorkflowStep]
    reporter: AgentRef
    # Quem precisa estar em atividade e ainda não está.
    inactive: list[AgentRef]
    can_activate: bool
    problem: str | None
    default_budget_usd: Decimal
    runs: list[MissionSummary]


class WorkflowRun(BaseModel):
    answers: dict[str, str] = Field(max_length=20)
    budget_usd: BudgetField = None


def _template(code: str) -> WorkflowTemplate:
    template = load_workflows().get(code)
    if template is None:
        raise NotFound("Este workflow não existe.")
    return template


def _agents(db: Session, organization_id: UUID) -> dict[str, Agent]:
    found = db.scalars(select(Agent).where(Agent.organization_id == organization_id))
    return {agent.employee_code: agent for agent in found}


@router.get("")
def read_workflows(db: DbDep, session: RunnerDep) -> list[WorkflowSummary]:
    organization_id = session.user.organization_id
    agents = _agents(db, organization_id)
    counts: dict[str | None, int] = {
        code: count
        for code, count in db.execute(
            select(Mission.workflow_code, func.count())
            .where(Mission.organization_id == organization_id, Mission.workflow_code.is_not(None))
            .group_by(Mission.workflow_code)
        )
    }
    return [
        WorkflowSummary(
            code=item.code,
            version=item.version,
            name=item.name,
            purpose=item.purpose,
            deliverable=item.deliverable,
            tasks=len(item.tasks),
            team=len(item.team),
            inactive=sum(agents[code].status != "active" for code in item.team),
            runs=counts.get(item.code, 0),
        )
        for item in load_workflows().values()
    ]


@router.get("/{code}")
def read_workflow(
    code: str, db: DbDep, session: RunnerDep, missions: MissionsDep
) -> WorkflowDetail:
    template = _template(code)
    organization_id = session.user.organization_id
    agents = _agents(db, organization_id)
    ready = missions.readiness(db, organization_id, template)
    recent = missions.list_missions(db, organization_id, 10, workflow=code)
    return WorkflowDetail(
        code=template.code,
        version=template.version,
        name=template.name,
        purpose=template.purpose,
        deliverable=template.deliverable,
        notice=template.notice,
        inputs=template.inputs,
        tasks=[
            WorkflowStep(
                key=task.key,
                title=task.title,
                objective=task.objective,
                agent=AgentRef.from_agent(agents[task.agent]),
                depends_on=task.depends_on,
                criteria=task.criteria,
                required=task.required,
            )
            for task in template.tasks
        ],
        reporter=AgentRef.from_agent(agents[template.reporter]),
        inactive=[
            AgentRef.from_agent(agents[item])
            for item in template.team
            if agents[item].status != "active"
        ],
        can_activate=AGENTS_MANAGE in session.user.permission_codes,
        problem=ready.problem,
        default_budget_usd=ready.default_budget_usd,
        runs=summarize(db, missions, recent),
    )


@router.post("/{code}/runs", status_code=status.HTTP_202_ACCEPTED)
def start_workflow(
    code: str, body: WorkflowRun, db: DbDep, session: RunnerDep, missions: MissionsDep
) -> MissionCreated:
    """Cria uma missão com o plano do workflow. Nenhum agente trabalha antes da aprovação."""
    template = _template(code)
    try:
        objective = template.compose(body.answers)
    except ValueError as error:
        raise InvalidRequest(f"{str(error)[0].upper()}{str(error)[1:]}.") from error
    return MissionCreated(
        id=missions.create(
            db,
            session.user,
            objective,
            body.budget_usd,
            workflow=template,
            title=template.title(body.answers),
        )
    )


@router.post("/{code}/team", status_code=status.HTTP_204_NO_CONTENT)
def activate_team(code: str, db: DbDep, session: ManagerDep, agents: AgentsDep) -> None:
    """Ativa quem falta na equipe do workflow. Cada ativação fica na auditoria."""
    for member in _template(code).team:
        agents.set_status(db, session.user, member, "active")
