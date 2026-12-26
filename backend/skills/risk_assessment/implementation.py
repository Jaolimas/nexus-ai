from typing import Annotated, Literal

from backend.skills.contracts import (
    SkillContext,
    SkillModel,
    SkillOutput,
    Sources,
    Text,
    between,
    size,
)

Level = Literal["critical", "high", "medium", "low"]
Grade = Annotated[int, between(1, 5)]


class Risk(SkillModel):
    description: Text
    # 1 é raro ou irrelevante; 5 é quase certo ou grave a ponto de inviabilizar o objetivo.
    probability: Grade
    impact: Grade
    mitigation: str | None
    # Notas esperadas depois da mitigação. Iguais às atuais quando não há mitigação.
    residual_probability: Grade
    residual_impact: Grade


class Input(SkillModel):
    sources: Sources
    risks: Annotated[list[Risk], size(1, 50)]


class RiskResult(SkillModel):
    description: str
    score: int
    level: Level
    residual_score: int
    residual_level: Level
    mitigation: str | None


class Output(SkillOutput):
    risks: list[RiskResult]
    critical: int
    high: int
    medium: int
    low: int
    without_mitigation: list[str]
    # Risco alto ou crítico mesmo depois da mitigação: decidir por aceitá-lo cabe a uma pessoa.
    needs_human_decision: list[str]


def run(data: Input, _: SkillContext) -> Output:
    results = []
    notes = ["As notas são julgamento de quem avaliou, não medições."]
    for risk in data.risks:
        mitigation = (risk.mitigation or "").strip() or None
        score = risk.probability * risk.impact
        residual = risk.residual_probability * risk.residual_impact
        if mitigation is None or residual > score:
            if residual != score:
                notes.append(
                    f"{risk.description}: sem mitigação que a explique, a nota foi mantida."
                )
            residual = score
        results.append(
            RiskResult(
                description=risk.description,
                score=score,
                level=_level(score, risk.impact),
                residual_score=residual,
                residual_level=_level(
                    residual, risk.impact if residual == score else risk.residual_impact
                ),
                mitigation=mitigation,
            )
        )
    results.sort(key=lambda item: -item.score)
    levels = [item.level for item in results]
    return Output(
        risks=results,
        critical=levels.count("critical"),
        high=levels.count("high"),
        medium=levels.count("medium"),
        low=levels.count("low"),
        without_mitigation=[item.description for item in results if item.mitigation is None],
        needs_human_decision=[
            item.description for item in results if item.residual_level in ("critical", "high")
        ],
        notes=notes,
    )


def _level(score: int, impact: int) -> Level:
    if score >= 20:
        return "critical"
    # Um efeito que inviabiliza o objetivo merece atenção mesmo quando é improvável.
    if score >= 12 or impact == 5:
        return "high"
    return "medium" if score >= 5 else "low"
