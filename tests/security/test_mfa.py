from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from apps.api.app import create_app
from backend.audit.models import AuditLog, SecurityEvent
from backend.core.config import Settings
from backend.identity import mfa
from backend.identity.models import RecoveryCode, User, UserSession
from backend.identity.service import IdentityService
from tests.conftest import ORIGIN, Account

LOGIN = "/api/v1/auth/login"
MFA = "/api/v1/auth/mfa"
Login = Callable[[Account], None]


def step() -> int:
    return int(datetime.now(UTC).timestamp()) // mfa.PERIOD


def enable(client: TestClient, owner: Account) -> tuple[str, list[str]]:
    """Cadastra com o código do intervalo anterior, para sobrar o atual ao teste."""
    setup = client.post(f"{MFA}/setup", json={"password": owner.password})
    assert setup.status_code == 200, setup.text
    secret = setup.json()["secret"]
    done = client.post(f"{MFA}/confirm", json={"code": mfa.code_at(secret, step() - 1)})
    assert done.status_code == 200, done.text
    return secret, done.json()["recovery_codes"]


def sign_in(client: TestClient, owner: Account, code: str | None = None) -> tuple[int, str]:
    body = {"email": owner.email, "password": owner.password} | ({"code": code} if code else {})
    response = client.post(LOGIN, json=body)
    ok = response.status_code == 200
    return response.status_code, "" if ok else response.json()["error"]["code"]


@pytest.mark.parametrize(
    ("moment", "code"),
    [(59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")],
)
def test_codes_match_the_published_vectors_of_rfc_6238(moment: int, code: str) -> None:
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert mfa.code_at(secret, moment // 30) == code


def test_login_needs_the_code_after_it_is_enabled(
    client: TestClient, owner: Account, login: Login, db: Session
) -> None:
    login(owner)
    secret, _ = enable(client, owner)
    client.cookies.clear()
    assert sign_in(client, owner) == (401, "mfa_required")
    assert not client.cookies
    assert sign_in(client, owner, "000000") == (401, "mfa_invalid")
    code = mfa.code_at(secret, step())
    assert sign_in(client, owner, code)[0] == 200
    # O mesmo código, visto por cima do ombro, não abre outra sessão.
    assert sign_in(client, owner, code) == (401, "mfa_invalid")
    events = db.scalars(select(SecurityEvent.event_type)).all()
    assert events.count("auth.mfa_failed") == 2


def test_wrong_password_does_not_reveal_that_mfa_exists(
    client: TestClient, owner: Account, login: Login
) -> None:
    login(owner)
    enable(client, owner)
    response = client.post(LOGIN, json={"email": owner.email, "password": "errada-errada"})
    assert response.json()["error"]["code"] == "invalid_credentials"


def test_recovery_code_works_once_and_is_audited(
    client: TestClient, owner: Account, login: Login, db: Session
) -> None:
    login(owner)
    _, codes = enable(client, owner)
    assert len(set(codes)) == mfa.RECOVERY_CODES
    assert sign_in(client, owner, codes[0].lower().replace("-", " "))[0] == 200
    assert client.get(MFA).json()["recovery_codes_left"] == mfa.RECOVERY_CODES - 1
    assert sign_in(client, owner, codes[0]) == (401, "mfa_invalid")
    assert "auth.recovery_code_used" in db.scalars(select(AuditLog.event_type)).all()


def test_codes_are_limited_even_when_one_is_right(
    client: TestClient, owner: Account, login: Login, settings: Settings
) -> None:
    login(owner)
    secret, _ = enable(client, owner)
    for _ in range(settings.mfa_attempts):
        sign_in(client, owner, "000000")
    assert sign_in(client, owner, mfa.code_at(secret, step())) == (429, "too_many_attempts")


def test_nothing_readable_is_stored(
    client: TestClient, owner: Account, login: Login, db: Session
) -> None:
    login(owner)
    secret, codes = enable(client, owner)
    dump = str(db.execute(text("SELECT u::text FROM users u")).all())
    dump += str(db.execute(text("SELECT c::text FROM mfa_recovery_codes c")).all())
    dump += str(db.execute(text("SELECT a::text FROM audit_logs a")).all())
    assert secret not in dump
    assert not any(code in dump or mfa.normalize_code(code) in dump for code in codes)


def test_setup_asks_for_the_password_and_does_not_lock_anyone_out(
    client: TestClient, owner: Account, login: Login
) -> None:
    login(owner)
    assert client.post(f"{MFA}/setup", json={"password": "errada"}).status_code == 403
    assert client.post(f"{MFA}/confirm", json={"code": "123456"}).status_code == 409
    setup = client.post(f"{MFA}/setup", json={"password": owner.password}).json()
    assert setup["uri"].startswith("otpauth://totp/NEXUS%20AI%3Aowner%40example.test?secret=")
    assert {len(row) for row in setup["qr"]} == {len(setup["qr"])}
    assert client.post(f"{MFA}/confirm", json={"code": "000000"}).status_code == 401
    # Um cadastro pela metade não muda o login.
    assert sign_in(client, owner)[0] == 200


def test_enabling_ends_the_other_sessions(
    client: TestClient, owner: Account, login: Login, db: Session
) -> None:
    login(owner)
    other = client.cookies["nexus_session"]
    client.cookies.clear()
    login(owner)
    enable(client, owner)
    assert client.get("/api/v1/auth/me").status_code == 200
    client.cookies.clear()
    client.cookies.set("nexus_session", other)
    assert client.get("/api/v1/auth/me").status_code == 401
    assert len(db.scalars(select(UserSession).where(UserSession.revoked_at.is_(None))).all()) == 1


def test_disabling_needs_password_and_code(
    client: TestClient, owner: Account, login: Login, db: Session
) -> None:
    login(owner)
    secret, codes = enable(client, owner)
    refused = client.post(f"{MFA}/disable", json={"password": owner.password, "code": "000000"})
    assert refused.status_code == 401
    renewed = client.post(
        f"{MFA}/recovery-codes", json={"password": owner.password, "code": codes[1]}
    ).json()["recovery_codes"]
    assert not set(renewed) & set(codes)
    done = client.post(
        f"{MFA}/disable",
        json={"password": owner.password, "code": mfa.code_at(secret, step())},
    )
    assert done.status_code == 204
    assert db.scalars(select(RecoveryCode)).all() == []
    assert sign_in(client, owner)[0] == 200


def test_mandatory_mfa_blocks_everything_but_its_own_setup(
    settings: Settings, owner: Account
) -> None:
    app = create_app(settings.model_copy(update={"require_mfa": True}))
    with TestClient(app, headers={"Origin": ORIGIN}) as client:
        me = client.post(LOGIN, json={"email": owner.email, "password": owner.password}).json()
        assert me["mfa_setup_required"] is True
        for path in ("/api/v1/dashboard", "/api/v1/system/status", "/api/v1/audit-logs"):
            denied = client.get(path)
            assert denied.status_code == 403
            assert denied.json()["error"]["code"] == "mfa_setup_required"
        enable(client, owner)
        assert client.get("/api/v1/system/status").status_code == 200


def test_reset_from_the_server_turns_it_off(
    client: TestClient, owner: Account, login: Login, db: Session, settings: Settings
) -> None:
    login(owner)
    enable(client, owner)
    IdentityService(db, settings).reset_mfa(email=owner.email)
    assert client.get("/api/v1/auth/me").status_code == 401
    assert sign_in(client, owner)[0] == 200
    user = db.scalars(select(User)).one()
    assert user.mfa_secret is None
