"""O que precisa ser verdade no banco antes de a NEXUS aceitar trabalho."""

import logging

from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError, ProgrammingError

from backend.core.config import Settings

logger = logging.getLogger(__name__)


class UnsafeStartup(RuntimeError):
    pass


def verify_database(engine: Engine, settings: Settings) -> None:
    try:
        with engine.connect() as connection:
            demos = set(connection.scalars(text("SELECT DISTINCT is_demo FROM organizations")))
            owns = connection.scalar(
                text(
                    "SELECT pg_has_role(current_user, relowner, 'MEMBER') "
                    "FROM pg_class WHERE oid = 'audit_logs'::regclass"
                )
            )
    except (OperationalError, ProgrammingError) as error:
        if settings.is_production:
            raise UnsafeStartup("O banco não respondeu ou não está migrado.") from error
        # No computador da pessoa a API abre mesmo assim, e a tela de estado mostra o problema.
        logger.warning("startup_check_skipped")
        return
    if settings.demo_mode and False in demos:
        raise UnsafeStartup("DEMO_MODE está ligado em um banco que tem uma organização real.")
    if not settings.demo_mode and True in demos:
        raise UnsafeStartup("Este banco é de demonstração. Ligue DEMO_MODE ou use outro banco.")
    if settings.is_production and owns:
        raise UnsafeStartup(
            "A conta de DATABASE_URL é dona das tabelas e poderia apagar a auditoria. "
            "Rode grant-app-role e use a conta limitada."
        )
