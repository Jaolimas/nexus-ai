"""Porta de dados, API e agentes juntos, com PostgreSQL real e respostas fixas no lugar da rede."""

import json
import threading
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from backend.agents.models import AgentRunStep
from backend.ai.ports import ToolResult
from backend.audit.models import AuditLog
from backend.core.config import Settings
from backend.identity.models import Role, User
from backend.identity.rbac import VIEWER
from backend.integrations.contracts import Arguments, Connector, Fetch, IntegrationError
from backend.integrations.gateway import DataGateway
from backend.integrations.models import DataRecord, IntegrationCall
from backend.integrations.registry import CONNECTORS
from tests.conftest import Account
from tests.integration.test_agent_runs import activate, client, finish, provider, start
from tests.scripted_provider import ScriptedProvider, answer, calls, fact

__all__ = ["client", "provider"]

IPCA = {"indicator": "ipca_12_meses", "place": "Brasil", "periods": 1}


def ibge_answer(value: str = "4.82") -> list[dict[str, Any]]:
    found = {"localidade": {"id": "1", "nome": "Brasil"}, "serie": {"202611": value}}
    return [{"id": "2265", "resultados": [{"series": [found]}]}]


class Source:
    """Responde no lugar da rede e guarda o que foi pedido."""

    def __init__(self) -> None:
        self.answers: list[Any] = []
        self.default: Any = ibge_answer()
        self.keys: list[str | None] = []
        self.before: Callable[[], object] = lambda: None

    def build(self, _: Connector, key: str | None) -> Fetch:
        self.keys.append(key)
        return self

    def json(self, url: str, params: dict[str, str] | None = None) -> Any:
        self.before()
        result = self.answers.pop(0) if self.answers else self.default
        if isinstance(result, Exception):
            raise result
        return result

    def text(self, url: str, params: dict[str, str] | None = None) -> str:
        return str(self.json(url, params))


@pytest.fixture
def source() -> Source:
    return Source()


@pytest.fixture
def gateway(settings: Settings, db_factory: sessionmaker[Session], source: Source) -> DataGateway:
    return DataGateway(db_factory, settings, build_fetch=source.build, retry_seconds=0)


@pytest.fixture
def web(client: TestClient, source: Source) -> Iterator[TestClient]:
    shared: Any = client.app
    shared.state.gateway._build_fetch = source.build
    shared.state.gateway._retry_seconds = 0
    yield client


@pytest.fixture
def user(db: Session, owner: Account) -> User:
    return db.scalars(select(User).where(User.email == owner.email)).one()


def ipca(**changes: Any) -> Arguments:
    return CONNECTORS["ibge"].arguments(**{**IPCA, **changes})


def down() -> IntegrationError:
    return IntegrationError("unavailable", "IBGE está com problemas agora.", retry=True)


def statuses(db: Session) -> list[str]:
    return list(db.scalars(select(IntegrationCall.status).order_by(IntegrationCall.created_at)))


def test_reads_once_and_keeps_the_original_with_its_source(
    gateway: DataGateway, source: Source, user: User, db: Session
) -> None:
    first = gateway.read(user.organization_id, "ibge", ipca())
    second = gateway.read(user.organization_id, "ibge", ipca())
    assert first.data["values"] == [{"period": "2026-11", "value": 4.82}]
    assert first.record_id == second.record_id and not second.stale
    assert statuses(db) == ["ok", "cache"] and len(source.keys) == 1
    record = db.scalars(select(DataRecord)).one()
    assert record.raw == ibge_answer() and record.query == IPCA
    assert record.source_url.startswith("https://servicodados.ibge.gov.br/")
    # Outra pergunta é outra leitura.
    gateway.read(user.organization_id, "ibge", ipca(periods=2))
    assert len(source.keys) == 2


def test_expired_cache_reads_again_and_a_failure_serves_the_old_value_flagged(
    gateway: DataGateway, source: Source, user: User, db: Session
) -> None:
    gateway.read(user.organization_id, "ibge", ipca())
    db.execute(update(DataRecord).values(fetched_at=datetime.now(UTC) - timedelta(hours=7)))
    db.commit()
    source.answers = [down(), down()]
    old = gateway.read(user.organization_id, "ibge", ipca())
    assert old.stale and "último dado guardado" in old.warnings[0]
    assert old.payload()["source"]["stale"] is True
    assert statuses(db) == ["ok", "error", "error", "stale"]
    source.default = ibge_answer("4.90")
    fresh = gateway.read(user.organization_id, "ibge", ipca())
    assert not fresh.stale and fresh.data["values"][0]["value"] == 4.9


def test_very_old_data_is_not_served(
    gateway: DataGateway, source: Source, user: User, db: Session
) -> None:
    gateway.read(user.organization_id, "ibge", ipca())
    db.execute(update(DataRecord).values(fetched_at=datetime.now(UTC) - timedelta(days=31)))
    db.commit()
    source.default = down()
    with pytest.raises(IntegrationError):
        gateway.read(user.organization_id, "ibge", ipca())


def test_retries_once_then_rests_after_repeated_failures(
    gateway: DataGateway, source: Source, user: User, db: Session
) -> None:
    source.answers = [down()]
    assert gateway.read(user.organization_id, "ibge", ipca()).data
    source.default = down()
    for _ in range(2):
        with pytest.raises(IntegrationError):
            gateway.read(user.organization_id, "ibge", ipca(periods=3))
    reached = len(source.keys)
    with pytest.raises(IntegrationError) as caught:
        gateway.read(user.organization_id, "ibge", ipca(periods=3))
    assert caught.value.code == "paused" and len(source.keys) == reached
    db.execute(update(IntegrationCall).values(created_at=datetime.now(UTC) - timedelta(minutes=2)))
    db.commit()
    source.default = ibge_answer()
    assert gateway.read(user.organization_id, "ibge", ipca(periods=3)).data


def test_changed_format_is_reported_without_retrying(
    gateway: DataGateway, source: Source, user: User, db: Session
) -> None:
    source.default = {"novo": "formato"}
    with pytest.raises(IntegrationError) as caught:
        gateway.read(user.organization_id, "ibge", ipca())
    assert caught.value.code == "invalid_response" and statuses(db) == ["error"]


def test_a_question_without_answer_is_not_a_failure(
    gateway: DataGateway, source: Source, user: User, db: Session
) -> None:
    source.default = []
    for _ in range(4):
        with pytest.raises(IntegrationError) as caught:
            gateway.read(user.organization_id, "ibge", ipca())
        assert caught.value.code == "not_found"
    assert set(statuses(db)) == {"empty"}
    assert gateway.states(db, user.organization_id)["ibge"].state == "ok"


def test_quota_holds_even_with_simultaneous_reads(
    settings: Settings, db_factory: sessionmaker[Session], source: Source, user: User, db: Session
) -> None:
    settings = settings.model_copy(update={"alpha_vantage_api_key": SecretStr("k")})
    gateway = DataGateway(db_factory, settings, build_fetch=source.build, retry_seconds=0)
    organization_id = user.organization_id
    session = {"4. close": "1", "5. volume": "1"}
    source.default = {
        "Meta Data": {"5. Time Zone": "US/Eastern"},
        "Time Series (Daily)": {"2026-12-24": session},
    }
    db.add_all(
        IntegrationCall(organization_id=organization_id, connector="alpha_vantage", status="ok")
        for _ in range(23)
    )
    db.commit()
    codes: list[str] = []

    def ask(symbol: str) -> None:
        try:
            arguments: Any = CONNECTORS["alpha_vantage"].arguments
            gateway.read(organization_id, "alpha_vantage", arguments(symbol=symbol))
            codes.append("ok")
        except IntegrationError as error:
            codes.append(error.code)

    threads = [threading.Thread(target=ask, args=(f"A{n}",)) for n in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(codes) == ["ok", "ok", "quota", "quota", "quota"]
    assert source.keys == ["k", "k"]


def test_equal_simultaneous_reads_share_one_access(
    gateway: DataGateway, source: Source, user: User
) -> None:
    organization_id = user.organization_id
    source.before = lambda: threading.Event().wait(0.1)
    threads = [
        threading.Thread(target=gateway.read, args=(organization_id, "ibge", ipca()))
        for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(source.keys) == 1


def test_screen_shows_state_limits_and_never_the_key(web: TestClient) -> None:
    found = {item["id"]: item for item in web.get("/api/v1/integrations").json()}
    assert set(found) == set(CONNECTORS)
    assert found["ibge"]["state"] == "unused"
    assert {agent["code"] for agent in found["ibge"]["agents"]} == {
        "EXEC-001",
        "EXEC-003",
        "MKT-001",
        "MKT-003",
        "MKT-004",
        "MKT-005",
        "FIN-005",
        "AUD-002",
    }
    assert found["newsapi"]["state"] == "not_configured"
    assert found["newsapi"]["key_variable"] == "NEWS_API_KEY"
    refused = web.post("/api/v1/integrations/newsapi/check")
    assert refused.status_code == 409 and "NEWS_API_KEY" in refused.text

    checked = web.post("/api/v1/integrations/ibge/check")
    assert checked.status_code == 200 and checked.json()["data"]["values"]
    state = web.get("/api/v1/integrations").json()[0]
    assert state["state"] == "ok" and state["network_calls_30d"] == 1
    assert state["limits"][0]["used"] == 1 and state["last_success_at"]


def test_configured_key_reaches_the_source_but_not_the_api(
    web: TestClient, source: Source, db: Session
) -> None:
    shared: Any = web.app
    gateway = shared.state.gateway
    secret = "chave-muito-secreta"
    gateway._settings = gateway._settings.model_copy(update={"news_api_key": SecretStr(secret)})
    source.default = IntegrationError("unauthorized", "NewsAPI recusou o acesso.")
    failed = web.post("/api/v1/integrations/newsapi/check")
    listed = web.get("/api/v1/integrations")
    assert failed.status_code == 502 and source.keys == [secret]
    assert next(i for i in listed.json() if i["id"] == "newsapi")["state"] == "failing"
    audit = json.dumps([row.details for row in db.scalars(select(AuditLog))], default=str)
    assert secret not in failed.text + listed.text + audit


def test_only_managers_change_or_test_integrations(
    web: TestClient, db: Session, user: User, source: Source
) -> None:
    assert web.put("/api/v1/integrations/ibge", json={"enabled": False}).status_code == 200
    assert web.post("/api/v1/integrations/ibge/check").status_code == 409
    assert web.get("/api/v1/integrations").json()[0]["state"] == "disabled"
    assert web.put("/api/v1/integrations/ibge", json={"enabled": True}).status_code == 200
    assert web.put("/api/v1/integrations/nada", json={"enabled": True}).status_code == 404
    events = list(db.scalars(select(AuditLog.event_type)))
    assert events.count("integration.disabled") == events.count("integration.enabled") == 1

    user.roles = list(db.scalars(select(Role).where(Role.code == VIEWER)))
    db.commit()
    assert web.get("/api/v1/integrations").status_code == 200
    assert web.put("/api/v1/integrations/ibge", json={"enabled": False}).status_code == 403
    assert web.post("/api/v1/integrations/ibge/check").status_code == 403
    assert source.keys == []


def test_agent_uses_a_source_and_the_step_points_to_the_record(
    web: TestClient, provider: ScriptedProvider, db: Session
) -> None:
    provider.replies = [
        calls(("ibge_indicators", IPCA)),
        answer("IPCA em 4,82%.", findings=[fact("IPCA de 4,82% até 2026-11, IBGE.", "R1")]),
    ]
    activate(web, "EXEC-003")
    result = finish(web, start(web, "EXEC-003"))
    assert result["status"] == "completed", result
    step = result["steps"][0]
    assert step["label"] == "Consultar o IBGE"
    assert step["result"]["source"]["url"].startswith("https://servicodados.ibge.gov.br/")
    saved = db.scalars(select(AgentRunStep)).one()
    assert saved.data_record_id == db.scalar(select(DataRecord.id))
    message = provider.requests[1].messages[2]
    assert isinstance(message, ToolResult)
    assert json.loads(message.output)["data"]["data"]["values"][0]["value"] == 4.82
    offered = {tool.name for tool in provider.requests[0].tools}
    shown = web.get("/api/v1/agents/EXEC-003/workspace").json()["capabilities"]["tools"]
    assert {tool["name"] for tool in shown if not tool["available"]} == {
        "stock_prices",
        "company_filings",
    }
    assert "bcb_indicators" in offered and "stock_prices" not in offered


def test_disabled_source_is_not_offered_nor_usable(
    web: TestClient, provider: ScriptedProvider, source: Source, db: Session
) -> None:
    web.put("/api/v1/integrations/ibge", json={"enabled": False})
    provider.replies = [calls(("ibge_indicators", IPCA)), answer("Sem dados.")]
    activate(web, "EXEC-003")
    result = finish(web, start(web, "EXEC-003"))
    assert result["steps"][0]["status"] == "denied" and source.keys == []
    assert "ibge_indicators" not in {tool.name for tool in provider.requests[0].tools}
    assert db.scalar(select(func.count()).select_from(DataRecord)) == 0


def test_source_failure_reaches_the_agent_as_an_error_it_cannot_cite(
    web: TestClient, provider: ScriptedProvider, source: Source
) -> None:
    source.default = down()
    provider.replies = [calls(("ibge_indicators", IPCA)), answer("O IBGE está fora do ar.")]
    activate(web, "EXEC-003")
    result = finish(web, start(web, "EXEC-003"))
    assert result["status"] == "completed"
    assert result["steps"][0]["status"] == "error"
    message = provider.requests[1].messages[2]
    assert isinstance(message, ToolResult) and "ref" not in json.loads(message.output)
