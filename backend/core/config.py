from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER = "replace_me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        # `ANTHROPIC_API_KEY=` sem valor significa não configurado.
        env_ignore_empty=True,
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_secret_key: SecretStr
    frontend_url: str = "http://localhost:3000"
    database_url: SecretStr
    redis_url: SecretStr
    redis_emulated: bool = False
    # Conta que cria e altera tabelas. A aplicação usa DATABASE_URL, sem esse poder.
    migration_database_url: SecretStr | None = None
    # `worker` deixa as tarefas dos agentes em um processo separado da API.
    execution_mode: Literal["inline", "worker"] = "inline"
    # Só leitura, com dados fictícios e sem IA.
    demo_mode: bool = False
    # Sem valor: obrigatório em produção, opcional no computador da pessoa.
    require_mfa: bool | None = None
    # Leituras de fontes que não sustentam nenhuma resposta, e o histórico de consultas.
    retention_days: int = Field(default=90, ge=30, le=3650)
    session_ttl_hours: int = Field(default=12, ge=1, le=168)
    session_idle_minutes: int = Field(default=120, ge=5, le=1440)
    login_attempts_per_account: int = Field(default=10, ge=1)
    login_attempts_per_ip: int = Field(default=30, ge=1)
    mfa_attempts: int = Field(default=5, ge=1)
    login_window_seconds: int = Field(default=900, ge=1)

    ai_provider: Literal["claude_code", "anthropic"] = "anthropic"
    claude_code_path: str | None = None
    anthropic_api_key: SecretStr | None = None
    ai_model: str = "claude-opus-5-6"
    ai_budget_24h_usd: Decimal = Field(default=Decimal("2.00"), gt=0)
    ai_mission_budget_usd: Decimal = Field(default=Decimal("1.50"), gt=0)
    ai_max_concurrent_runs: int = Field(default=3, ge=1, le=20)

    # Fontes externas que exigem cadastro. Sem a chave, a integração aparece como não configurada.
    news_api_key: SecretStr | None = None
    alpha_vantage_api_key: SecretStr | None = None
    dados_abertos_api_key: SecretStr | None = None
    # A SEC pede que todo programa informe um e-mail de contato. Ele vai em cada consulta.
    sec_contact_email: SecretStr | None = None

    # Modelo local da busca por significado. Sem ele, a busca usa só as palavras.
    embedding_model_dir: Path | None = None

    # Envio opcional do rastro das execuções ao Langfuse. Só números e nomes, sem conteúdo.
    langfuse_host: str = "https://cloud.langfuse.com"
    langfuse_project_id: str | None = None
    langfuse_secret_key: SecretStr | None = None

    # Ações externas. Só acontecem depois de uma pessoa aprovar.
    approval_ttl_hours: int = Field(default=72, ge=1, le=720)
    export_dir: Path | None = None
    # O endereço do webhook dá acesso ao canal: é um segredo.
    message_webhook_url: SecretStr | None = None
    smtp_host: str | None = None
    smtp_port: Literal[465, 587] = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None

    @field_validator(
        "export_dir",
        "message_webhook_url",
        "smtp_host",
        "smtp_username",
        "smtp_password",
        "smtp_from",
        "embedding_model_dir",
        "langfuse_project_id",
        "langfuse_secret_key",
        "migration_database_url",
        "require_mfa",
        mode="before",
    )
    @classmethod
    def blank_is_missing(cls, value: object) -> object:
        """O .env.example traz as variáveis opcionais vazias."""
        return None if isinstance(value, str) and not value.strip() else value

    @property
    def exports_path(self) -> Path | None:
        if self.export_dir:
            return self.export_dir.expanduser().absolute()
        # Em produção a pasta precisa ser escolhida: o servidor não é o computador da pessoa.
        return None if self.is_production else Path.home() / ".nexus-ai" / "exports"

    @property
    def embedding_model_path(self) -> Path:
        if self.embedding_model_dir:
            return self.embedding_model_dir.expanduser().absolute()
        return Path.home() / ".nexus-ai" / "models" / "multilingual-e5-small"

    @property
    def mfa_mandatory(self) -> bool:
        if self.demo_mode:
            return False
        return self.is_production if self.require_mfa is None else self.require_mfa

    @property
    def worker_expected(self) -> bool:
        return self.execution_mode == "worker" and not self.demo_mode

    @property
    def migration_url(self) -> SecretStr:
        return self.migration_database_url or self.database_url

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def session_cookie_name(self) -> str:
        # O prefixo __Host- só é aceito pelo navegador com Secure e Path=/.
        return "__Host-nexus_session" if self.is_production else "nexus_session"

    @model_validator(mode="after")
    def reject_unsafe_values(self) -> Self:
        secret = self.app_secret_key.get_secret_value()
        if secret == PLACEHOLDER or len(secret) < 32:
            raise ValueError("APP_SECRET_KEY precisa ter ao menos 32 caracteres aleatórios")
        if self.langfuse_secret_key and not self.langfuse_host.startswith(
            ("https://", "http://localhost", "http://127.0.0.1")
        ):
            raise ValueError("LANGFUSE_HOST precisa usar https")
        if self.is_production:
            if not self.frontend_url.startswith("https://"):
                raise ValueError("FRONTEND_URL precisa usar https em produção")
            if self.ai_provider == "claude_code" and not self.demo_mode:
                # O login é pessoal: não pode atender outras pessoas em um site publicado.
                raise ValueError("AI_PROVIDER=claude_code só vale no computador de quem usa")
            if self.redis_emulated:
                raise ValueError("O emulador de Redis não pode ser usado em produção")
            if PLACEHOLDER in self.database_url.get_secret_value():
                raise ValueError("DATABASE_URL ainda contém o valor de exemplo")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
