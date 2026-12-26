from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from redis import Redis
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.audit.service import record_audit, record_security_event
from backend.core.config import Settings
from backend.core.errors import (
    AppError,
    Conflict,
    InvalidCredentials,
    NotAuthenticated,
    NotFound,
    PermissionDenied,
    TooManyAttempts,
)
from backend.core.rate_limit import RateLimiter
from backend.core.security import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    hash_password,
    keyed_hash,
    needs_rehash,
    new_token,
    verify_password,
)
from backend.identity import mfa
from backend.identity.models import Organization, RecoveryCode, Role, User, UserSession
from backend.identity.rbac import OWNER, create_default_roles
from backend.organization.catalog import sync_catalog

_LAST_SEEN_RESOLUTION = timedelta(minutes=1)
_BOOTSTRAP_LOCK = 4_701_001


@dataclass(frozen=True)
class ClientInfo:
    ip_address: str | None
    user_agent: str | None


@dataclass(frozen=True)
class LoginResult:
    token: str
    expires_at: datetime
    user: User


class IdentityService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._settings = settings

    def _hash(self, purpose: str, value: str) -> str:
        return keyed_hash(self._settings.app_secret_key.get_secret_value(), purpose, value)

    def login(
        self,
        redis: Redis,
        *,
        email: str,
        password: str,
        client: ClientInfo,
        code: str | None = None,
    ) -> LoginResult:
        email = normalize_email(email)
        limiter = RateLimiter(redis)
        account_key = f"login:account:{self._hash('email', email)}"
        self._check_login_limits(limiter, account_key, client)

        user = self._db.scalar(
            select(User).where(func.lower(User.email) == email).options(*_USER_GRAPH)
        )
        password_ok = verify_password(user.password_hash if user else None, password)
        if user is None or not password_ok or not user.is_active:
            record_security_event(
                self._db,
                event_type="auth.login_failed",
                severity="warning",
                organization_id=user.organization_id if user else None,
                user_id=user.id if user else None,
                ip_address=client.ip_address,
            )
            self._db.commit()
            raise InvalidCredentials("E-mail ou senha incorretos.")

        if user.mfa_enabled_at:
            if not code:
                raise mfa.MfaRequired("Digite o código do seu aplicativo autenticador.")
            self._require_code(limiter, user, code, client)
        limiter.clear(account_key)
        if needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
        return self._open_session(user, client)

    def open_demo(self, redis: Redis, client: ClientInfo) -> LoginResult:
        """Sessão de visita, só em uma instalação de demonstração, que não aceita mudanças."""
        user = None
        if self._settings.demo_mode:
            RateLimiter(redis).hit(
                f"demo:ip:{client.ip_address}",
                limit=self._settings.login_attempts_per_ip,
                window_seconds=self._settings.login_window_seconds,
            )
            user = self._db.scalar(
                select(User).join(User.organization).where(Organization.is_demo).limit(1)
            )
        if user is None:
            raise NotFound("Endereço não encontrado.")
        return self._open_session(user, client)

    def _open_session(self, user: User, client: ClientInfo) -> LoginResult:
        token = new_token()
        now = datetime.now(UTC)
        session = UserSession(
            user_id=user.id,
            token_hash=self._hash("session", token),
            last_seen_at=now,
            expires_at=now + timedelta(hours=self._settings.session_ttl_hours),
            ip_address=client.ip_address,
            user_agent=(client.user_agent or "")[:255] or None,
        )
        self._db.add(session)
        self._db.flush()
        record_audit(
            self._db,
            organization_id=user.organization_id,
            actor_type="user",
            actor_id=user.id,
            event_type="auth.login",
            entity_type="user_session",
            entity_id=session.id,
        )
        self._db.commit()
        return LoginResult(token=token, expires_at=session.expires_at, user=user)

    # Segundo fator

    def start_mfa(self, redis: Redis, user: User, password: str) -> tuple[str, str]:
        """Gera o segredo, que só passa a valer depois de `confirm_mfa`."""
        self._confirm_identity(redis, user, password)
        if user.mfa_enabled_at:
            raise Conflict("O segundo fator já está ligado.")
        secret = mfa.new_secret()
        user.mfa_secret = self._box().seal(secret)
        self._db.commit()
        return secret, mfa.provisioning_uri(secret, user.email)

    def confirm_mfa(self, redis: Redis, session: UserSession, code: str) -> list[str]:
        user = session.user
        if user.mfa_enabled_at:
            raise Conflict("O segundo fator já está ligado.")
        if not user.mfa_secret:
            raise Conflict("Comece o cadastro pela sua senha.")
        self._limit_codes(RateLimiter(redis), user)
        if not self._accept_totp(user, mfa.normalize_code(code)):
            raise mfa.MfaInvalid("O código não confere. Veja se a hora do celular está certa.")
        user.mfa_enabled_at = datetime.now(UTC)
        # Uma sessão aberta antes, talvez por outra pessoa, não passou pelo segundo fator.
        self._db.execute(
            update(UserSession)
            .where(
                UserSession.user_id == user.id,
                UserSession.id != session.id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(UTC))
        )
        codes = self._replace_recovery_codes(user)
        self._audit_user(user, "auth.mfa_enabled")
        self._db.commit()
        return codes

    def disable_mfa(self, redis: Redis, user: User, password: str, code: str) -> None:
        self._confirm_identity(redis, user, password)
        self._require_code(RateLimiter(redis), user, code, None)
        self._clear_mfa(user)
        self._audit_user(user, "auth.mfa_disabled")
        self._db.commit()

    def renew_recovery_codes(self, redis: Redis, user: User, password: str, code: str) -> list[str]:
        self._confirm_identity(redis, user, password)
        self._require_code(RateLimiter(redis), user, code, None)
        codes = self._replace_recovery_codes(user)
        self._audit_user(user, "auth.recovery_codes_renewed")
        self._db.commit()
        return codes

    def recovery_codes_left(self, user: User) -> int:
        return (
            self._db.scalar(
                select(func.count())
                .select_from(RecoveryCode)
                .where(RecoveryCode.user_id == user.id, RecoveryCode.used_at.is_(None))
            )
            or 0
        )

    def reset_mfa(self, *, email: str) -> None:
        """Para quem perdeu o celular e os códigos. Só é exposto pela CLI, no servidor."""
        user = self._user_by_email(email)
        self._clear_mfa(user)
        self._end_sessions(user)
        self._audit_user(user, "auth.mfa_reset", system=True)
        self._db.commit()

    def _box(self) -> mfa.SecretBox:
        return mfa.SecretBox(self._settings.app_secret_key.get_secret_value())

    def _confirm_identity(self, redis: Redis, user: User, password: str) -> None:
        """Uma sessão esquecida aberta não basta para mexer no segundo fator."""
        limiter = RateLimiter(redis)
        key = f"confirm:{user.id}"
        limiter.hit(
            key,
            limit=self._settings.login_attempts_per_account,
            window_seconds=self._settings.login_window_seconds,
        )
        if not verify_password(user.password_hash, password):
            # 403, e não 401: a sessão continua válida.
            raise PermissionDenied("A senha não confere.")
        limiter.clear(key)

    def _limit_codes(self, limiter: RateLimiter, user: User) -> None:
        limiter.hit(
            f"mfa:{user.id}",
            limit=self._settings.mfa_attempts,
            window_seconds=self._settings.login_window_seconds,
        )

    def _require_code(
        self, limiter: RateLimiter, user: User, code: str, client: ClientInfo | None
    ) -> None:
        self._limit_codes(limiter, user)
        typed = mfa.normalize_code(code)
        accepted = (
            self._accept_totp(user, typed)
            if len(typed) == mfa.DIGITS
            else self._accept_recovery(user, typed)
        )
        if not accepted:
            record_security_event(
                self._db,
                event_type="auth.mfa_failed",
                severity="warning",
                organization_id=user.organization_id,
                user_id=user.id,
                ip_address=client.ip_address if client else None,
            )
            self._db.commit()
            raise mfa.MfaInvalid("O código não confere ou já foi usado.")
        limiter.clear(f"mfa:{user.id}")

    def _accept_totp(self, user: User, code: str) -> bool:
        # A trava impede que dois logins simultâneos usem o mesmo código.
        self._db.refresh(user, ["mfa_secret", "mfa_last_step"], with_for_update=True)
        if not user.mfa_secret:
            return False
        secret = self._box().open(user.mfa_secret)
        step = mfa.matching_step(secret, code, datetime.now(UTC), user.mfa_last_step)
        if step is None:
            return False
        user.mfa_last_step = step
        return True

    def _accept_recovery(self, user: User, code: str) -> bool:
        used = self._db.scalar(
            update(RecoveryCode)
            .where(
                RecoveryCode.user_id == user.id,
                RecoveryCode.code_hash == self._hash("recovery", code),
                RecoveryCode.used_at.is_(None),
            )
            .values(used_at=datetime.now(UTC))
            .returning(RecoveryCode.id)
        )
        if used is None:
            return False
        self._audit_user(user, "auth.recovery_code_used")
        return True

    def _replace_recovery_codes(self, user: User) -> list[str]:
        self._db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
        codes = mfa.new_recovery_codes()
        self._db.add_all(
            RecoveryCode(
                user_id=user.id, code_hash=self._hash("recovery", mfa.normalize_code(code))
            )
            for code in codes
        )
        return codes

    def _clear_mfa(self, user: User) -> None:
        user.mfa_secret = user.mfa_enabled_at = user.mfa_last_step = None
        self._db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))

    def _audit_user(self, user: User, event_type: str, *, system: bool = False) -> None:
        record_audit(
            self._db,
            organization_id=user.organization_id,
            actor_type="system" if system else "user",
            actor_id=None if system else user.id,
            event_type=event_type,
            entity_type="user",
            entity_id=user.id,
            details={"source": "cli"} if system else None,
        )

    def _user_by_email(self, email: str) -> User:
        user = self._db.scalar(select(User).where(func.lower(User.email) == normalize_email(email)))
        if user is None:
            raise AppError("Nenhum usuário com esse e-mail.")
        return user

    def _end_sessions(self, user: User) -> None:
        self._db.execute(
            update(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )

    def _check_login_limits(
        self, limiter: RateLimiter, account_key: str, client: ClientInfo
    ) -> None:
        window = self._settings.login_window_seconds
        try:
            limiter.hit(
                f"login:ip:{client.ip_address}",
                limit=self._settings.login_attempts_per_ip,
                window_seconds=window,
            )
            limiter.hit(
                account_key,
                limit=self._settings.login_attempts_per_account,
                window_seconds=window,
            )
        except TooManyAttempts:
            record_security_event(
                self._db,
                event_type="auth.login_rate_limited",
                severity="warning",
                ip_address=client.ip_address,
            )
            self._db.commit()
            raise

    def authenticate(self, token: str | None) -> UserSession:
        if not token:
            raise NotAuthenticated("Entre para continuar.")
        session = self._db.scalar(
            select(UserSession)
            .where(UserSession.token_hash == self._hash("session", token))
            .options(joinedload(UserSession.user).options(*_USER_GRAPH))
        )
        now = datetime.now(UTC)
        idle_limit = timedelta(minutes=self._settings.session_idle_minutes)
        if (
            session is None
            or session.revoked_at is not None
            or session.expires_at <= now
            or session.last_seen_at + idle_limit <= now
            or not session.user.is_active
        ):
            raise NotAuthenticated("Sua sessão terminou. Entre novamente.")
        if now - session.last_seen_at > _LAST_SEEN_RESOLUTION:
            session.last_seen_at = now
            self._db.commit()
        return session

    def logout(self, session: UserSession) -> None:
        session.revoked_at = datetime.now(UTC)
        record_audit(
            self._db,
            organization_id=session.user.organization_id,
            actor_type="user",
            actor_id=session.user_id,
            event_type="auth.logout",
            entity_type="user_session",
            entity_id=session.id,
        )
        self._db.commit()

    def create_owner(
        self,
        *,
        organization_name: str,
        email: str,
        display_name: str,
        password: str,
        demo: bool = False,
    ) -> User:
        """Cria a organização e seu único proprietário inicial. Só é exposto pela CLI."""
        validate_password(password)
        email = normalize_email(email)
        if "@" not in email:
            raise AppError("Informe um e-mail válido.")
        # Duas execuções simultâneas não podem criar dois proprietários.
        self._db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _BOOTSTRAP_LOCK})
        if self._db.scalar(select(func.count()).select_from(Organization)):
            raise AppError("Já existe um proprietário. Use reset-password para trocar a senha.")
        organization = Organization(name=organization_name.strip(), is_demo=demo)
        self._db.add(organization)
        self._db.flush()
        roles = create_default_roles(self._db, organization)
        sync_catalog(self._db, organization.id)
        user = User(
            organization_id=organization.id,
            email=email,
            display_name=display_name.strip(),
            password_hash=hash_password(password),
            roles=[roles[OWNER]],
        )
        self._db.add(user)
        self._db.flush()
        record_audit(
            self._db,
            organization_id=organization.id,
            actor_type="system",
            event_type="organization.created",
            entity_type="organization",
            entity_id=organization.id,
            details={"owner_id": str(user.id), "source": "cli"},
        )
        self._db.commit()
        return user

    def reset_password(self, *, email: str, password: str) -> None:
        validate_password(password)
        user = self._user_by_email(email)
        user.password_hash = hash_password(password)
        self._end_sessions(user)
        self._audit_user(user, "auth.password_reset", system=True)
        self._db.commit()


_USER_GRAPH = (
    joinedload(User.organization),
    selectinload(User.roles).selectinload(Role.permissions),
)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_password(password: str) -> None:
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise AppError(
            f"A senha precisa ter entre {MIN_PASSWORD_LENGTH} e {MAX_PASSWORD_LENGTH} caracteres."
        )
