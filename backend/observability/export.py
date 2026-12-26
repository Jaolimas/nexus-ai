"""Envio opcional dos rastros ao Langfuse, pelo protocolo aberto OpenTelemetry (OTLP/HTTP).

Só saem nomes de etapas, tempos, situações, tokens e custos. Pedidos, respostas, títulos e
mensagens de erro ficam na NEXUS. O registro local não depende deste envio.
"""

import hashlib
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx2
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.agents.models import AgentRun
from backend.core.config import Settings
from backend.missions.models import Mission
from backend.observability.trace import Span, Trace, mission_trace, run_trace

logger = logging.getLogger(__name__)

_BATCH = 10
# Ligar o envio não manda o histórico antigo.
_RECENT = timedelta(hours=24)
_TYPES = {
    "mission": "chain",
    "agent": "agent",
    "model": "generation",
    "tool": "tool",
    "approval": "guardrail",
}
_FAILED = {"failed", "error", "uncertain"}


class TraceExporter:
    def __init__(self, settings: Settings, transport: httpx2.BaseTransport | None = None) -> None:
        self._settings = settings
        self._transport = transport

    @property
    def configured(self) -> bool:
        return bool(self._settings.langfuse_project_id and self._settings.langfuse_secret_key)

    def export(self, db: Session) -> int:
        """Envia o que terminou e ainda não foi. Uma falha deixa tudo para a próxima vez."""
        if not self.configured:
            return 0
        since = datetime.now(UTC) - _RECENT
        missions = db.scalars(
            select(Mission)
            .where(Mission.finished_at > since, Mission.trace_exported_at.is_(None))
            .order_by(Mission.finished_at)
            .limit(_BATCH)
        ).all()
        runs = db.scalars(
            select(AgentRun)
            .where(
                AgentRun.purpose == "direct",
                AgentRun.parent_run_id.is_(None),
                AgentRun.finished_at > since,
                AgentRun.trace_exported_at.is_(None),
            )
            .order_by(AgentRun.finished_at)
            .limit(_BATCH)
        ).all()
        traces = [mission_trace(db, item) for item in missions]
        traces += [run_trace(db, item) for item in runs]
        if not traces or not self._send(payload(traces, self._settings.app_env)):
            return 0
        now = datetime.now(UTC)
        for mission in missions:
            mission.trace_exported_at = now
        for run in runs:
            run.trace_exported_at = now
        db.commit()
        return len(traces)

    def _send(self, body: dict[str, Any]) -> bool:
        secret = self._settings.langfuse_secret_key
        assert secret is not None  # noqa: S101
        try:
            with httpx2.Client(transport=self._transport, timeout=10) as client:
                client.post(
                    f"{self._settings.langfuse_host.rstrip('/')}/api/public/otel/v1/traces",
                    json=body,
                    headers={
                        "Authorization": f"Bearer {secret.get_secret_value()}",
                        "langfuse-project-id": self._settings.langfuse_project_id or "",
                        "x-langfuse-ingestion-version": "4",
                    },
                ).raise_for_status()
        except httpx2.HTTPError as error:
            # O texto do erro pode trazer o endereço; o tipo basta para investigar.
            logger.warning("trace_export_failed", extra={"error": type(error).__name__})
            return False
        return True


def payload(traces: list[Trace], environment: str) -> dict[str, Any]:
    return {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": _attributes(
                        {"service.name": "nexus-ai", "deployment.environment.name": environment}
                    )
                },
                "scopeSpans": [
                    {
                        "scope": {"name": "nexus-ai"},
                        "spans": [_span(trace, span) for trace in traces for span in trace.spans],
                    }
                ],
            }
        ]
    }


def _span(trace: Trace, span: Span) -> dict[str, Any]:
    attributes: dict[str, str | int | float] = {
        "langfuse.observation.type": _TYPES[span.kind],
        "langfuse.trace.name": trace.spans[0].name,
        "langfuse.observation.metadata.status": span.status,
    }
    if trace.correlation_id:
        attributes["langfuse.trace.metadata.correlation_id"] = str(trace.correlation_id)
    if span.agent:
        attributes["langfuse.observation.metadata.agent"] = span.agent
    if span.model:
        attributes["gen_ai.request.model"] = span.model
        attributes["gen_ai.usage.input_tokens"] = span.input_tokens or 0
        attributes["gen_ai.usage.output_tokens"] = span.output_tokens or 0
        attributes["langfuse.observation.cost_details"] = json.dumps(
            {"total": float(span.cost or 0)}
        )
    return {
        "traceId": trace.id.hex,
        "spanId": _span_id(span.id),
        "parentSpanId": _span_id(span.parent_id) if span.parent_id else "",
        "name": span.name,
        "kind": 1,
        "startTimeUnixNano": _nanoseconds(span.started_at),
        "endTimeUnixNano": _nanoseconds(span.ended_at or span.started_at),
        "attributes": _attributes(attributes),
        "status": {"code": 2 if span.status in _FAILED else 1},
    }


def _span_id(value: UUID) -> str:
    return hashlib.sha256(value.bytes).hexdigest()[:16]


def _nanoseconds(moment: datetime) -> str:
    return str(int(moment.timestamp() * 1_000_000) * 1000)


def _attributes(values: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "key": key,
            "value": {"intValue": str(value)} if isinstance(value, int) else {"stringValue": value},
        }
        for key, value in values.items()
    ]
