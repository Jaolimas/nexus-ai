from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from apps.api.dependencies.core import (
    AgentsDep,
    ApprovalsDep,
    DbDep,
    GatewayDep,
    KnowledgeDep,
    require_permission,
)
from apps.api.routes.approvals import Approval
from apps.api.routes.organization import AgentRef, ReaderDep
from backend.agents.models import AgentRun, AgentRunStep, RunPurpose, RunStatus, StepStatus
from backend.agents.tools import TOOLS
from backend.core.errors import NotFound
from backend.identity.models import UserSession
from backend.identity.rbac import AGENTS_MANAGE, AGENTS_RUN, APPROVALS_READ
from backend.knowledge.access import require_confidential
from backend.observability.trace import SpanKind, run_trace
from backend.organization import service as organization
from backend.skills.registry import load_skills
from backend.skills.service import disabled_skills, set_skill

router = APIRouter(tags=["agents"])

RunnerDep = Annotated[UserSession, Depends(require_permission(AGENTS_RUN))]
ManagerDep = Annotated[UserSession, Depends(require_permission(AGENTS_MANAGE))]


class ToolInfo(BaseModel):
    name: str
    label: str
    description: str
    # Falso quando depende de uma fonte externa desligada ou sem chave.
    available: bool


class AgentSkillInfo(BaseModel):
    code: str
    name: str
    description: str
    enabled: bool


class Capabilities(BaseModel):
    """O que está configurado para o agente. Nada aqui é decorativo: tudo é aplicado."""

    version: int
    purpose: str
    responsibilities: list[str]
    restrictions: list[str]
    success_criteria: list[str]
    tools: list[ToolInfo]
    skills: list[AgentSkillInfo]
    model: str
    timeout_seconds: int
    max_cost_usd: Decimal
    max_tool_calls: int
    max_delegated_tasks: int


class Workspace(BaseModel):
    capabilities: Capabilities | None
    ai_problem: str | None


class StatusChange(BaseModel):
    status: Literal["active", "paused"]


class SkillChange(BaseModel):
    enabled: bool


class RunRequest(BaseModel):
    objective: str = Field(max_length=4000)

    @field_validator("objective")
    @classmethod
    def has_content(cls, value: str) -> str:
        value = value.replace("\x00", "").strip()
        if len(value) < 10:
            raise ValueError("descreva a tarefa com pelo menos 10 caracteres")
        return value


class RunCreated(BaseModel):
    id: UUID


class RunSummary(BaseModel):
    id: UUID
    agent: AgentRef
    objective: str
    status: RunStatus
    error_message: str | None
    created_at: datetime
    finished_at: datetime | None
    delegated: bool
    # Nas tarefas delegadas o custo aparece na tarefa principal.
    estimated_cost_usd: Decimal | None

    @classmethod
    def from_run(cls, run: AgentRun, costs: dict[UUID, Decimal]) -> Self:
        return cls(**_run_fields(run, costs))


def tool_label(code: str) -> str:
    if tool := TOOLS.get(code):
        return tool.label
    skill = load_skills().get(code)
    return skill.metadata.name if skill else code


class Step(BaseModel):
    position: int
    tool: str
    label: str
    skill_version: int | None
    arguments: Any
    result: Any
    status: StepStatus
    child_run_id: UUID | None
    duration_ms: int

    @classmethod
    def from_step(cls, step: AgentRunStep) -> Self:
        return cls(
            position=step.position,
            tool=step.tool,
            label=tool_label(step.tool),
            skill_version=step.skill_version,
            arguments=step.arguments,
            result=step.result,
            status=step.status,
            child_run_id=step.child_run_id,
            duration_ms=step.duration_ms,
        )


class UsedMemory(BaseModel):
    ref: str
    # Vazio quando a memória foi apagada depois.
    content: str | None


class TraceSpan(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    parent_id: UUID | None
    kind: SpanKind
    name: str
    status: str
    started_at: datetime
    ended_at: datetime | None
    agent: str | None
    detail: str | None
    model: str | None
    input_tokens: int | None
    output_tokens: int | None
    cost: Decimal | None

    @field_validator("name")
    @classmethod
    def readable_name(cls, value: str) -> str:
        """A ferramenta é gravada pelo código dela; a tela mostra o nome."""
        return tool_label(value)


class TraceDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    correlation_id: UUID | None
    spans: list[TraceSpan]


class RunDetail(RunSummary):
    parent_run_id: UUID | None
    mission_id: UUID | None
    purpose: RunPurpose
    result: dict[str, Any] | None
    model: str
    definition_version: int
    # Usou documentos confidenciais: só quem os administra vê esta tarefa.
    confidential: bool
    memories: list[UsedMemory]
    cancel_requested: bool
    approvals: list[Approval]
    steps: list[Step]


def _run_fields(run: AgentRun, costs: dict[UUID, Decimal]) -> dict[str, Any]:
    delegated = run.parent_run_id is not None
    return {
        "id": run.id,
        "agent": AgentRef.from_agent(run.agent),
        "objective": run.objective,
        "status": run.status,
        "error_message": run.error_message,
        "created_at": run.created_at,
        "finished_at": run.finished_at,
        "delegated": delegated,
        "estimated_cost_usd": None if delegated else costs.get(run.id, Decimal(0)),
    }


@router.get("/agents/{code}/workspace")
def read_workspace(
    code: str, db: DbDep, session: ReaderDep, agents: AgentsDep, gateway: GatewayDep
) -> Workspace:
    agent = organization.get_agent(db, session.user.organization_id, code)
    definition = agents.definition(agent.employee_code)
    ai = agents.status()
    if definition is None:
        return Workspace(capabilities=None, ai_problem=ai.problem)
    skills = load_skills()
    disabled = disabled_skills(db, agent.id)
    connected = gateway.available(db, agent.organization_id)
    return Workspace(
        ai_problem=ai.problem,
        capabilities=Capabilities(
            **definition.model_dump(
                include={
                    "version",
                    "purpose",
                    "responsibilities",
                    "restrictions",
                    "success_criteria",
                }
            ),
            tools=[
                ToolInfo(
                    name=name,
                    label=TOOLS[name].label,
                    description=TOOLS[name].description,
                    available=(source := TOOLS[name].connector) is None or source in connected,
                )
                for name in definition.tools
            ],
            skills=[
                AgentSkillInfo(
                    code=name,
                    name=skills[name].metadata.name,
                    description=skills[name].metadata.description,
                    enabled=name not in disabled,
                )
                for name in definition.skills
            ],
            model=definition.model or ai.model,
            timeout_seconds=definition.limits.timeout_seconds,
            max_cost_usd=definition.limits.max_cost_usd,
            max_tool_calls=definition.limits.max_tool_calls,
            max_delegated_tasks=definition.delegation.max_tasks if definition.delegation else 0,
        ),
    )


@router.put("/agents/{code}/status")
def change_status(
    code: str, change: StatusChange, db: DbDep, session: ManagerDep, agents: AgentsDep
) -> AgentRef:
    return AgentRef.from_agent(agents.set_status(db, session.user, code, change.status))


@router.put("/agents/{code}/skills/{skill}")
def change_skill(
    code: str, skill: str, change: SkillChange, db: DbDep, session: ManagerDep, agents: AgentsDep
) -> SkillChange:
    agent = organization.get_agent(db, session.user.organization_id, code)
    definition = agents.definition(agent.employee_code)
    if definition is None or skill not in definition.skills:
        raise NotFound(f"{agent.name} não tem esta skill.")
    set_skill(db, session.user, agent, skill, change.enabled)
    return change


@router.post("/agents/{code}/runs", status_code=status.HTTP_202_ACCEPTED)
def start_run(
    code: str, body: RunRequest, db: DbDep, session: RunnerDep, agents: AgentsDep
) -> RunCreated:
    return RunCreated(id=agents.start(db, session.user, code, body.objective))


@router.get("/agent-runs")
def read_runs(
    db: DbDep,
    session: RunnerDep,
    agents: AgentsDep,
    agent: Annotated[str | None, Query(max_length=30)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[RunSummary]:
    organization_id = session.user.organization_id
    agents.close_overdue(db, organization_id)
    db.commit()
    runs = agents.list_runs(db, organization_id, agent=agent, limit=limit)
    costs = agents.costs(db, [run.root_run_id for run in runs])
    return [RunSummary.from_run(run, costs) for run in runs]


@router.get("/agent-runs/{run_id}")
def read_run(
    run_id: UUID,
    db: DbDep,
    session: RunnerDep,
    agents: AgentsDep,
    approvals: ApprovalsDep,
    knowledge: KnowledgeDep,
) -> RunDetail:
    organization_id = session.user.organization_id
    agents.close_overdue(db, organization_id)
    db.commit()
    run = agents.get_run(db, organization_id, run_id)
    require_confidential(session.user, run.confidential)
    texts = knowledge.memories(db, organization_id, [UUID(item["id"]) for item in run.memories])
    return RunDetail(
        **_run_fields(run, agents.costs(db, [run.root_run_id])),
        parent_run_id=run.parent_run_id,
        mission_id=run.mission_id,
        purpose=run.purpose,
        result=run.result,
        model=run.model,
        definition_version=run.definition_version,
        confidential=run.confidential,
        memories=[
            UsedMemory(ref=item["ref"], content=texts.get(item["id"])) for item in run.memories
        ],
        cancel_requested=run.cancel_requested_at is not None,
        approvals=[Approval.build(item, clip=True) for item in approvals.of_run(db, run.id)]
        if APPROVALS_READ in session.user.permission_codes
        else [],
        steps=[Step.from_step(step) for step in run.steps],
    )


@router.get("/agent-runs/{run_id}/trace")
def read_trace(run_id: UUID, db: DbDep, session: RunnerDep, agents: AgentsDep) -> TraceDetail:
    run = agents.get_run(db, session.user.organization_id, run_id)
    require_confidential(session.user, run.confidential)
    return TraceDetail.model_validate(run_trace(db, run))


@router.post("/agent-runs/{run_id}/cancel", status_code=status.HTTP_202_ACCEPTED)
def cancel_run(run_id: UUID, db: DbDep, session: RunnerDep, agents: AgentsDep) -> None:
    agents.cancel(db, session.user, run_id)
