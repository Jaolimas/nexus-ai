import asyncio
import time
from collections.abc import AsyncIterator, Sequence
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from apps.api.dependencies.core import ApprovalsDep, DbDep, MissionsDep
from apps.api.routes.agents import RunnerDep, TraceDetail
from apps.api.routes.approvals import Approval
from apps.api.routes.organization import AgentRef
from backend.agents.models import AgentRun, RunStatus
from backend.identity.rbac import APPROVALS_READ
from backend.knowledge.access import require_confidential
from backend.missions.contracts import TaskReview
from backend.missions.models import FINISHED, Mission, MissionStatus, MissionTask, TaskStatus
from backend.missions.service import MissionService
from backend.observability.trace import mission_trace
from backend.workflows.registry import load_workflows

router = APIRouter(prefix="/missions", tags=["missions"])

BudgetField = Annotated[Decimal | None, Field(ge=Decimal("0.50"), le=20, decimal_places=2)]

# O fluxo é reaberto pelo navegador; o limite faz a sessão ser conferida de novo.
_STREAM_SECONDS = 50


class MissionRequest(BaseModel):
    objective: str = Field(max_length=4000)
    budget_usd: BudgetField = None

    @field_validator("objective")
    @classmethod
    def has_content(cls, value: str) -> str:
        value = value.replace("\x00", "").strip()
        if len(value) < 20:
            raise ValueError("descreva o objetivo com pelo menos 20 caracteres")
        return value


class PlanDecision(BaseModel):
    action: Literal["approve", "change", "reject"]
    plan_version: int
    comment: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def change_needs_comment(self) -> Self:
        self.comment = self.comment.replace("\x00", "").strip()
        if self.action == "change" and len(self.comment) < 5:
            raise ValueError("diga o que precisa mudar no plano")
        return self


class ResumeRequest(BaseModel):
    budget_usd: BudgetField = None


class MissionCreated(BaseModel):
    id: UUID


class WorkflowRef(BaseModel):
    code: str
    name: str
    version: int

    @classmethod
    def of(cls, mission: Mission) -> Self | None:
        if mission.workflow_code is None or mission.workflow_version is None:
            return None
        # Um workflow retirado do código continua identificado nas missões antigas.
        template = load_workflows().get(mission.workflow_code)
        return cls(
            code=mission.workflow_code,
            name=template.name if template else mission.workflow_code,
            version=mission.workflow_version,
        )


class MissionSummary(BaseModel):
    id: UUID
    title: str
    workflow: WorkflowRef | None
    status: MissionStatus
    created_at: datetime
    finished_at: datetime | None
    estimated_cost_usd: Decimal


class MissionList(BaseModel):
    problem: str | None
    default_budget_usd: Decimal
    items: list[MissionSummary]


class Review(BaseModel):
    run_id: UUID
    reviewer: AgentRef
    approved: bool
    summary: str
    criteria: list[dict[str, Any]]


class Delivery(BaseModel):
    """Uma versão da entrega. Falhas técnicas também aparecem."""

    run_id: UUID
    version: int
    status: RunStatus
    summary: str | None
    error_message: str | None
    review: Review | None


class Task(BaseModel):
    key: str
    title: str
    description: str
    agent: AgentRef
    depends_on: list[str]
    acceptance_criteria: list[str]
    required: bool
    status: TaskStatus
    error_message: str | None
    deliveries: list[Delivery]


class Event(BaseModel):
    id: int
    kind: str
    message: str
    created_at: datetime


class MissionDetail(MissionSummary):
    objective: str
    message: str | None
    budget_usd: Decimal
    # Usou documentos confidenciais: só quem os administra vê esta missão.
    confidential: bool
    cancel_requested: bool
    plan_version: int
    plan_summary: str | None
    plan_limitations: list[str]
    plan_review: dict[str, Any] | None
    tasks: list[Task]
    report: dict[str, Any] | None
    report_run_id: UUID | None
    actions: list[Approval]
    events: list[Event]


def _summary(mission: Mission, costs: dict[UUID, Decimal]) -> dict[str, Any]:
    return {
        "id": mission.id,
        "title": mission.title,
        "workflow": WorkflowRef.of(mission),
        "status": mission.status,
        "created_at": mission.created_at,
        "finished_at": mission.finished_at,
        "estimated_cost_usd": costs.get(mission.id, Decimal(0)),
    }


def summarize(
    db: Session, missions: MissionService, items: Sequence[Mission]
) -> list[MissionSummary]:
    costs = missions.costs(db, [mission.id for mission in items])
    return [MissionSummary(**_summary(mission, costs)) for mission in items]


def _task(task: MissionTask, runs: Sequence[AgentRun]) -> Task:
    mine = [run for run in runs if run.mission_task_id == task.id]
    reviews = {run.attempt: run for run in mine if run.purpose == "review" and run.result}

    def review_of(run: AgentRun) -> Review | None:
        found = reviews.get(run.attempt)
        if found is None or run.result is None:
            return None
        review = TaskReview.model_validate(found.result)
        return Review(
            run_id=found.id,
            reviewer=AgentRef.from_agent(found.agent),
            approved=review.approved,
            summary=review.summary,
            criteria=[item.model_dump() for item in review.criteria],
        )

    return Task(
        key=task.key,
        title=task.title,
        description=task.description,
        agent=AgentRef.from_agent(task.agent),
        depends_on=[item.key for item in task.depends_on],
        acceptance_criteria=task.acceptance_criteria,
        required=task.required,
        status=task.status,
        error_message=task.error_message,
        deliveries=[
            Delivery(
                run_id=run.id,
                version=run.attempt,
                status=run.status,
                summary=run.result["summary"] if run.result else None,
                error_message=run.error_message,
                review=review_of(run),
            )
            for run in mine
            if run.purpose == "task"
        ],
    )


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def create_mission(
    body: MissionRequest, db: DbDep, session: RunnerDep, missions: MissionsDep
) -> MissionCreated:
    return MissionCreated(id=missions.create(db, session.user, body.objective, body.budget_usd))


@router.get("")
def read_missions(
    db: DbDep,
    session: RunnerDep,
    missions: MissionsDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> MissionList:
    organization_id = session.user.organization_id
    items = missions.list_missions(db, organization_id, limit)
    ready = missions.readiness(db, organization_id)
    return MissionList(
        problem=ready.problem,
        default_budget_usd=ready.default_budget_usd,
        items=summarize(db, missions, items),
    )


@router.get("/{mission_id}")
def read_mission(
    mission_id: UUID,
    db: DbDep,
    session: RunnerDep,
    missions: MissionsDep,
    approvals: ApprovalsDep,
) -> MissionDetail:
    mission = missions.get(db, session.user.organization_id, mission_id)
    confidential = missions.used_confidential(db, mission_id)
    require_confidential(session.user, confidential)
    runs = missions.runs(db, mission)
    report = next((run for run in runs if run.purpose == "report" and run.result), None)
    plan = mission.plan or {}
    return MissionDetail(
        **_summary(mission, missions.costs(db, [mission.id])),
        objective=mission.objective,
        message=mission.message,
        budget_usd=mission.budget_usd,
        confidential=confidential,
        cancel_requested=mission.cancel_requested_at is not None,
        plan_version=mission.plan_version,
        plan_summary=plan.get("summary"),
        plan_limitations=plan.get("limitations", []),
        plan_review=mission.plan_review,
        tasks=[_task(task, runs) for task in missions.tasks(db, mission)],
        report=report.result if report else None,
        report_run_id=report.id if report else None,
        actions=[Approval.build(item, clip=True) for item in approvals.of_mission(db, mission.id)]
        if APPROVALS_READ in session.user.permission_codes
        else [],
        events=[
            Event.model_validate(event, from_attributes=True)
            for event in missions.events(db, mission.id)
        ],
    )


@router.get("/{mission_id}/trace")
def read_trace(
    mission_id: UUID, db: DbDep, session: RunnerDep, missions: MissionsDep
) -> TraceDetail:
    mission = missions.get(db, session.user.organization_id, mission_id)
    require_confidential(session.user, missions.used_confidential(db, mission_id))
    return TraceDetail.model_validate(mission_trace(db, mission))


@router.post("/{mission_id}/plan-decision", status_code=status.HTTP_202_ACCEPTED)
def decide_plan(
    mission_id: UUID, body: PlanDecision, db: DbDep, session: RunnerDep, missions: MissionsDep
) -> None:
    missions.decide(db, session.user, mission_id, body.action, body.plan_version, body.comment)


@router.post("/{mission_id}/resume", status_code=status.HTTP_202_ACCEPTED)
def resume_mission(
    mission_id: UUID, body: ResumeRequest, db: DbDep, session: RunnerDep, missions: MissionsDep
) -> None:
    missions.resume(db, session.user, mission_id, body.budget_usd)


@router.post("/{mission_id}/cancel", status_code=status.HTTP_202_ACCEPTED)
def cancel_mission(mission_id: UUID, db: DbDep, session: RunnerDep, missions: MissionsDep) -> None:
    missions.cancel(db, session.user, mission_id)


@router.get("/{mission_id}/events", response_class=StreamingResponse)
def stream_events(
    mission_id: UUID,
    request: Request,
    db: DbDep,
    session: RunnerDep,
    missions: MissionsDep,
    after: Annotated[int, Query(ge=0)] = 0,
    last_event_id: Annotated[int | None, Header()] = None,
) -> Response:
    """Avisa cada mudança da missão (SSE). Uma resposta 204 encerra a reconexão."""
    organization_id = session.user.organization_id
    mission = missions.get(db, organization_id, mission_id)
    require_confidential(session.user, missions.used_confidential(db, mission_id))
    cursor = last_event_id if last_event_id is not None else after
    if mission.status in FINISHED and not missions.events(db, mission_id, cursor):
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    # Devolve a conexão ao pool: o fluxo dura bem mais que uma requisição comum.
    db.close()
    return StreamingResponse(
        _follow(request, missions, organization_id, mission_id, cursor),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


async def _follow(
    request: Request,
    missions: MissionService,
    organization_id: UUID,
    mission_id: UUID,
    cursor: int,
) -> AsyncIterator[str]:
    def read(after: int) -> tuple[list[Event], bool]:
        with request.app.state.session_factory() as db:
            finished = missions.get(db, organization_id, mission_id).status in FINISHED
            rows = missions.events(db, mission_id, after)
            return [Event.model_validate(row, from_attributes=True) for row in rows], finished

    yield "retry: 1000\n\n"
    deadline = time.monotonic() + _STREAM_SECONDS
    while time.monotonic() < deadline:
        events, finished = await run_in_threadpool(read, cursor)
        for event in events:
            cursor = event.id
            yield f"id: {event.id}\ndata: {event.model_dump_json()}\n\n"
        if finished:
            return
        if not events:
            yield ": ativo\n\n"
        await asyncio.sleep(1)
