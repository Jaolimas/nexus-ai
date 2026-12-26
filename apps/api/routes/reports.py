from datetime import datetime
from typing import Annotated, Any, Self
from uuid import UUID

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel

from apps.api.dependencies.core import DbDep, MissionsDep
from apps.api.routes.agents import RunnerDep
from apps.api.routes.missions import WorkflowRef
from apps.api.routes.organization import AgentRef
from backend.agents.models import AgentRun
from backend.identity.rbac import KNOWLEDGE_MANAGE
from backend.knowledge.access import require_confidential
from backend.missions.models import MissionStatus, TaskStatus
from backend.missions.reports import Report, get_report, list_reports, to_markdown

router = APIRouter(prefix="/reports", tags=["reports"])


class Evidence(BaseModel):
    fact: int
    inference: int
    hypothesis: int


class ReportSummary(BaseModel):
    mission_id: UUID
    title: str
    status: MissionStatus
    workflow: WorkflowRef | None
    author: AgentRef
    finished_at: datetime | None
    summary: str
    evidence: Evidence
    confidential: bool

    @classmethod
    def build(cls, report: Report) -> Self:
        return cls(**_fields(report))


def _fields(report: Report) -> dict[str, Any]:
    return {
        "mission_id": report.mission.id,
        "title": report.mission.title,
        "status": report.mission.status,
        "workflow": WorkflowRef.of(report.mission),
        "author": AgentRef.from_agent(report.run.agent),
        "finished_at": report.mission.finished_at,
        "summary": report.result["summary"],
        "evidence": Evidence(**report.count()),
        "confidential": report.confidential,
    }


class ReportList(BaseModel):
    items: list[ReportSummary]
    # Quantos usaram documentos que o papel desta pessoa não alcança.
    hidden: int


class ReportTask(BaseModel):
    key: str
    title: str
    agent: AgentRef
    status: TaskStatus
    # A entrega aceita, onde estão as fontes de cada fato.
    run_id: UUID | None


class ReportDetail(ReportSummary):
    objective: str
    message: str | None
    result: dict[str, Any]
    run_id: UUID
    tasks: list[ReportTask]


@router.get("")
def read_reports(
    db: DbDep,
    session: RunnerDep,
    workflow: Annotated[str | None, Query(max_length=50)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> ReportList:
    reports = list_reports(db, session.user.organization_id, workflow=workflow, limit=limit)
    can_see_all = KNOWLEDGE_MANAGE in session.user.permission_codes
    visible = [report for report in reports if can_see_all or not report.confidential]
    return ReportList(
        items=[ReportSummary.build(report) for report in visible],
        hidden=len(reports) - len(visible),
    )


@router.get("/{mission_id}")
def read_report(
    mission_id: UUID, db: DbDep, session: RunnerDep, missions: MissionsDep
) -> ReportDetail:
    report = get_report(db, session.user.organization_id, mission_id)
    require_confidential(session.user, report.confidential)
    # As versões vêm em ordem: a última com resultado é a que valeu.
    accepted: dict[UUID, AgentRun] = {
        run.mission_task_id: run
        for run in missions.runs(db, report.mission)
        if run.purpose == "task" and run.result and run.mission_task_id
    }
    return ReportDetail(
        **_fields(report),
        objective=report.mission.objective,
        message=report.mission.message,
        result=report.result,
        run_id=report.run.id,
        tasks=[
            ReportTask(
                key=task.key,
                title=task.title,
                agent=AgentRef.from_agent(task.agent),
                status=task.status,
                run_id=accepted[task.id].id if task.id in accepted else None,
            )
            for task in missions.tasks(db, report.mission)
        ],
    )


@router.get("/{mission_id}/markdown", response_class=Response)
def download_report(
    mission_id: UUID, db: DbDep, session: RunnerDep, missions: MissionsDep
) -> Response:
    report = get_report(db, session.user.organization_id, mission_id)
    require_confidential(session.user, report.confidential)
    return Response(
        to_markdown(report, missions.tasks(db, report.mission)),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="relatorio-{str(mission_id)[:8]}.md"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
