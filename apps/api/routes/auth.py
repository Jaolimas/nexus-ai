from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field, SecretStr

from apps.api.dependencies.core import IdentityDep, RedisDep, SessionDep, SettingsDep, get_client
from backend.core.config import Settings
from backend.core.security import MAX_PASSWORD_LENGTH
from backend.identity.mfa import qr_matrix
from backend.identity.models import User
from backend.identity.service import ClientInfo, LoginResult

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: SecretStr = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    # Do aplicativo autenticador, ou um código de recuperação.
    code: SecretStr | None = Field(default=None, max_length=20)


class PasswordConfirmation(BaseModel):
    password: SecretStr = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class MfaCode(BaseModel):
    code: SecretStr = Field(min_length=6, max_length=20)


class MfaChange(PasswordConfirmation, MfaCode):
    pass


class MfaSetup(BaseModel):
    secret: str
    uri: str
    qr: list[str]


class MfaState(BaseModel):
    enabled_at: datetime | None
    recovery_codes_left: int
    mandatory: bool


class RecoveryCodes(BaseModel):
    recovery_codes: list[str]


class LoginOptions(BaseModel):
    demo: bool


class CurrentUser(BaseModel):
    id: UUID
    email: str
    display_name: str
    organization_name: str
    roles: list[str]
    permissions: list[str]
    # Falta ligar o segundo fator para usar o resto do sistema.
    mfa_setup_required: bool
    demo: bool

    @classmethod
    def from_user(cls, user: User, settings: Settings) -> "CurrentUser":
        return cls(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            organization_name=user.organization.name,
            roles=sorted(role.name for role in user.roles),
            permissions=sorted(user.permission_codes),
            mfa_setup_required=settings.mfa_mandatory and user.mfa_enabled_at is None,
            demo=user.organization.is_demo,
        )


@router.get("/options")
def read_options(settings: SettingsDep) -> LoginOptions:
    """Pública: a tela de entrada precisa saber se é uma demonstração."""
    return LoginOptions(demo=settings.demo_mode)


@router.post("/login")
def login(
    body: LoginRequest,
    response: Response,
    identity: IdentityDep,
    redis: RedisDep,
    settings: SettingsDep,
    client: Annotated[ClientInfo, Depends(get_client)],
) -> CurrentUser:
    result = identity.login(
        redis,
        email=body.email,
        password=body.password.get_secret_value(),
        client=client,
        code=body.code.get_secret_value() if body.code else None,
    )
    _set_cookie(response, result, settings)
    return CurrentUser.from_user(result.user, settings)


@router.post("/demo")
def open_demo(
    response: Response,
    identity: IdentityDep,
    redis: RedisDep,
    settings: SettingsDep,
    client: Annotated[ClientInfo, Depends(get_client)],
) -> CurrentUser:
    result = identity.open_demo(redis, client)
    _set_cookie(response, result, settings)
    return CurrentUser.from_user(result.user, settings)


def _set_cookie(response: Response, result: LoginResult, settings: Settings) -> None:
    response.set_cookie(
        settings.session_cookie_name,
        result.token,
        expires=result.expires_at,
        path="/",
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
    )


@router.post("/logout", status_code=204)
def logout(
    session: SessionDep, response: Response, identity: IdentityDep, settings: SettingsDep
) -> None:
    identity.logout(session)
    response.delete_cookie(
        settings.session_cookie_name,
        path="/",
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
    )


@router.get("/me")
def me(session: SessionDep, settings: SettingsDep) -> CurrentUser:
    return CurrentUser.from_user(session.user, settings)


@router.get("/mfa")
def read_mfa(session: SessionDep, identity: IdentityDep, settings: SettingsDep) -> MfaState:
    return MfaState(
        enabled_at=session.user.mfa_enabled_at,
        recovery_codes_left=identity.recovery_codes_left(session.user),
        mandatory=settings.mfa_mandatory,
    )


@router.post("/mfa/setup")
def start_mfa(
    body: PasswordConfirmation, session: SessionDep, identity: IdentityDep, redis: RedisDep
) -> MfaSetup:
    secret, uri = identity.start_mfa(redis, session.user, body.password.get_secret_value())
    return MfaSetup(secret=secret, uri=uri, qr=qr_matrix(uri))


@router.post("/mfa/confirm")
def confirm_mfa(
    body: MfaCode, session: SessionDep, identity: IdentityDep, redis: RedisDep
) -> RecoveryCodes:
    codes = identity.confirm_mfa(redis, session, body.code.get_secret_value())
    return RecoveryCodes(recovery_codes=codes)


@router.post("/mfa/recovery-codes")
def renew_recovery_codes(
    body: MfaChange, session: SessionDep, identity: IdentityDep, redis: RedisDep
) -> RecoveryCodes:
    codes = identity.renew_recovery_codes(
        redis, session.user, body.password.get_secret_value(), body.code.get_secret_value()
    )
    return RecoveryCodes(recovery_codes=codes)


@router.post("/mfa/disable", status_code=204)
def disable_mfa(
    body: MfaChange, session: SessionDep, identity: IdentityDep, redis: RedisDep
) -> None:
    identity.disable_mfa(
        redis, session.user, body.password.get_secret_value(), body.code.get_secret_value()
    )
