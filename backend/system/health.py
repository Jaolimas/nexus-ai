import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from alembic.config import Config
from alembic.script import ScriptDirectory
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"

WORKER_KEY = "worker:alive"

State = Literal["ok", "down"]


@dataclass(frozen=True)
class ComponentStatus:
    id: str
    status: State
    latency_ms: float | None
    detail: str


@lru_cache
def expected_revision() -> str | None:
    return ScriptDirectory.from_config(Config(_ALEMBIC_INI)).get_current_head()


def check_components(
    engine: Engine, redis: Redis, *, redis_emulated: bool, worker: bool = False
) -> list[ComponentStatus]:
    """Consulta as dependências de verdade, em paralelo, a cada chamada."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        database = pool.submit(_check_database, engine)
        cache = pool.submit(_measure, "redis", lambda: _redis_detail(redis, redis_emulated))
        components = [*database.result(), cache.result()]
    if worker:
        components.append(_check_worker(redis))
    return components


def _check_worker(redis: Redis) -> ComponentStatus:
    try:
        alive = redis.exists(WORKER_KEY)
    except RedisError:
        return ComponentStatus("worker", "down", None, "Depende do Redis, que não respondeu")
    detail = "Pega tarefas e missões da fila" if alive else "Não deu sinal nos últimos 30 segundos"
    return ComponentStatus("worker", "ok" if alive else "down", None, detail)


def _measure(component: str, check: Callable[[], str]) -> ComponentStatus:
    started = time.perf_counter()
    try:
        detail = check()
    except (SQLAlchemyError, RedisError) as error:
        logger.warning("health check failed", extra={"component": component, "error": str(error)})
        return ComponentStatus(component, "down", None, "Não respondeu à verificação")
    return ComponentStatus(
        component, "ok", round((time.perf_counter() - started) * 1000, 1), detail
    )


def _check_database(engine: Engine) -> list[ComponentStatus]:
    facts: dict[str, str | None] = {"vector": None, "revision": None}

    def query() -> str:
        with engine.connect() as connection:
            version = connection.scalar(text("SHOW server_version"))
            facts["vector"] = connection.scalar(
                text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            )
            if connection.scalar(text("SELECT to_regclass('alembic_version')")):
                facts["revision"] = connection.scalar(
                    text("SELECT version_num FROM alembic_version")
                )
        return f"PostgreSQL {str(version).split()[0]}"

    postgres = _measure("postgres", query)
    if postgres.status == "down":
        unknown = "Depende do PostgreSQL, que não respondeu"
        return [
            postgres,
            ComponentStatus("pgvector", "down", None, unknown),
            ComponentStatus("migrations", "down", None, unknown),
        ]

    vector, revision, head = facts["vector"], facts["revision"], expected_revision()
    current = revision is not None and revision == head
    return [
        postgres,
        ComponentStatus(
            "pgvector",
            "ok" if vector else "down",
            None,
            f"pgvector {vector}" if vector else "Extensão não instalada",
        ),
        ComponentStatus(
            "migrations",
            "ok" if current else "down",
            None,
            f"Revisão {revision}" if current else f"Banco em {revision}, código espera {head}",
        ),
    ]


def _redis_detail(redis: Redis, emulated: bool) -> str:
    redis.ping()
    if emulated:
        return "Emulador local, só para desenvolvimento"
    return f"Redis {redis.info('server')['redis_version']}"
