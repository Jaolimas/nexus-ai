from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.agents.models import AgentRun, LlmUsage, RunPurpose
from backend.missions.models import Mission
from backend.organization.models import Agent


@dataclass(frozen=True)
class AgentUsage:
    code: str
    name: str
    calls: int
    input_tokens: int
    output_tokens: int
    cost: Decimal


@dataclass(frozen=True)
class DailyUsage:
    day: date
    cost: Decimal


@dataclass(frozen=True)
class StageUsage:
    purpose: RunPurpose
    runs: int
    calls: int
    median_latency_ms: float
    cost: Decimal


@dataclass(frozen=True)
class MissionUsage:
    id: UUID
    title: str
    cost: Decimal


def usage_by_agent(db: Session, organization_id: UUID, since: datetime) -> Sequence[AgentUsage]:
    cost = func.sum(LlmUsage.estimated_cost)
    rows = db.execute(
        select(
            Agent.employee_code,
            Agent.name,
            func.count(),
            func.sum(LlmUsage.input_tokens),
            func.sum(LlmUsage.output_tokens),
            cost,
        )
        .join(Agent, Agent.id == LlmUsage.agent_id)
        .where(LlmUsage.organization_id == organization_id, LlmUsage.created_at >= since)
        .group_by(Agent.employee_code, Agent.name)
        .order_by(cost.desc(), Agent.employee_code)
    )
    return [AgentUsage(*row) for row in rows]


def usage_by_day(
    db: Session, organization_id: UUID, since: datetime, timezone: str
) -> Sequence[DailyUsage]:
    day = func.date(func.timezone(timezone, LlmUsage.created_at)).label("day")
    rows = db.execute(
        select(day, func.sum(LlmUsage.estimated_cost))
        .where(LlmUsage.organization_id == organization_id, LlmUsage.created_at >= since)
        .group_by(day)
        .order_by(day)
    )
    return [DailyUsage(*row) for row in rows]


def usage_by_stage(db: Session, organization_id: UUID, since: datetime) -> Sequence[StageUsage]:
    """Por etapa: planejar, executar, revisar e relatar custam e demoram diferente."""
    cost = func.sum(LlmUsage.estimated_cost)
    rows = db.execute(
        select(
            AgentRun.purpose,
            func.count(AgentRun.id.distinct()),
            func.count(),
            func.percentile_cont(0.5).within_group(LlmUsage.latency_ms.asc()),
            cost,
        )
        .join(AgentRun, AgentRun.id == LlmUsage.run_id)
        .where(LlmUsage.organization_id == organization_id, LlmUsage.created_at >= since)
        .group_by(AgentRun.purpose)
        .order_by(cost.desc())
    )
    return [StageUsage(*row) for row in rows]


def usage_by_mission(
    db: Session, organization_id: UUID, since: datetime, limit: int = 10
) -> Sequence[MissionUsage]:
    cost = func.sum(LlmUsage.estimated_cost)
    rows = db.execute(
        select(Mission.id, Mission.title, cost)
        .join(AgentRun, AgentRun.mission_id == Mission.id)
        .join(LlmUsage, LlmUsage.run_id == AgentRun.id)
        .where(LlmUsage.organization_id == organization_id, LlmUsage.created_at >= since)
        .group_by(Mission.id, Mission.title)
        .order_by(cost.desc())
        .limit(limit)
    )
    return [MissionUsage(*row) for row in rows]


def spent_last_24h(db: Session, organization_id: UUID) -> Decimal:
    since = datetime.now(UTC) - timedelta(hours=24)
    total = db.scalar(
        select(func.sum(LlmUsage.estimated_cost)).where(
            LlmUsage.organization_id == organization_id, LlmUsage.created_at >= since
        )
    )
    return total or Decimal(0)
