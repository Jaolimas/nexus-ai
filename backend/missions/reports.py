"""Os relatórios finais das missões: consulta e versão para guardar."""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from backend.agents.models import AgentRun
from backend.core.errors import NotFound
from backend.missions.models import FINISHED, Mission, MissionTask

KINDS = {"fact": "Fato", "inference": "Conclusão do agente", "hypothesis": "Hipótese"}
_STATUS = {
    "completed": "Concluída",
    "partial": "Concluída em parte",
    "failed": "Falhou",
    "cancelled": "Cancelada",
}


@dataclass(frozen=True)
class Report:
    mission: Mission
    run: AgentRun
    confidential: bool

    @property
    def result(self) -> dict[str, Any]:
        return self.run.result or {}

    @property
    def findings(self) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = self.result["structured_result"]["findings"]
        return found

    def count(self) -> dict[str, int]:
        """Quantos fatos, conclusões e hipóteses sustentam o relatório."""
        kinds = Counter(item["kind"] for item in self.findings)
        return {kind: kinds[kind] for kind in KINDS}


def _confidential() -> Any:
    return (
        select(func.bool_or(AgentRun.confidential))
        .where(AgentRun.mission_id == Mission.id)
        .correlate(Mission)
        .scalar_subquery()
    )


def list_reports(
    db: Session, organization_id: UUID, *, workflow: str | None, limit: int
) -> list[Report]:
    query = (
        select(Mission, AgentRun, _confidential())
        .join(AgentRun, AgentRun.mission_id == Mission.id)
        .where(
            Mission.organization_id == organization_id,
            Mission.status.in_(FINISHED),
            AgentRun.purpose == "report",
            AgentRun.result.is_not(None),
        )
        .order_by(Mission.finished_at.desc(), Mission.id)
        .options(joinedload(AgentRun.agent))
        .limit(limit)
    )
    if workflow:
        query = query.where(Mission.workflow_code == workflow)
    return [Report(mission, run, bool(secret)) for mission, run, secret in db.execute(query)]


def get_report(db: Session, organization_id: UUID, mission_id: UUID) -> Report:
    found = db.execute(
        select(Mission, AgentRun, _confidential())
        .join(AgentRun, AgentRun.mission_id == Mission.id)
        .where(
            Mission.organization_id == organization_id,
            Mission.id == mission_id,
            AgentRun.purpose == "report",
            AgentRun.result.is_not(None),
        )
        .options(joinedload(AgentRun.agent))
        .limit(1)
    ).first()
    if found is None:
        raise NotFound("Este relatório não existe.")
    return Report(found[0], found[1], bool(found[2]))


def _plain(text: str) -> str:
    """O texto vem de um modelo: nada nele vira link, imagem ou marcação no arquivo."""
    return re.sub(r"([\\`*_\[\]<>#|])", r"\\\1", text.strip())


def _line(text: str) -> str:
    return " ".join(_plain(text).split())


def to_markdown(report: Report, tasks: Sequence[MissionTask]) -> str:
    mission, result = report.mission, report.result
    names = {task.key: task.title for task in tasks}

    def origin(source: str) -> str:
        return f"{source} ({_line(names[source])})" if source in names else _line(source)

    finished = mission.finished_at or mission.created_at
    lines = [
        f"# {_line(mission.title)}",
        f"Relatório de {_line(report.run.agent.name)} ({report.run.agent.employee_code}), "
        f"{finished:%d/%m/%Y}. Missão: {_STATUS.get(mission.status, 'Em andamento').lower()}.",
        "Texto gerado por IA. Confira os pontos importantes antes de decidir.",
    ]
    if report.confidential:
        lines.append("Usou documentos confidenciais. Guarde e compartilhe com o mesmo cuidado.")
    lines += ["## Resumo", _plain(result["summary"])]

    def section(title: str, items: list[str]) -> None:
        if items:
            lines.extend([f"## {title}", "\n".join(f"- {item}" for item in items)])

    section(
        "Recomendações",
        [
            f"{_line(item['action'])} {_line(item['rationale'])}"
            for item in result["structured_result"]["recommendations"]
        ],
    )
    titles = {"fact": "Fatos", "inference": "Conclusões dos agentes", "hypothesis": "Hipóteses"}
    for kind, title in titles.items():
        section(
            title,
            [
                _line(item["statement"])
                + (f" Fonte: {', '.join(map(origin, item['sources']))}." if item["sources"] else "")
                for item in report.findings
                if item["kind"] == kind
            ],
        )
    section("Limitações", [_line(item) for item in result["limitations"]])
    section(
        "Quem trabalhou",
        [
            f"{task.key}: {_line(task.title)}, {_line(task.agent.name)}. "
            + ("Concluída." if task.status == "completed" else "Não concluída.")
            for task in tasks
        ],
    )
    lines += ["## Pedido original", _plain(mission.objective)]
    return "\n\n".join(lines) + "\n"
