"""Segundo fator por aplicativo autenticador (TOTP, RFC 6238) e códigos de recuperação."""

import base64
import hashlib
import hmac
import secrets
import struct
from datetime import datetime
from urllib.parse import quote, urlencode

import segno
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from backend.core.errors import AppError

PERIOD = 30
DIGITS = 6
RECOVERY_CODES = 10
_ISSUER = "NEXUS AI"
# Sem 0, O, 1, I e L, que se confundem quando a pessoa copia à mão.
_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


class MfaRequired(AppError):
    """A senha está certa; falta o código."""

    status_code = 401
    code = "mfa_required"


class MfaInvalid(AppError):
    status_code = 401
    code = "mfa_invalid"


class MfaSetupRequired(AppError):
    status_code = 403
    code = "mfa_setup_required"


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(number % 10**DIGITS).zfill(DIGITS)


def matching_step(secret: str, code: str, now: datetime, last_step: int | None) -> int | None:
    """O intervalo em que o código vale, com um de tolerância. Um código usado não vale de novo."""
    current = int(now.timestamp()) // PERIOD
    found = None
    for step in (current - 1, current, current + 1):
        same = hmac.compare_digest(code_at(secret, step), code)
        if same and (last_step is None or step > last_step):
            found = step
    return found


def provisioning_uri(secret: str, email: str) -> str:
    label = quote(f"{_ISSUER}:{email}")
    return f"otpauth://totp/{label}?{urlencode({'secret': secret, 'issuer': _ISSUER})}"


def qr_matrix(uri: str) -> list[str]:
    """As linhas do QR code, em 0 e 1. A tela desenha; o segredo não vai a nenhum serviço."""
    code = segno.make(uri, error="m", micro=False)
    return ["".join("1" if cell else "0" for cell in row) for row in code.matrix]


def new_recovery_codes() -> list[str]:
    def part() -> str:
        return "".join(secrets.choice(_ALPHABET) for _ in range(5))

    return [f"{part()}-{part()}" for _ in range(RECOVERY_CODES)]


def normalize_code(code: str) -> str:
    return code.replace(" ", "").replace("-", "").upper()


class SecretBox:
    """Cifra o segredo do autenticador com uma chave derivada de APP_SECRET_KEY."""

    def __init__(self, app_secret: str) -> None:
        key = HKDF(algorithm=SHA256(), length=32, salt=None, info=b"nexus-mfa").derive(
            app_secret.encode()
        )
        self._fernet = Fernet(base64.urlsafe_b64encode(key))

    def seal(self, value: str) -> str:
        return self._fernet.encrypt(value.encode()).decode()

    def open(self, value: str) -> str:
        try:
            return self._fernet.decrypt(value.encode()).decode()
        except InvalidToken as error:
            raise AppError(
                "O segundo fator não pode ser lido, porque APP_SECRET_KEY mudou. "
                "Rode reset-mfa no servidor e cadastre de novo."
            ) from error
