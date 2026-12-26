import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from apps.api.app import create_app
from backend.audit.models import SecurityEvent
from backend.core.config import Settings
from backend.core.errors import AppError
from backend.identity.models import Role, User, UserSession
from backend.identity.rbac import VIEWER
from backend.identity.service import IdentityService
from tests.conftest import ORIGIN, Account

LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"
Login = Callable[[Account], None]


def test_login_opens_a_protected_session(client: TestClient, owner: Account, db: Session) -> None:
    response = client.post(
        LOGIN, json={"email": " Owner@Example.TEST ", "password": owner.password}
    )
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert owner.password not in response.text

    me = client.get(ME).json()
    assert me["email"] == owner.email
    assert me["permissions"] == [
        "agents.manage",
        "agents.run",
        "approvals.decide",
        "approvals.manage",
        "approvals.read",
        "audit.read",
        "data.read",
        "integrations.manage",
        "knowledge.manage",
        "knowledge.read",
        "organization.read",
        "system.read",
        "usage.read",
    ]

    stored = db.scalars(select(UserSession)).one()
    assert stored.token_hash != client.cookies["nexus_session"]


def test_unknown_account_and_wrong_password_look_the_same(
    client: TestClient, owner: Account, db: Session
) -> None:
    wrong = client.post(LOGIN, json={"email": owner.email, "password": "senha-incorreta"})
    unknown = client.post(LOGIN, json={"email": "x@example.test", "password": "senha-incorreta"})
    assert wrong.status_code == unknown.status_code == 401
    for response in (wrong, unknown):
        assert response.json()["error"]["code"] == "invalid_credentials"
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]
    events = db.scalars(select(SecurityEvent.event_type)).all()
    assert events == ["auth.login_failed", "auth.login_failed"]


@pytest.mark.parametrize("path", [ME, "/api/v1/system/status", "/api/v1/audit-logs"])
def test_protected_routes_require_a_session(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 401
    client.cookies.set("nexus_session", "token-inventado")
    assert client.get(path).status_code == 401


def test_logout_revokes_the_token_on_the_server(
    client: TestClient, owner: Account, login: Login
) -> None:
    login(owner)
    token = client.cookies["nexus_session"]
    assert client.post("/api/v1/auth/logout").status_code == 204
    client.cookies.set("nexus_session", token)
    assert client.get(ME).status_code == 401


@pytest.mark.parametrize(
    "change",
    [
        lambda now: {"expires_at": now - timedelta(seconds=1)},
        lambda now: {"last_seen_at": now - timedelta(minutes=121)},
    ],
    ids=["expired", "idle"],
)
def test_old_sessions_stop_working(
    client: TestClient,
    owner: Account,
    login: Login,
    db: Session,
    change: Callable[[datetime], dict[str, datetime]],
) -> None:
    login(owner)
    db.execute(update(UserSession).values(**change(datetime.now(UTC))))
    db.commit()
    assert client.get(ME).status_code == 401


def test_deactivated_user_loses_access_immediately(
    client: TestClient, owner: Account, login: Login, db: Session
) -> None:
    login(owner)
    db.execute(update(User).values(is_active=False))
    db.commit()
    assert client.get(ME).status_code == 401
    response = client.post(LOGIN, json={"email": owner.email, "password": owner.password})
    assert response.status_code == 401


def test_account_is_limited_even_with_the_right_password(
    client: TestClient, owner: Account, settings: Settings
) -> None:
    for _ in range(settings.login_attempts_per_account):
        assert client.post(LOGIN, json={"email": owner.email, "password": "x"}).status_code == 401
    blocked = client.post(LOGIN, json={"email": owner.email, "password": owner.password})
    assert blocked.status_code == 429
    assert 0 < int(blocked.headers["retry-after"]) <= settings.login_window_seconds


def test_success_clears_the_account_counter(
    client: TestClient, owner: Account, login: Login, settings: Settings
) -> None:
    for _ in range(2):
        for _ in range(settings.login_attempts_per_account - 1):
            client.post(LOGIN, json={"email": owner.email, "password": "x"})
        login(owner)


def test_viewer_cannot_read_the_audit_trail(
    client: TestClient, owner: Account, login: Login, db: Session
) -> None:
    user = db.scalars(select(User)).one()
    user.roles = [db.scalars(select(Role).where(Role.code == VIEWER)).one()]
    db.commit()
    login(owner)
    assert client.get("/api/v1/system/status").status_code == 200
    denied = client.get("/api/v1/audit-logs")
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
        {"Origin": ORIGIN, "Sec-Fetch-Site": "cross-site"},
    ],
)
def test_other_sites_cannot_change_state(
    client: TestClient, owner: Account, login: Login, headers: dict[str, str]
) -> None:
    login(owner)
    response = client.post("/api/v1/auth/logout", headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "origin_not_allowed"
    assert client.get(ME).status_code == 200


def test_validation_error_does_not_echo_the_password(client: TestClient) -> None:
    secret = "S3GREDO" * 40
    response = client.post(LOGIN, json={"email": "a@example.test", "password": secret})
    assert response.status_code == 422
    assert "S3GREDO" not in response.text


def test_password_never_reaches_the_logs(
    client: TestClient, owner: Account, login: Login, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        login(owner)
    output = "\n".join(str(vars(record)) for record in caplog.records)
    assert "/api/v1/auth/login" in output
    assert owner.password not in output
    assert client.cookies["nexus_session"] not in output


def test_login_is_refused_when_the_limiter_is_down(settings: Settings, owner: Account) -> None:
    broken = settings.model_copy(
        update={"redis_url": type(settings.redis_url)("redis://127.0.0.1:1/0")}
    )
    with TestClient(create_app(broken)) as client:
        response = client.post(LOGIN, json={"email": owner.email, "password": owner.password})
    assert response.status_code == 503


def test_only_one_owner_can_be_bootstrapped(
    db: Session, settings: Settings, owner: Account
) -> None:
    with pytest.raises(AppError, match="Já existe"):
        IdentityService(db, settings).create_owner(
            organization_name="Outra", email="b@example.test", display_name="B", password="x" * 12
        )


def test_password_reset_ends_every_session(
    client: TestClient, owner: Account, login: Login, db: Session, settings: Settings
) -> None:
    login(owner)
    IdentityService(db, settings).reset_password(email=owner.email, password="outra-senha-longa")
    assert client.get(ME).status_code == 401
    login(Account(owner.email, "outra-senha-longa"))
