"""Monta os serviços uma vez, do mesmo jeito para a API e para o processo de trabalho."""

import logging
import time
from dataclasses import dataclass, field

from redis import Redis
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from backend.agents.service import AgentService
from backend.ai.ports import ModelProvider
from backend.approvals.service import ApprovalService
from backend.core.cache import build_redis
from backend.core.config import Settings
from backend.core.database import build_engine, build_session_factory
from backend.integrations.gateway import DataGateway
from backend.knowledge.embeddings import Embedder, LocalEmbedder
from backend.knowledge.service import KnowledgeService
from backend.missions.service import MissionService
from backend.observability.export import TraceExporter
from backend.system.retention import clean

logger = logging.getLogger(__name__)

MAINTENANCE_SECONDS = 30
_CLEANING_SECONDS = 6 * 3600


@dataclass
class Services:
    settings: Settings
    engine: Engine
    redis: Redis
    sessions: sessionmaker[Session]
    gateway: DataGateway
    approvals: ApprovalService
    knowledge: KnowledgeService
    agents: AgentService
    missions: MissionService
    exporter: TraceExporter
    _next_cleaning: float = field(default=0.0)

    def maintain(self) -> None:
        """O que precisa andar mesmo com a tela fechada. Uma falha não impede as outras etapas."""
        for step in (
            self.approvals.expire,
            self.missions.continue_waiting,
            self.knowledge.maintain,
            self.exporter.export,
            self._clean,
        ):
            try:
                with self.sessions() as db:
                    step(db)
            except Exception:
                logger.warning("maintenance_failed", exc_info=True)

    def _clean(self, db: Session) -> None:
        if time.monotonic() >= self._next_cleaning:
            self._next_cleaning = time.monotonic() + _CLEANING_SECONDS
            clean(db, self.settings)

    def shutdown(self) -> None:
        self.knowledge.shutdown()
        self.missions.shutdown()
        self.agents.shutdown()
        self.engine.dispose()
        self.redis.close()


def build_services(
    settings: Settings,
    provider: ModelProvider | None = None,
    embedder: Embedder | None = None,
    *,
    executes: bool,
) -> Services:
    """`executes` diz se este processo faz o trabalho dos agentes ou só o deixa na fila."""
    engine = build_engine(settings)
    sessions = build_session_factory(engine)
    gateway = DataGateway(sessions, settings)
    approvals = ApprovalService(sessions, settings)
    knowledge = KnowledgeService(
        sessions, embedder or LocalEmbedder(settings.embedding_model_path), indexes=executes
    )
    agents = AgentService(
        sessions, settings, gateway, approvals, knowledge, provider, executes=executes
    )
    missions = MissionService(sessions, settings, agents, approvals, knowledge, executes=executes)
    return Services(
        settings=settings,
        engine=engine,
        redis=build_redis(settings),
        sessions=sessions,
        gateway=gateway,
        approvals=approvals,
        knowledge=knowledge,
        agents=agents,
        missions=missions,
        exporter=TraceExporter(settings),
    )
