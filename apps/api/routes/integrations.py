from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select

from apps.api.dependencies.core import AgentsDep, DbDep, GatewayDep, require_permission
from apps.api.routes.organization import AgentRef, ReaderDep
from backend.identity.models import UserSession
from backend.identity.rbac import INTEGRATIONS_MANAGE
from backend.integrations.contracts import Connector
from backend.integrations.gateway import IntegrationState, SourcedData, State
from backend.organization.models import Agent

router = APIRouter(prefix="/integrations", tags=["integrations"])

ManagerDep = Annotated[UserSession, Depends(require_permission(INTEGRATIONS_MANAGE))]


class LimitInfo(BaseModel):
    calls: int
    window_seconds: int
    used: int


class Integration(BaseModel):
    id: str
    name: str
    provides: str
    state: State
    enabled: bool
    configured: bool
    # O nome da variável, nunca o valor.
    key_variable: str | None
    key_label: str
    data_classification: Literal["public"]
    cache_seconds: int
    timeout_seconds: int
    limits: list[LimitInfo]
    attribution: str
    terms: str
    terms_url: str
    last_success_at: datetime | None
    last_failure_at: datetime | None
    last_error: str | None
    network_calls_30d: int
    cached_calls_30d: int
    agents: list[AgentRef]

    @classmethod
    def build(cls, connector: Connector, state: IntegrationState, agents: list[Agent]) -> Self:
        return cls(
            id=connector.id,
            name=connector.name,
            provides=connector.provides,
            key_variable=connector.key_variable,
            key_label=connector.key_label,
            data_classification=connector.data_classification,
            cache_seconds=connector.cache_seconds,
            timeout_seconds=connector.timeout_seconds,
            attribution=connector.attribution,
            terms=connector.terms,
            terms_url=connector.terms_url,
            limits=[LimitInfo(**vars(limit)) for limit in state.limits],
            agents=[AgentRef.from_agent(agent) for agent in agents],
            **{key: value for key, value in vars(state).items() if key != "limits"},
        )


class Change(BaseModel):
    enabled: bool


class Reading(BaseModel):
    record_id: UUID
    name: str
    url: str
    attribution: str
    fetched_at: datetime
    published_at: datetime | None
    warnings: list[str]
    data: Any

    @classmethod
    def from_source(cls, sourced: SourcedData) -> Self:
        return cls(**{name: getattr(sourced, name) for name in cls.model_fields})


@router.get("")
def read_integrations(
    db: DbDep, session: ReaderDep, agents: AgentsDep, gateway: GatewayDep
) -> list[Integration]:
    organization_id = session.user.organization_id
    team = db.scalars(
        select(Agent)
        .where(Agent.organization_id == organization_id, Agent.employee_code.in_(agents.registry))
        .order_by(Agent.employee_code)
    ).all()
    states = gateway.states(db, organization_id)
    return [
        Integration.build(
            connector,
            states[connector.id],
            [a for a in team if connector.tool in agents.registry[a.employee_code].tools],
        )
        for connector in gateway.connectors.values()
    ]


@router.put("/{connector_id}")
def change_integration(
    connector_id: str, change: Change, db: DbDep, session: ManagerDep, gateway: GatewayDep
) -> Change:
    gateway.set_enabled(db, session.user, connector_id, change.enabled)
    return change


@router.post("/{connector_id}/check")
def check_integration(
    connector_id: str, db: DbDep, session: ManagerDep, gateway: GatewayDep
) -> Reading:
    """Consulta a fonte de verdade, sem cache. Conta no limite de uso dela."""
    return Reading.from_source(gateway.check(db, session.user, connector_id))
