from collections.abc import Callable
from datetime import datetime
from typing import Any, ClassVar
from uuid import UUID

from sqlalchemy import DateTime, Engine, MetaData, Uuid, create_engine, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.types import UserDefinedType

from backend.core.config import Settings


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map: ClassVar = {datetime: DateTime(timezone=True), UUID: Uuid()}


class UuidPrimaryKey:
    id: Mapped[UUID] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()"), sort_order=-1
    )


class CreatedAt:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Vector(UserDefinedType[list[float]]):
    """Coluna do pgvector. Só o necessário: gravar, ler e comparar por cosseno."""

    cache_ok = True
    render_bind_cast = True

    def __init__(self, dimension: int) -> None:
        self.dimension = dimension

    def get_col_spec(self, **_: Any) -> str:
        return f"vector({self.dimension})"

    def bind_processor(self, _: Any) -> Callable[[list[float] | None], str | None]:
        def process(value: list[float] | None) -> str | None:
            if value is None:
                return None
            if len(value) != self.dimension:
                raise ValueError(f"o vetor tem {len(value)} números, e não {self.dimension}")
            return f"[{','.join(map(str, value))}]"

        return process

    def result_processor(self, _: Any, __: Any) -> Callable[[str | None], list[float] | None]:
        return lambda value: None if value is None else [float(n) for n in value[1:-1].split(",")]


def build_engine(settings: Settings, *, migrations: bool = False) -> Engine:
    url = settings.migration_url if migrations else settings.database_url
    return create_engine(
        url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=10,
        pool_timeout=5,
        # Impede que parâmetros (e-mails, hashes) apareçam em exceções e logs.
        hide_parameters=True,
        connect_args={"connect_timeout": 3},
    )


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
