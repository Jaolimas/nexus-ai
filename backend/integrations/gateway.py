"""Porta única para dados externos: cache, limites, novas tentativas, pausa em falhas e origem.

O cache, os limites e o histórico ficam no PostgreSQL. Assim valem para todos os processos e
sobrevivem a uma reinicialização, o que importa quando a cota é de 25 consultas por dia.
"""

import hashlib
import json
import logging
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from pydantic import SecretStr
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from backend.audit.service import record_audit
from backend.core.config import Settings
from backend.core.errors import NotFound
from backend.identity.models import User
from backend.integrations.contracts import Arguments, Connector, Fetch, IntegrationError, Reading
from backend.integrations.http import HttpFetch
from backend.integrations.models import (
    CallStatus,
    DataRecord,
    IntegrationCall,
    IntegrationSetting,
)
from backend.integrations.registry import CONNECTORS

logger = logging.getLogger(__name__)

_ATTEMPTS = 2
# Depois de três falhas seguidas, a fonte descansa antes de uma nova tentativa.
_FAILURES_TO_PAUSE = 3
_PAUSE = timedelta(seconds=60)
_OLDEST_FALLBACK = timedelta(days=30)
_NETWORK = ("running", "ok", "empty", "error")

# A última resposta boa e a última falha de cada fonte. O índice encontra cada uma direto.
_LATEST = text(
    """
    SELECT source.connector, kind.failed, last.created_at, last.error_code
    FROM unnest(CAST(:connectors AS text[])) AS source(connector)
    CROSS JOIN (VALUES (true), (false)) AS kind(failed)
    CROSS JOIN LATERAL (
        SELECT created_at, error_code FROM integration_calls AS call
        WHERE call.connector = source.connector
          AND call.status = ANY (
            CASE WHEN kind.failed THEN ARRAY['error'] ELSE ARRAY['ok', 'empty'] END)
        ORDER BY created_at DESC LIMIT 1
    ) AS last
    """
)

State = Literal["ok", "failing", "unused", "disabled", "not_configured"]
BuildFetch = Callable[[Connector, str | None], Fetch]


@dataclass(frozen=True)
class SourcedData:
    """Um dado e a sua origem, do jeito que o agente e a tela recebem."""

    record_id: UUID
    connector: str
    name: str
    attribution: str
    url: str
    fetched_at: datetime
    published_at: datetime | None
    stale: bool
    warnings: list[str]
    data: Any

    def payload(self) -> dict[str, Any]:
        return {
            "source": {
                "name": self.name,
                "url": self.url,
                "fetched_at": self.fetched_at.isoformat(timespec="seconds"),
                "published_at": self.published_at.isoformat() if self.published_at else None,
                "attribution": self.attribution,
                "stale": self.stale,
            },
            "warnings": self.warnings,
            "data": self.data,
        }


@dataclass(frozen=True)
class LimitUse:
    calls: int
    window_seconds: int
    used: int


@dataclass(frozen=True)
class IntegrationState:
    state: State
    enabled: bool
    configured: bool
    limits: list[LimitUse]
    last_success_at: datetime | None
    last_failure_at: datetime | None
    last_error: str | None
    network_calls_30d: int
    cached_calls_30d: int


class DataGateway:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        settings: Settings,
        *,
        connectors: Mapping[str, Connector] = CONNECTORS,
        build_fetch: BuildFetch = HttpFetch,
        retry_seconds: float = 0.5,
    ) -> None:
        self._sessions = session_factory
        self._settings = settings
        self.connectors = connectors
        self._build_fetch = build_fetch
        self._retry_seconds = retry_seconds
        # Consultas iguais ao mesmo tempo esperam a primeira e usam o cache dela.
        self._locks = [threading.Lock() for _ in range(32)]

    def connector(self, connector_id: str) -> Connector:
        connector = self.connectors.get(connector_id)
        if connector is None:
            raise NotFound("Esta integração não existe.")
        return connector

    def available(self, db: Session, organization_id: UUID) -> set[str]:
        """Ligadas e com a chave que precisam. Só estas são oferecidas aos agentes."""
        disabled = _disabled(db, organization_id)
        return {
            name
            for name, connector in self.connectors.items()
            if name not in disabled and self._configured(connector)
        }

    def read(
        self,
        organization_id: UUID,
        connector_id: str,
        arguments: Arguments,
        *,
        fresh: bool = False,
    ) -> SourcedData:
        connector = self.connector(connector_id)
        with self._sessions() as db:
            if connector_id not in self.available(db, organization_id):
                raise self._unavailable(connector)
        query = arguments.model_dump(mode="json")
        content = json.dumps([connector.id, connector.version, query], sort_keys=True)
        key = hashlib.sha256(content.encode()).hexdigest()
        with self._locks[int(key[:8], 16) % len(self._locks)]:
            if not fresh:
                saved = self._saved(connector, key, timedelta(seconds=connector.cache_seconds))
                if saved:
                    self._log(organization_id, connector, "cache", record=saved)
                    return _sourced(connector, saved)
            try:
                return self._read_source(organization_id, connector, arguments, query, key)
            except IntegrationError as error:
                saved = (
                    None
                    if fresh or not error.fault
                    else self._saved(connector, key, _OLDEST_FALLBACK)
                )
                if saved is None:
                    raise
                self._log(organization_id, connector, "stale", record=saved, error=error.code)
                return _sourced(connector, saved, problem=error.message)

    def set_enabled(self, db: Session, user: User, connector_id: str, enabled: bool) -> None:
        connector = self.connector(connector_id)
        setting = db.get(IntegrationSetting, (user.organization_id, connector_id))
        if enabled == (setting is None or setting.enabled):
            return
        if setting is None:
            setting = IntegrationSetting(
                organization_id=user.organization_id, connector=connector_id
            )
            db.add(setting)
        setting.enabled = enabled
        setting.updated_by = user.id
        record_audit(
            db,
            organization_id=user.organization_id,
            actor_type="user",
            actor_id=user.id,
            event_type="integration.enabled" if enabled else "integration.disabled",
            entity_type="integration",
            details={"integration": connector.id},
        )
        db.commit()

    def check(self, db: Session, user: User, connector_id: str) -> SourcedData:
        """Uma consulta pequena e real, sem cache. Conta nos limites da fonte."""
        connector = self.connector(connector_id)
        record_audit(
            db,
            organization_id=user.organization_id,
            actor_type="user",
            actor_id=user.id,
            event_type="integration.checked",
            entity_type="integration",
            details={"integration": connector.id},
        )
        db.commit()
        return self.read(user.organization_id, connector_id, connector.probe, fresh=True)

    def states(self, db: Session, organization_id: UUID) -> dict[str, IntegrationState]:
        """A situação de todas as fontes, com um número fixo de consultas."""
        disabled = _disabled(db, organization_id)
        names = list(self.connectors)
        # A saúde e a cota são da fonte, e a chave é uma só: valem para todas as organizações.
        latest = {
            (row.connector, row.failed): row
            for row in db.execute(_LATEST, {"connectors": names}).all()
        }
        month = datetime.now(UTC) - timedelta(days=30)
        counted = {
            row[0]: (row[1], row[2])
            for row in db.execute(
                select(
                    IntegrationCall.connector,
                    func.count().filter(IntegrationCall.status.in_(_NETWORK)),
                    func.count().filter(IntegrationCall.status.in_(("cache", "stale"))),
                )
                .where(
                    IntegrationCall.connector.in_(names),
                    IntegrationCall.organization_id == organization_id,
                    IntegrationCall.created_at >= month,
                )
                .group_by(IntegrationCall.connector)
            )
        }
        windows = {
            limit.window_seconds for item in self.connectors.values() for limit in item.limits
        }
        used = {window: _used(db, names, window) for window in windows}
        states = {}
        for name, connector in self.connectors.items():
            success, failure = latest.get((name, False)), latest.get((name, True))
            enabled, configured = name not in disabled, self._configured(connector)
            state: State = "unused"
            if not configured:
                state = "not_configured"
            elif not enabled:
                state = "disabled"
            elif failure and (not success or failure.created_at > success.created_at):
                state = "failing"
            elif success:
                state = "ok"
            network, cached = counted.get(name, (0, 0))
            states[name] = IntegrationState(
                state=state,
                enabled=enabled,
                configured=configured,
                limits=[
                    LimitUse(
                        limit.calls,
                        limit.window_seconds,
                        used[limit.window_seconds].get(name, 0),
                    )
                    for limit in connector.limits
                ],
                last_success_at=success.created_at if success else None,
                last_failure_at=failure.created_at if failure else None,
                last_error=failure.error_code if failure else None,
                network_calls_30d=network,
                cached_calls_30d=cached,
            )
        return states

    # Etapas internas

    def _read_source(
        self,
        organization_id: UUID,
        connector: Connector,
        arguments: Arguments,
        query: dict[str, Any],
        key: str,
    ) -> SourcedData:
        for attempt in range(1, _ATTEMPTS + 1):
            call_id = self._reserve(organization_id, connector)
            started = time.monotonic()
            try:
                reading = connector.read(
                    arguments, self._build_fetch(connector, self._key(connector))
                )
            except IntegrationError as error:
                self._settle(call_id, started, "error" if error.fault else "empty", error.code)
                if error.retry and attempt < _ATTEMPTS:
                    time.sleep(self._retry_seconds)
                    continue
                raise
            except (KeyError, IndexError, TypeError, ValueError, AttributeError) as error:
                # A fonte mudou o formato. O detalhe vai para o log, sem o conteúdo recebido.
                logger.warning(
                    "integration_format_changed",
                    extra={"connector": connector.id, "error": type(error).__name__},
                )
                self._settle(call_id, started, "error", "invalid_response")
                raise IntegrationError(
                    "invalid_response", f"{connector.name} respondeu em um formato inesperado."
                ) from error
            except Exception:
                self._settle(call_id, started, "error", "internal_error")
                raise
            return _sourced(
                connector, self._store(call_id, started, connector, query, key, reading)
            )
        raise AssertionError("inalcançável")

    def _reserve(self, organization_id: UUID, connector: Connector) -> UUID:
        """Conta e registra em um passo só, para duas consultas juntas não furarem a cota."""
        with self._sessions() as db:
            db.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:name))"),
                {"name": f"integration:{connector.id}"},
            )
            recent = db.execute(
                select(IntegrationCall.status, IntegrationCall.created_at)
                .where(
                    IntegrationCall.connector == connector.id,
                    IntegrationCall.status.in_(("ok", "empty", "error")),
                )
                .order_by(IntegrationCall.created_at.desc())
                .limit(_FAILURES_TO_PAUSE)
            ).all()
            if (
                len(recent) == _FAILURES_TO_PAUSE
                and all(status == "error" for status, _ in recent)
                and recent[0][1] > datetime.now(UTC) - _PAUSE
            ):
                raise IntegrationError(
                    "paused",
                    f"{connector.name} falhou várias vezes seguidas. "
                    "Uma nova tentativa será possível em cerca de um minuto.",
                )
            for limit in connector.limits:
                used = _used(db, [connector.id], limit.window_seconds).get(connector.id, 0)
                if used >= limit.calls:
                    raise IntegrationError(
                        "quota",
                        f"O limite de consultas a {connector.name} foi atingido: "
                        f"{limit.calls} {_window(limit.window_seconds)}.",
                    )
            call = IntegrationCall(
                organization_id=organization_id, connector=connector.id, status="running"
            )
            db.add(call)
            db.commit()
            return call.id

    def _settle(self, call_id: UUID, started: float, status: CallStatus, error: str | None) -> None:
        with self._sessions() as db:
            call = db.get_one(IntegrationCall, call_id)
            call.status, call.error_code = status, error
            call.duration_ms = int((time.monotonic() - started) * 1000)
            db.commit()

    def _store(
        self,
        call_id: UUID,
        started: float,
        connector: Connector,
        query: dict[str, Any],
        key: str,
        reading: Reading,
    ) -> DataRecord:
        with self._sessions() as db:
            record = DataRecord(
                connector=connector.id,
                connector_version=connector.version,
                query_key=key,
                query=query,
                source_url=reading.source_url,
                fetched_at=datetime.now(UTC),
                published_at=reading.published_at,
                raw=reading.raw,
                data=reading.data,
                warnings=reading.warnings,
            )
            db.add(record)
            db.flush()
            call = db.get_one(IntegrationCall, call_id)
            call.status, call.record_id = "ok", record.id
            call.duration_ms = int((time.monotonic() - started) * 1000)
            db.commit()
            return record

    def _saved(self, connector: Connector, key: str, max_age: timedelta) -> DataRecord | None:
        with self._sessions() as db:
            return db.scalars(
                select(DataRecord)
                .where(
                    DataRecord.connector == connector.id,
                    DataRecord.query_key == key,
                    DataRecord.fetched_at >= datetime.now(UTC) - max_age,
                )
                .order_by(DataRecord.fetched_at.desc())
                .limit(1)
            ).first()

    def _log(
        self,
        organization_id: UUID,
        connector: Connector,
        status: CallStatus,
        *,
        record: DataRecord,
        error: str | None = None,
    ) -> None:
        with self._sessions() as db:
            db.add(
                IntegrationCall(
                    organization_id=organization_id,
                    connector=connector.id,
                    status=status,
                    error_code=error,
                    record_id=record.id,
                )
            )
            db.commit()

    def _key(self, connector: Connector) -> str | None:
        if connector.key_setting is None:
            return None
        value = getattr(self._settings, connector.key_setting)
        return value.get_secret_value().strip() if isinstance(value, SecretStr) else None

    def _configured(self, connector: Connector) -> bool:
        return connector.key_setting is None or bool(self._key(connector))

    def _unavailable(self, connector: Connector) -> IntegrationError:
        if not self._configured(connector):
            return IntegrationError(
                "not_configured",
                f"{connector.name} precisa de {connector.key_label} em "
                f"{connector.key_variable}, no .env.",
                fault=False,
            )
        return IntegrationError(
            "disabled", f"A integração com {connector.name} está desligada.", fault=False
        )


def _disabled(db: Session, organization_id: UUID) -> set[str]:
    return set(
        db.scalars(
            select(IntegrationSetting.connector).where(
                IntegrationSetting.organization_id == organization_id,
                IntegrationSetting.enabled.is_(False),
            )
        )
    )


def _used(db: Session, connectors: Sequence[str], window_seconds: int) -> dict[str, int]:
    since = datetime.now(UTC) - timedelta(seconds=window_seconds)
    rows = db.execute(
        select(IntegrationCall.connector, func.count())
        .where(
            IntegrationCall.connector.in_(connectors),
            IntegrationCall.status.in_(_NETWORK),
            IntegrationCall.created_at >= since,
        )
        .group_by(IntegrationCall.connector)
    )
    return {name: total for name, total in rows}


def _window(seconds: int) -> str:
    return {60: "por minuto", 3600: "por hora", 86_400: "em 24 horas"}.get(
        seconds, f"a cada {seconds} segundos"
    )


def _sourced(connector: Connector, record: DataRecord, problem: str | None = None) -> SourcedData:
    warnings = list(record.warnings)
    if problem:
        day = record.fetched_at.strftime("%d/%m/%Y às %H:%M UTC")
        warnings.insert(0, f"{problem} Este é o último dado guardado, coletado em {day}.")
    return SourcedData(
        record_id=record.id,
        connector=connector.id,
        name=connector.name,
        attribution=connector.attribution,
        url=record.source_url,
        fetched_at=record.fetched_at,
        published_at=record.published_at,
        stale=problem is not None,
        warnings=warnings,
        data=record.data,
    )
