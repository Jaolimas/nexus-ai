"""Quem de fato age fora da NEXUS. Só o ApprovalService chama, depois de uma pessoa aprovar.

Cada executor separa duas falhas: a que com certeza não teve efeito (`ActionFailed`) e a que pode
ter tido (`ActionUncertain`). A segunda nunca é repetida.
"""

import hashlib
import json
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit
from uuid import UUID

import httpx2 as httpx

from backend.core.config import Settings

_TIMEOUT = 15


class ActionFailed(Exception):
    """Nada aconteceu fora da NEXUS."""


class ActionUncertain(Exception):
    """Pode ter acontecido, e não há como saber daqui."""


class Executor(Protocol):
    @property
    def problem(self) -> str | None:
        """O que falta configurar, ou None."""

    @property
    def route(self) -> str:
        """Por onde a ação sai. Entra no hash: mudar o caminho exige outra aprovação."""

    def run(self, payload: dict[str, Any], key: UUID) -> str:
        """Executa uma vez e descreve o que foi confirmado."""


class FileExecutor:
    def __init__(self, settings: Settings) -> None:
        self._folder = settings.exports_path
        self._demo = settings.demo_mode

    @property
    def problem(self) -> str | None:
        return None if self._folder else "Defina EXPORT_DIR no .env e reinicie a NEXUS."

    @property
    def route(self) -> str:
        # Qualquer visitante vê a demonstração, e ela não salva nada: o caminho real não aparece.
        return "pasta da demonstração" if self._demo else str(self._folder or "")

    def run(self, payload: dict[str, Any], key: UUID) -> str:
        assert self._folder  # noqa: S101
        path = Path(self._folder) / payload["destination"]
        data = payload["content"].encode("utf-8")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            # "x" recusa um arquivo existente e não segue atalhos.
            with path.open("xb") as file:
                try:
                    file.write(data)
                except OSError:
                    file.close()
                    path.unlink(missing_ok=True)
                    raise
        except FileExistsError:
            raise ActionFailed(
                "Já existe um arquivo com esse nome. Refaça o pedido com outro nome."
            ) from None
        except OSError as error:
            raise ActionFailed(
                f"Não foi possível gravar na pasta de exportação ({error.strerror})."
            ) from None
        if path.read_bytes() != data:
            raise ActionUncertain("O arquivo foi criado, mas o conteúdo lido é diferente.")
        return f"Arquivo salvo e conferido: {path}"


class MessageExecutor:
    """Um canal do Discord ou do Slack, pelo endereço de webhook que a pessoa criou."""

    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        url = settings.message_webhook_url
        self._url = url.get_secret_value() if url else ""
        self._transport = transport

    @property
    def _service(self) -> str | None:
        address = urlsplit(self._url)
        if address.scheme != "https":
            return None
        if address.hostname == "discord.com" and address.path.startswith("/api/webhooks/"):
            return "Discord"
        if address.hostname == "hooks.slack.com" and address.path.startswith("/services/"):
            return "Slack"
        return None

    @property
    def problem(self) -> str | None:
        if not self._url:
            return "Falta o canal. Defina MESSAGE_WEBHOOK_URL no .env e reinicie a NEXUS."
        if self._service is None:
            return "MESSAGE_WEBHOOK_URL precisa ser um webhook do Discord ou do Slack."
        return None

    @property
    def route(self) -> str:
        if self._service is None:
            return ""
        # O endereço é um segredo; a impressão digital basta para notar que ele mudou.
        code = hashlib.sha256(self._url.encode()).hexdigest()[:8]
        return f"{self._service}, canal {code}"

    def run(self, payload: dict[str, Any], key: UUID) -> str:
        discord = self._service == "Discord"
        text = payload["content"]
        if discord:
            # Sem menções: um texto não pode notificar todo o servidor.
            body: dict[str, Any] = {"content": text, "allowed_mentions": {"parse": []}}
        else:
            for char, escaped in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;")):
                text = text.replace(char, escaped)
            body = {"text": text}
        try:
            with httpx.Client(
                timeout=_TIMEOUT, follow_redirects=False, transport=self._transport
            ) as client:
                response = client.post(
                    self._url,
                    params={"wait": "true"} if discord else None,
                    json=body,
                    headers={"User-Agent": "nexus-ai/0.1"},
                )
        except (httpx.ConnectError, httpx.ConnectTimeout):
            raise ActionFailed(f"Não foi possível conectar ao {self._service}.") from None
        except httpx.HTTPError:
            raise ActionUncertain(f"O {self._service} não confirmou o recebimento.") from None
        if response.status_code >= 500:
            raise ActionUncertain(f"O {self._service} falhou ao receber a mensagem.")
        if not response.is_success:
            raise ActionFailed(
                f"O {self._service} recusou a mensagem (código {response.status_code}). "
                "Confira MESSAGE_WEBHOOK_URL."
            )
        if not discord:
            return "O Slack confirmou a mensagem."
        try:
            return f"O Discord confirmou a mensagem {int(json.loads(response.text)['id'])}."
        except (ValueError, KeyError, TypeError):
            raise ActionUncertain("O Discord respondeu em um formato inesperado.") from None


class EmailExecutor:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @property
    def problem(self) -> str | None:
        missing = [
            name.upper()
            for name in ("smtp_host", "smtp_username", "smtp_password", "smtp_from")
            if not getattr(self._settings, name)
        ]
        if missing:
            return f"Falta configurar no .env: {', '.join(missing)}. Depois, reinicie a NEXUS."
        return None

    @property
    def route(self) -> str:
        if self.problem:
            return ""
        return f"{self._settings.smtp_from}, por {self._settings.smtp_host}"

    def run(self, payload: dict[str, Any], key: UUID) -> str:
        settings = self._settings
        assert settings.smtp_host and settings.smtp_username  # noqa: S101
        assert settings.smtp_password and settings.smtp_from  # noqa: S101
        message = EmailMessage()
        message["From"] = settings.smtp_from
        message["To"] = payload["destination"]
        message["Subject"] = payload["subject"]
        message["Date"] = formatdate(localtime=True)
        # Fixo por aprovação: um eventual envio repetido é reconhecido como o mesmo e-mail.
        message["Message-ID"] = f"<{key}@{settings.smtp_from.rpartition('@')[2]}>"
        message.set_content(payload["content"])
        context = ssl.create_default_context()
        server: smtplib.SMTP
        try:
            if settings.smtp_port == 465:
                server = smtplib.SMTP_SSL(
                    settings.smtp_host, 465, timeout=_TIMEOUT, context=context
                )
            else:
                server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=_TIMEOUT)
        except OSError:
            raise ActionFailed("Não foi possível conectar ao servidor de e-mail.") from None
        try:
            try:
                if settings.smtp_port != 465:
                    server.starttls(context=context)
                server.login(settings.smtp_username, settings.smtp_password.get_secret_value())
            except smtplib.SMTPAuthenticationError:
                raise ActionFailed(
                    "O servidor de e-mail recusou o usuário ou a senha. Confira SMTP_USERNAME e "
                    "SMTP_PASSWORD."
                ) from None
            except (smtplib.SMTPException, OSError):
                raise ActionFailed("O servidor de e-mail não aceitou uma conexão segura.") from None
            try:
                refused = server.send_message(message)
            except (
                smtplib.SMTPRecipientsRefused,
                smtplib.SMTPSenderRefused,
                smtplib.SMTPDataError,
            ):
                raise ActionFailed(
                    "O servidor de e-mail recusou o remetente, os destinatários ou o texto."
                ) from None
            except (smtplib.SMTPException, OSError):
                raise ActionUncertain("A conexão caiu durante o envio do e-mail.") from None
        finally:
            server.close()
        if refused:
            return f"Enviado, mas o servidor recusou: {', '.join(sorted(refused))}."
        return "O servidor de e-mail aceitou a mensagem para entrega."


def build_executors(settings: Settings) -> dict[str, Executor]:
    return {
        "save_file": FileExecutor(settings),
        "send_message": MessageExecutor(settings),
        "send_email": EmailExecutor(settings),
    }
