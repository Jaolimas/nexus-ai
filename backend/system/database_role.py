"""Cria a conta limitada que a aplicação usa em produção.

As migrations rodam com a conta dona das tabelas. A aplicação usa outra, que lê e grava dados, mas
não altera a estrutura, não desliga gatilhos e só acrescenta linhas à auditoria.
"""

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import sql
from psycopg.rows import DictRow, dict_row
from sqlalchemy.engine import make_url

from backend.core.config import Settings
from backend.core.errors import AppError

_SCHEMAS = ("public", "langgraph")


def grant_app_role(settings: Settings) -> str:
    app = make_url(settings.database_url.get_secret_value())
    owner = make_url(settings.migration_url.get_secret_value())
    if not app.username or not app.password or app.username == owner.username:
        raise AppError(
            "Use contas diferentes, com senha: MIGRATION_DATABASE_URL para a dona das tabelas e "
            "DATABASE_URL para a aplicação."
        )
    if (app.host, app.port, app.database) != (owner.host, owner.port, owner.database):
        raise AppError("As duas contas precisam apontar para o mesmo banco.")
    role = sql.Identifier(app.username)
    with psycopg.Connection[DictRow].connect(
        owner.set(drivername="postgresql").render_as_string(hide_password=False),
        autocommit=True,
        row_factory=dict_row,
        prepare_threshold=0,
    ) as connection:
        # As tabelas dos checkpoints são criadas aqui, porque a aplicação não pode criá-las.
        connection.execute("SET search_path = langgraph")
        PostgresSaver(connection).setup()
        connection.execute("RESET search_path")
        with connection.transaction():
            exists = connection.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = %s", (app.username,)
            ).fetchone()
            verb = sql.SQL("ALTER" if exists else "CREATE")
            connection.execute(
                sql.SQL(
                    "{} ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION "
                    "NOBYPASSRLS PASSWORD {}"
                ).format(verb, role, sql.Literal(app.password))
            )
            connection.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(owner.database or "postgres"), role
                )
            )
            connection.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            for name in _SCHEMAS:
                schema = sql.Identifier(name)
                for statement in (
                    "REVOKE ALL ON ALL TABLES IN SCHEMA {} FROM {}",
                    "GRANT USAGE ON SCHEMA {} TO {}",
                    "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {} TO {}",
                    "GRANT USAGE ON ALL SEQUENCES IN SCHEMA {} TO {}",
                ):
                    connection.execute(sql.SQL(statement).format(schema, role))
            connection.execute(sql.SQL("REVOKE UPDATE, DELETE ON audit_logs FROM {}").format(role))
            connection.execute(
                sql.SQL("REVOKE INSERT, UPDATE, DELETE ON alembic_version FROM {}").format(role)
            )
    return app.username
