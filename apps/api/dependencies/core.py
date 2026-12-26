import ipaddress
from collections.abc import Callable, Iterator
from typing import Annotated, cast

from fastapi import Depends, Request
from redis import Redis
from sqlalchemy.orm import Session

from backend.agents.service import AgentService
from backend.approvals.service import ApprovalService
from backend.core.config import Settings
from backend.core.errors import PermissionDenied
from backend.identity.mfa import MfaSetupRequired
from backend.identity.models import UserSession
from backend.identity.service import ClientInfo, IdentityService
from backend.integrations.gateway import DataGateway
from backend.knowledge.service import KnowledgeService
from backend.missions.service import MissionService


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


def get_redis(request: Request) -> Redis:
    return cast(Redis, request.app.state.redis)


def get_agents(request: Request) -> AgentService:
    return cast(AgentService, request.app.state.agents)


def get_missions(request: Request) -> MissionService:
    return cast(MissionService, request.app.state.missions)


def get_approvals(request: Request) -> ApprovalService:
    return cast(ApprovalService, request.app.state.approvals)


def get_gateway(request: Request) -> DataGateway:
    return cast(DataGateway, request.app.state.gateway)


def get_knowledge(request: Request) -> KnowledgeService:
    return cast(KnowledgeService, request.app.state.knowledge)


ApprovalsDep = Annotated[ApprovalService, Depends(get_approvals)]
KnowledgeDep = Annotated[KnowledgeService, Depends(get_knowledge)]
GatewayDep = Annotated[DataGateway, Depends(get_gateway)]
MissionsDep = Annotated[MissionService, Depends(get_missions)]
AgentsDep = Annotated[AgentService, Depends(get_agents)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
DbDep = Annotated[Session, Depends(get_db)]
RedisDep = Annotated[Redis, Depends(get_redis)]


def get_identity(db: DbDep, settings: SettingsDep) -> IdentityService:
    return IdentityService(db, settings)


IdentityDep = Annotated[IdentityService, Depends(get_identity)]


def get_client(request: Request) -> ClientInfo:
    host = request.client.host if request.client else None
    try:
        address = str(ipaddress.ip_address(host)) if host else None
    except ValueError:
        address = None
    return ClientInfo(ip_address=address, user_agent=request.headers.get("user-agent"))


def get_session(request: Request, identity: IdentityDep, settings: SettingsDep) -> UserSession:
    return identity.authenticate(request.cookies.get(settings.session_cookie_name))


SessionDep = Annotated[UserSession, Depends(get_session)]


def require_permission(code: str) -> Callable[[UserSession, Settings], UserSession]:
    def check(session: SessionDep, settings: SettingsDep) -> UserSession:
        if settings.mfa_mandatory and session.user.mfa_enabled_at is None:
            raise MfaSetupRequired("Ligue o segundo fator em Minha conta para continuar.")
        if code not in session.user.permission_codes:
            raise PermissionDenied("Seu papel não permite acessar isto.")
        return session

    return check
