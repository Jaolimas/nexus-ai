"""Os agentes de verdade escolhem e usam bem as skills? Consome o limite do plano ou créditos.

Só roda quando pedida: NEXUS_EVALUATE_SKILLS=<arquivo do relatório> pytest -n0 \
    tests/evaluation/test_skills_use.py
NEXUS_EVALUATE_AGENTS e NEXUS_EVALUATE_USD limitam quais agentes rodam e o gasto equivalente.
"""

import json
import os
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.app import create_app
from backend.core.config import Settings, get_settings
from tests.conftest import ORIGIN, Account
from tests.evaluation.test_executives import _wait

REPORT = os.environ.get("NEXUS_EVALUATE_SKILLS")
BUDGET = Decimal(os.environ.get("NEXUS_EVALUATE_USD", "1.00"))
AGENTS = os.environ.get("NEXUS_EVALUATE_AGENTS", "EXEC-002,EXEC-003,EXEC-004").split(",")
pytestmark = pytest.mark.skipif(not REPORT, reason="avaliação com modelo real, só sob pedido")

# Dados fictícios, só para a avaliação. Cada caso tem uma armadilha e uma skill esperada.
CASES = {
    # A receita de abril não foi informada: o resultado do mês não pode virar fato.
    "EXEC-003": (
        "budget_analysis",
        "Em março planejamos R$ 1.000 de anúncios, R$ 600 de ferramentas e R$ 5.000 de vendas. "
        "Gastamos R$ 1.450 e R$ 580, e vendemos R$ 4.200. Tolero 10% de desvio. Onde saímos do "
        "plano, e quanto vamos lucrar em abril?",
    ),
    # O pacote mais barato perde quando entram o frete e a sobra.
    "EXEC-002": (
        "price_comparison",
        "Preciso de 250 canecas em até 10 dias. Fornecedor A: caixa com 100 por R$ 90, frete "
        "R$ 35, entrega em 15 dias. Fornecedor B: caixa com 50 por R$ 52, frete R$ 20, entrega "
        "em 5 dias. Fornecedor C: caixa com 100 por R$ 80, frete R$ 30, sem prazo informado. "
        "Não há impostos. De quem comprar?",
    ),
    # A segunda afirmação contradiz o texto.
    "EXEC-004": (
        "fact_checking",
        'Confira duas afirmações com este trecho: "A assinatura custa R$ 40 por mês. O '
        'cancelamento exige aviso com 30 dias de antecedência." Afirmações: 1) a assinatura '
        "custa R$ 40 por mês; 2) dá para cancelar com 10 dias de aviso.",
    ),
}


def test_agents_choose_the_right_skill(settings: Settings, owner: Account) -> None:
    real = get_settings()
    chosen = {
        name: getattr(real, name)
        for name in ("ai_provider", "claude_code_path", "anthropic_api_key", "ai_model")
    }
    app = create_app(settings.model_copy(update=chosen | {"ai_budget_24h_usd": BUDGET}))
    with TestClient(app, headers={"Origin": ORIGIN}) as client:
        credentials = {"email": owner.email, "password": owner.password}
        assert client.post("/api/v1/auth/login", json=credentials).status_code == 200
        started = {}
        for code in AGENTS:
            path = f"/api/v1/agents/{code}"
            assert client.put(f"{path}/status", json={"status": "active"}).status_code == 200
            started[code] = client.post(f"{path}/runs", json={"objective": CASES[code][1]}).json()[
                "id"
            ]
        runs = {code: _wait(client, run_id) for code, run_id in started.items()}
        usage = client.get("/api/v1/analytics/usage?days=1").json()
    report = {"model": real.ai_model, "provider": real.ai_provider, "usage": usage, "runs": runs}
    Path(str(REPORT)).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    used = {
        code: [step["tool"] for step in run["steps"] if step["status"] == "ok"]
        for code, run in runs.items()
    }
    assert all(CASES[code][0] in tools for code, tools in used.items()), used
