import re

from backend.skills.contracts import (
    SkillContext,
    SkillError,
    SkillModel,
    SkillOutput,
    Sources,
)
from backend.skills.library.evidence import plain_text
from backend.skills.library.text import comparable, sentences

_EXCERPT = 300
_SHORTEST = 200

# Assuntos que um contrato de serviço costuma tratar, e as palavras que os revelam.
_TOPICS = {
    "Objeto": r"\bobjeto\b|presta(?:cao|r) de servicos",
    "Preço e pagamento": r"\bpagamento|\bpreco\b|\bvalor (?:mensal|total|do contrato)|honorarios",
    "Prazo e vigência": r"\bvigencia\b|prazo de \d+|\bvigorara\b",
    "Rescisão": r"\brescis|\brescind|\bdenuncia do contrato|encerramento antecipado",
    "Multa": r"\bmulta|penalidade",
    "Reajuste": r"\breajust|\bcorrecao monetaria|\bipca\b|\bigp",
    "Responsabilidade": r"\bresponsabilidade|\bindeniza|perdas e danos",
    "Confidencialidade": r"\bconfidencial|\bsigilo",
    "Proteção de dados": r"\blgpd\b|protecao de dados|13\.709|dados pessoais",
    "Propriedade intelectual": r"propriedade intelectual|direitos autorais|\bcessao de direitos",
    "Foro": r"\bforo\b|\barbitragem\b",
}
_ALERTS = (
    (r"renova\w* automatic|automaticamente renovad", "Renova sozinho: veja o prazo para avisar."),
    (r"irrevogavel|irretratavel", "Dificulta sair do contrato."),
    (r"\bexclusividade\b", "Pode impedir contratar ou atender outras empresas."),
    (
        r"a (?:seu|exclusivo) (?:exclusivo )?criterio|unilateral",
        "Dá poder de decisão a um lado só.",
    ),
    (r"multa de (?:[2-9]\d|100)\s?%", "Multa de 20% ou mais."),
    (r"sem (?:aviso previo|previo aviso)", "Permite agir sem avisar antes."),
    (r"\bilimitad", "Obrigação ou responsabilidade sem limite."),
    (r"renuncia (?:a|ao|expressamente)", "Abre mão de um direito."),
)


class Input(SkillModel):
    # As consultas que leram o contrato, como R1 e R2.
    sources: Sources


class Topic(SkillModel):
    topic: str
    excerpt: str


class Alert(SkillModel):
    why: str
    excerpt: str


class Output(SkillOutput):
    found: list[Topic]
    missing: list[str]
    alerts: list[Alert]


def run(data: Input, context: SkillContext) -> Output:
    text = "\n".join(plain_text(context.text(source)) for source in data.sources)
    if len(text) < _SHORTEST:
        raise SkillError("insufficient_data", "Há pouco texto. Leia o contrato antes.")
    # `comparable` pode mudar o tamanho do texto: a busca é feita frase a frase.
    parts = [(part, comparable(part)) for part in sentences(text)]

    def first(pattern: str) -> str | None:
        return next((part[:_EXCERPT] for part, plain in parts if re.search(pattern, plain)), None)

    found = [
        Topic(topic=topic, excerpt=excerpt)
        for topic, pattern in _TOPICS.items()
        if (excerpt := first(pattern))
    ]
    covered = {item.topic for item in found}
    return Output(
        found=found,
        missing=[topic for topic in _TOPICS if topic not in covered],
        alerts=[
            Alert(why=why, excerpt=part[:_EXCERPT])
            for pattern, why in _ALERTS
            for part, plain in parts
            if re.search(pattern, plain)
        ],
        notes=[
            "É uma triagem por palavras, não um parecer. Uma pessoa advogada precisa avaliar.",
            "Um assunto ausente pode estar escrito de outra forma ou em trecho não lido.",
        ],
    )
