"""Apaga o que já não sustenta nenhuma resposta. A auditoria e as evidências ficam."""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import CursorResult, delete, exists, or_, select, text
from sqlalchemy.orm import Session

from backend.agents.models import AgentRunStep
from backend.audit.models import SecurityEvent
from backend.core.config import Settings
from backend.identity.models import UserSession
from backend.integrations.models import DataRecord, IntegrationCall

logger = logging.getLogger(__name__)

# Registros de acesso, com endereço IP: seis meses, como pede o Marco Civil da Internet.
ACCESS_DAYS = 180
_BATCH = 5000
_CHECKPOINT_TABLES = ("checkpoint_writes", "checkpoint_blobs", "checkpoints")


def clean(db: Session, settings: Settings) -> dict[str, int]:
    """Remove em lotes pequenos, para não segurar o banco. O resto fica para a próxima vez."""
    now = datetime.now(UTC)
    limit = now - timedelta(days=settings.retention_days)
    access = now - timedelta(days=ACCESS_DAYS)
    # Uma leitura citada por um agente é a evidência da resposta, e fica com ela.
    evidence = or_(
        exists().where(AgentRunStep.data_record_id == DataRecord.id),
        exists().where(IntegrationCall.record_id == DataRecord.id),
    )
    removed = {}
    for model, condition in (
        (IntegrationCall, IntegrationCall.created_at < limit),
        (DataRecord, (DataRecord.fetched_at < limit) & ~evidence),
        (SecurityEvent, SecurityEvent.created_at < access),
        (UserSession, UserSession.expires_at < access),
    ):
        batch = select(model.id).where(condition).limit(_BATCH)
        result: CursorResult[Any] = db.execute(  # type: ignore[assignment]
            delete(model).where(model.id.in_(batch)).execution_options(synchronize_session=False)
        )
        removed[model.__tablename__] = result.rowcount
        db.commit()
    removed["checkpoints"] = _clean_checkpoints(db)
    if any(removed.values()):
        logger.info("retention_cleaned", extra={"removed": removed})
    return removed


def _clean_checkpoints(db: Session) -> int:
    """Pontos de retomada que sobraram de missões já encerradas."""
    if not db.scalar(text("SELECT to_regclass('langgraph.checkpoints') IS NOT NULL")):
        return 0
    removed = 0
    for table in _CHECKPOINT_TABLES:
        result: CursorResult[Any] = db.execute(  # type: ignore[assignment]
            text(
                f"DELETE FROM langgraph.{table} WHERE thread_id IN ("  # noqa: S608
                "SELECT id::text FROM missions WHERE finished_at < now() - interval '1 day')"
            )
        )
        removed += result.rowcount
    db.commit()
    return removed
