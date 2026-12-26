"""Processo de trabalho: executa tarefas e missões que a API deixou na fila do banco.

A fila é o próprio PostgreSQL. `FOR UPDATE SKIP LOCKED` garante que cada item seja pego uma vez,
mesmo com mais de um worker aberto.
"""

import logging
import signal
import threading
import time

from redis.exceptions import RedisError

from backend.core.config import Settings, get_settings
from backend.core.logging import configure_logging
from backend.services import MAINTENANCE_SECONDS, Services, build_services
from backend.system.health import WORKER_KEY
from backend.system.startup import verify_database

logger = logging.getLogger(__name__)

_POLL_SECONDS = 1.0
_ALIVE_SECONDS = 30


def poll(services: Services) -> int:
    """Pega o que está na fila. Devolve quantos itens começaram."""
    started = 0
    for take in (services.agents.run_queued, services.missions.run_queued):
        with services.sessions() as db:
            started += take(db)
    return started


def run(settings: Settings, stop: threading.Event) -> None:
    services = build_services(settings, executes=True)
    verify_database(services.engine, settings)
    maintenance = threading.Thread(target=_maintain, args=(services, stop), daemon=True)
    maintenance.start()
    logger.info("worker_started")
    next_signal = 0.0
    try:
        while not stop.wait(_POLL_SECONDS):
            try:
                poll(services)
                if time.monotonic() >= next_signal:
                    services.redis.set(WORKER_KEY, "1", ex=_ALIVE_SECONDS)
                    next_signal = time.monotonic() + _ALIVE_SECONDS / 3
            except RedisError:
                logger.warning("worker_signal_failed", exc_info=True)
            except Exception:
                # O banco pode cair e voltar; o worker continua tentando.
                logger.warning("worker_poll_failed", exc_info=True)
    finally:
        services.shutdown()
        logger.info("worker_stopped")


def _maintain(services: Services, stop: threading.Event) -> None:
    while True:
        services.maintain()
        if stop.wait(MAINTENANCE_SECONDS):
            return


def main() -> int:
    configure_logging()
    settings = get_settings()
    if settings.execution_mode != "worker" or settings.demo_mode:
        logger.error("worker_refused", extra={"reason": "EXECUTION_MODE precisa ser worker"})
        return 1
    stop = threading.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *_: stop.set())
    run(settings, stop)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
