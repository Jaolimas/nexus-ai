"""Indicadores calculados na hora, a partir do que foi registrado. Sem dados, não há número."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Float, Integer, case, cast, func, select, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from backend.agents.models import AgentRun, AgentRunStep, LlmUsage
from backend.approvals.models import ApprovalRequest
from backend.missions.models import Mission
from backend.organization.models import Agent

_WORK = ("direct", "task")
_EXECUTED = ("executed", "failed", "uncertain")
_OVERRIDDEN = ("rejected", "superseded")


@dataclass(frozen=True)
class Share:
    """Uma proporção com os dois números que a formam."""

    part: int
    total: int


@dataclass(frozen=True)
class Performance:
    task_completion: Share
    mission_completion: Share
    tool_success: Share
    evidence_coverage: Share
    approval_compliance: Share
    human_override: Share
    model_failures: Share
    median_task_seconds: float | None
    median_model_ms: float | None
    average_mission_cost: Decimal | None


@dataclass(frozen=True)
class AgentPerformance:
    code: str
    name: str
    tasks: int
    completed: int
    median_seconds: float | None
    tool_calls: int
    tool_ok: int
    findings: int
    sourced: int
    cost: Decimal


def performance(
    db: Session, organization_id: UUID, since: datetime, agents: Sequence[AgentPerformance]
) -> Performance:
    """O resumo da empresa. `agents` é o resultado de `agent_performance` para o mesmo período."""
    finished_missions = (
        Mission.organization_id == organization_id,
        Mission.finished_at >= since,
        Mission.status != "cancelled",
    )
    missions = db.execute(
        select(func.count(), _count_if(Mission.status == "completed")).where(*finished_missions)
    ).one()
    costs = (
        select(func.sum(LlmUsage.estimated_cost).label("cost"))
        .join(AgentRun, AgentRun.id == LlmUsage.run_id)
        .join(Mission, Mission.id == AgentRun.mission_id)
        .where(*finished_missions)
        .group_by(Mission.id)
        .subquery()
    )
    approvals = db.execute(
        select(
            _count_if(ApprovalRequest.status.in_(_EXECUTED)),
            _count_if(
                ApprovalRequest.status.in_(_EXECUTED) & ApprovalRequest.decided_by.is_not(None)
            ),
            _count_if(ApprovalRequest.status.in_(_OVERRIDDEN)),
        ).where(
            ApprovalRequest.organization_id == organization_id, ApprovalRequest.created_at >= since
        )
    ).one()
    calls = db.execute(
        select(
            func.count(), _count_if(LlmUsage.status == "error"), _median(LlmUsage.latency_ms)
        ).where(LlmUsage.organization_id == organization_id, LlmUsage.created_at >= since)
    ).one()
    executed, approved, overridden = approvals
    return Performance(
        task_completion=Share(sum(a.completed for a in agents), sum(a.tasks for a in agents)),
        mission_completion=Share(missions[1], missions[0]),
        tool_success=Share(sum(a.tool_ok for a in agents), sum(a.tool_calls for a in agents)),
        evidence_coverage=Share(sum(a.sourced for a in agents), sum(a.findings for a in agents)),
        approval_compliance=Share(approved, executed),
        human_override=Share(overridden, overridden + executed),
        model_failures=Share(calls[1], calls[0]),
        median_task_seconds=db.scalar(
            select(_median(_seconds())).where(*_finished_work(organization_id, since))
        ),
        median_model_ms=calls[2],
        average_mission_cost=db.scalar(select(func.avg(costs.c.cost))),
    )


def agent_performance(
    db: Session, organization_id: UUID, since: datetime, agent_id: UUID | None = None
) -> Sequence[AgentPerformance]:
    work = _finished_work(organization_id, since)
    if agent_id:
        work = (*work, AgentRun.agent_id == agent_id)
    tasks = {
        row[0]: row[1:]
        for row in db.execute(
            select(
                AgentRun.agent_id,
                func.count(),
                _count_if(AgentRun.status == "completed"),
                _median(_seconds()),
            )
            .where(*work)
            .group_by(AgentRun.agent_id)
        )
    }
    tools = {
        row[0]: row[1:]
        for row in db.execute(
            select(
                AgentRun.agent_id,
                _count_if(AgentRunStep.status != "denied"),
                _count_if(AgentRunStep.status == "ok"),
            )
            .join(AgentRun, AgentRun.id == AgentRunStep.run_id)
            .where(*work)
            .group_by(AgentRun.agent_id)
        )
    }
    finding = func.jsonb_array_elements(
        AgentRun.result["structured_result"]["findings"], type_=JSONB
    ).table_valued("value")
    findings = {
        row[0]: row[1:]
        for row in db.execute(
            select(
                AgentRun.agent_id,
                func.count(),
                _count_if(func.jsonb_array_length(cast(finding.c.value, JSONB)["sources"]) > 0),
            )
            .select_from(AgentRun)
            .join(finding, true())
            .where(*work, AgentRun.result.is_not(None))
            .group_by(AgentRun.agent_id)
        )
    }
    costs: dict[UUID, Decimal] = {
        agent: cost
        for agent, cost in db.execute(
            select(LlmUsage.agent_id, func.sum(LlmUsage.estimated_cost))
            .where(LlmUsage.organization_id == organization_id, LlmUsage.created_at >= since)
            .group_by(LlmUsage.agent_id)
        )
    }
    people = db.execute(
        select(Agent.id, Agent.employee_code, Agent.name)
        .where(Agent.id.in_({*tasks, *costs} if agent_id is None else {agent_id}))
        .order_by(Agent.employee_code)
    )
    return [
        AgentPerformance(
            code,
            name,
            *tasks.get(row_id, (0, 0, None)),
            *tools.get(row_id, (0, 0)),
            *findings.get(row_id, (0, 0)),
            costs.get(row_id, Decimal(0)),
        )
        for row_id, code, name in people
    ]


def _finished_work(organization_id: UUID, since: datetime) -> tuple[ColumnElement[bool], ...]:
    """Tarefas encerradas. As canceladas não dizem nada sobre o desempenho de quem as fazia."""
    return (
        AgentRun.organization_id == organization_id,
        AgentRun.finished_at >= since,
        AgentRun.purpose.in_(_WORK),
        AgentRun.status != "cancelled",
    )


def _seconds() -> ColumnElement[Any]:
    return func.extract("epoch", AgentRun.finished_at - AgentRun.created_at)


def _median(value: Any) -> ColumnElement[Any]:
    return func.percentile_cont(0.5).within_group(cast(value, Float).asc())


def _count_if(condition: ColumnElement[bool]) -> ColumnElement[int]:
    return cast(func.coalesce(func.sum(case((condition, 1), else_=0)), 0), Integer)
