from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict

from apps.api.dependencies.core import AgentsDep, DbDep, SettingsDep, require_permission
from backend.agents.usage import (
    spent_last_24h,
    usage_by_agent,
    usage_by_day,
    usage_by_mission,
    usage_by_stage,
)
from backend.identity.models import UserSession
from backend.identity.rbac import USAGE_READ
from backend.observability import metrics
from backend.observability.trace import PURPOSES
from backend.organization.service import get_agent

router = APIRouter(prefix="/analytics", tags=["analytics"])

UsageReaderDep = Annotated[UserSession, Depends(require_permission(USAGE_READ))]
Days = Annotated[int, Query(ge=1, le=90)]

TIMEZONE = "America/Sao_Paulo"


class AgentCost(BaseModel):
    code: str
    name: str
    calls: int
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: Decimal


class DayCost(BaseModel):
    day: date
    estimated_cost_usd: Decimal


class StageCost(BaseModel):
    stage: str
    runs: int
    calls: int
    median_latency_ms: float
    estimated_cost_usd: Decimal


class MissionCost(BaseModel):
    id: UUID
    title: str
    estimated_cost_usd: Decimal


class Usage(BaseModel):
    days: int
    model: str
    ai_problem: str | None
    spent_24h_usd: Decimal
    budget_24h_usd: Decimal
    by_agent: list[AgentCost]
    by_day: list[DayCost]
    by_stage: list[StageCost]
    top_missions: list[MissionCost]


class Share(BaseModel):
    """`total` zero significa que ainda não há o que medir."""

    model_config = ConfigDict(from_attributes=True)

    part: int
    total: int


class Overview(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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


class AgentRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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


class Performance(BaseModel):
    days: int
    overview: Overview
    by_agent: list[AgentRow]


@router.get("/performance")
def read_performance(db: DbDep, session: UsageReaderDep, days: Days = 30) -> Performance:
    organization_id = session.user.organization_id
    since = datetime.now(UTC) - timedelta(days=days)
    agents = metrics.agent_performance(db, organization_id, since)
    return Performance(
        days=days,
        overview=Overview.model_validate(metrics.performance(db, organization_id, since, agents)),
        by_agent=[AgentRow.model_validate(row) for row in agents],
    )


@router.get("/performance/{code}")
def read_agent_performance(
    code: str, db: DbDep, session: UsageReaderDep, days: Days = 30
) -> AgentRow:
    organization_id = session.user.organization_id
    agent = get_agent(db, organization_id, code)
    since = datetime.now(UTC) - timedelta(days=days)
    [row] = metrics.agent_performance(db, organization_id, since, agent.id)
    return AgentRow.model_validate(row)


@router.get("/usage")
def read_usage(
    db: DbDep,
    session: UsageReaderDep,
    agents: AgentsDep,
    settings: SettingsDep,
    days: Days = 30,
) -> Usage:
    organization_id = session.user.organization_id
    since = datetime.now(UTC) - timedelta(days=days)
    ai = agents.status()
    return Usage(
        days=days,
        model=ai.model,
        ai_problem=ai.problem,
        spent_24h_usd=spent_last_24h(db, organization_id),
        budget_24h_usd=settings.ai_budget_24h_usd,
        by_agent=[
            AgentCost(
                code=row.code,
                name=row.name,
                calls=row.calls,
                input_tokens=row.input_tokens,
                output_tokens=row.output_tokens,
                estimated_cost_usd=row.cost,
            )
            for row in usage_by_agent(db, organization_id, since)
        ],
        by_day=[
            DayCost(day=row.day, estimated_cost_usd=row.cost)
            for row in usage_by_day(db, organization_id, since, TIMEZONE)
        ],
        by_stage=[
            StageCost(
                stage=PURPOSES[row.purpose],
                runs=row.runs,
                calls=row.calls,
                median_latency_ms=row.median_latency_ms,
                estimated_cost_usd=row.cost,
            )
            for row in usage_by_stage(db, organization_id, since)
        ],
        top_missions=[
            MissionCost(id=row.id, title=row.title, estimated_cost_usd=row.cost)
            for row in usage_by_mission(db, organization_id, since)
        ],
    )
