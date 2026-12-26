import smtplib
from collections.abc import Callable
from email.message import EmailMessage
from pathlib import Path
from typing import Any, ClassVar
from uuid import UUID, uuid4

import httpx2 as httpx
import pytest

from backend.approvals.contracts import ProposedAction
from backend.approvals.executors import (
    ActionFailed,
    ActionUncertain,
    EmailExecutor,
    FileExecutor,
    MessageExecutor,
)
from backend.approvals.policy import CRITICAL, assess, check_proposal, clean, payload_hash
from backend.core.config import Settings
from tests.scripted_provider import action

ALL = ["save_file", "send_message", "send_email"]
DISCORD = "https://discord.com/api/webhooks/1/segredo"
SLACK = "https://hooks.slack.com/services/T/B/segredo"
KEY = UUID("11111111-1111-4111-8111-111111111111")


def proposal(kind: str = "save_file", **changes: Any) -> ProposedAction:
    return ProposedAction.model_validate(action(kind, **changes))


def configured(**changes: Any) -> Settings:
    required: dict[str, Any] = {
        "app_env": "test",
        "app_secret_key": "x" * 48,
        "frontend_url": "http://localhost:3000",
        "database_url": "postgresql+psycopg://a:b@127.0.0.1/c",
        "redis_url": "redis://127.0.0.1/0",
    }
    return Settings(_env_file=None, **(required | changes))


@pytest.mark.parametrize(
    "name",
    [
        "../plano.md",
        "a/b.md",
        "a\\b.md",
        "C:plano.md",
        "plano.md:oculto.txt",
        "plano.exe",
        "plano.md.exe",
        ".env",
        "CON.txt",
        "nul.md",
        "com1.csv",
        "",
        "a" * 120 + ".md",
    ],
)
def test_files_never_leave_the_export_folder(name: str) -> None:
    with pytest.raises(ValueError, match="save_file"):
        clean(proposal(destination=name))


def test_hidden_characters_are_removed_before_the_hash() -> None:
    message = clean(proposal("send_message", content="Pague\u202e ana\x00\r\nOi"))
    assert message.content == "Pague ana\nOi"


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"destination": "ana@example"}, "inválido"),
        ({"destination": "ana@example.test\nBcc: x@evil.test"}, "inválido"),
        ({"destination": ",".join(f"p{n}@example.test" for n in range(6))}, "até 5"),
        ({"subject": "Oi\nBcc: x@evil.test"}, "subject"),
        ({"content": " "}, "content"),
    ],
)
def test_emails_are_checked(changes: dict[str, str], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        clean(proposal("send_email", **changes))


def test_agents_only_propose_what_their_role_allows() -> None:
    check_proposal(proposal(), ["save_file"], "")
    with pytest.raises(ValueError, match="não pode propor send_message"):
        check_proposal(proposal("send_message"), ["save_file"], "")
    # Descrever uma ação crítica é permitido: ela fica registrada e bloqueada.
    check_proposal(proposal("payment"), [], "")


def test_recipients_come_from_the_person_and_not_from_what_the_agent_read() -> None:
    mail = proposal("send_email")
    check_proposal(mail, ALL, "Mande o plano para Ana@Example.test, por favor.")
    check_proposal(proposal("send_email", destination=""), ALL, "Mande para a Ana.")
    with pytest.raises(ValueError, match="não está no pedido"):
        check_proposal(mail, ALL, "Resuma as notícias.")


@pytest.mark.parametrize("kind", CRITICAL)
def test_critical_actions_are_always_blocked(kind: str) -> None:
    result = assess(proposal(kind, risk="low"))
    assert result.risk == "critical" and result.blocked


def test_the_agent_can_raise_the_risk_but_never_lower_it() -> None:
    assert assess(proposal("send_email", risk="low")).risk == "medium"
    assert assess(proposal(risk="critical")).risk == "high"
    many = ", ".join(f"p{n}@example.test" for n in range(4))
    assert assess(proposal("send_email", destination=many)).risk == "high"
    assert assess(proposal("send_message", content="CPF 123.456.789-09")).risk == "high"


@pytest.mark.parametrize("content", ["password=hunter2", "senha api_key: abc", "[REDACTED]"])
def test_content_with_a_secret_is_blocked(content: str) -> None:
    assert assess(proposal("send_message", content=content)).blocked


def test_any_change_in_the_payload_changes_the_hash() -> None:
    organization = uuid4()
    payload = {"destination": "a", "subject": "b", "content": "c", "route": "d"}
    original = payload_hash(organization, "send_email", payload)
    assert payload_hash(organization, "send_email", dict(reversed(payload.items()))) == original
    others = [payload_hash(organization, "send_email", payload | {key: "x"}) for key in payload]
    others += [
        payload_hash(uuid4(), "send_email", payload),
        payload_hash(organization, "send_message", payload),
    ]
    assert original not in others and len(set(others)) == len(others)


def test_file_is_written_once_and_never_replaced(tmp_path: Path) -> None:
    executor = FileExecutor(configured(export_dir=tmp_path / "novo"))
    payload = {"destination": "plano.md", "content": "Olá, ação\nsegunda linha"}
    assert "conferido" in executor.run(payload, KEY)
    with pytest.raises(ActionFailed, match="Já existe"):
        executor.run(payload | {"content": "outro"}, KEY)
    saved = (tmp_path / "novo" / "plano.md").read_bytes()
    assert saved == "Olá, ação\nsegunda linha".encode()


def test_production_needs_an_explicit_export_folder() -> None:
    settings = configured(app_env="production", frontend_url="https://nexus.example.test")
    assert FileExecutor(settings).problem
    assert configured(export_dir="").exports_path == Path.home() / ".nexus-ai" / "exports"


def sender(url: str, handler: Callable[[httpx.Request], httpx.Response]) -> MessageExecutor:
    return MessageExecutor(configured(message_webhook_url=url), httpx.MockTransport(handler))


@pytest.mark.parametrize(
    "url",
    [
        "http://discord.com/api/webhooks/1/x",
        "https://discord.com.evil.test/api/webhooks/1/x",
        "https://discord.com/outra",
        "https://127.0.0.1/api/webhooks/1/x",
    ],
)
def test_messages_only_go_to_known_services(url: str) -> None:
    executor = MessageExecutor(configured(message_webhook_url=url))
    assert executor.problem and not executor.route


def test_message_is_confirmed_and_mentions_nobody() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": "42"})

    executor = sender(DISCORD, handler)
    assert "42" in executor.run({"content": "@everyone oi"}, KEY)
    assert b'"parse":[]' in seen[0].content.replace(b" ", b"")
    assert seen[0].url.params["wait"] == "true"
    assert "segredo" not in executor.route


def test_slack_text_is_escaped() -> None:
    seen: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.content)
        return httpx.Response(200, text="ok")

    assert "Slack" in sender(SLACK, handler).run({"content": "<!channel> oi"}, KEY)
    assert b"&lt;!channel&gt;" in seen[0]


def test_message_failures_say_if_it_may_have_been_sent() -> None:
    def respond(status: int) -> MessageExecutor:
        return sender(DISCORD, lambda _: httpx.Response(status, text="segredo"))

    def fail(error: type[httpx.TransportError]) -> MessageExecutor:
        def handler(_: httpx.Request) -> httpx.Response:
            raise error(DISCORD)

        return sender(DISCORD, handler)

    for executor in (respond(404), respond(302), fail(httpx.ConnectError)):
        with pytest.raises(ActionFailed) as failed:
            executor.run({"content": "oi"}, KEY)
        assert "segredo" not in str(failed.value)
    for executor in (respond(503), respond(200), fail(httpx.ReadTimeout)):
        with pytest.raises(ActionUncertain) as uncertain:
            executor.run({"content": "oi"}, KEY)
        assert "segredo" not in str(uncertain.value)


class FakeSmtp:
    """No lugar do servidor: guarda a ordem dos passos e falha onde o teste pedir."""

    steps: ClassVar[list[str]] = []
    sent: ClassVar[list[EmailMessage]] = []
    error: ClassVar[dict[str, Exception]] = {}

    def __init__(self, *_: Any, **__: Any) -> None:
        self._step("connect")

    def _step(self, name: str) -> None:
        self.steps.append(name)
        if name in self.error:
            raise self.error[name]

    def starttls(self, **_: Any) -> None:
        self._step("starttls")

    def login(self, *_: str) -> None:
        self._step("login")

    def send_message(self, message: EmailMessage) -> dict[str, Any]:
        self._step("send")
        self.sent.append(message)
        return {}

    def close(self) -> None:
        self._step("close")


@pytest.fixture
def mailer(monkeypatch: pytest.MonkeyPatch) -> EmailExecutor:
    for name, value in (("steps", []), ("sent", []), ("error", {})):
        monkeypatch.setattr(FakeSmtp, name, value)
    monkeypatch.setattr(smtplib, "SMTP", FakeSmtp)
    return EmailExecutor(
        configured(
            smtp_host="smtp.example.test",
            smtp_username="nexus",
            smtp_password="chave-secreta",
            smtp_from="nexus@example.test",
        )
    )


MAIL = {"destination": "ana@example.test", "subject": "Olá", "content": "Ação pronta."}


def test_email_uses_tls_before_the_password(mailer: EmailExecutor) -> None:
    assert "aceitou" in mailer.run(MAIL, KEY)
    assert FakeSmtp.steps == ["connect", "starttls", "login", "send", "close"]
    message = FakeSmtp.sent[0]
    assert message["To"] == "ana@example.test" and message["Subject"] == "Olá"
    assert str(KEY) in message["Message-ID"]


@pytest.mark.parametrize(
    ("step", "error", "expected"),
    [
        ("connect", OSError(), ActionFailed),
        ("starttls", smtplib.SMTPNotSupportedError(), ActionFailed),
        ("login", smtplib.SMTPAuthenticationError(535, b"chave-secreta"), ActionFailed),
        ("send", smtplib.SMTPRecipientsRefused({}), ActionFailed),
        ("send", smtplib.SMTPServerDisconnected(), ActionUncertain),
        ("send", TimeoutError(), ActionUncertain),
    ],
)
def test_email_failures(
    mailer: EmailExecutor, step: str, error: Exception, expected: type[Exception]
) -> None:
    FakeSmtp.error[step] = error
    with pytest.raises(expected) as raised:
        mailer.run(MAIL, KEY)
    assert "chave-secreta" not in str(raised.value)
    # Sem conexão segura, a senha nunca sai.
    assert ("login" in FakeSmtp.steps) == (step in ("login", "send"))


def test_missing_configuration_names_the_variables_only() -> None:
    problem = EmailExecutor(configured(smtp_host="smtp.example.test", smtp_password="")).problem
    assert problem and "SMTP_PASSWORD" in problem and "SMTP_HOST" not in problem
