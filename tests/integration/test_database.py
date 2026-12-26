import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from tests.conftest import Account, alembic_config


def test_migrations_match_models_and_can_be_reversed(empty_database: str) -> None:
    with alembic_config(empty_database) as config:
        command.upgrade(config, "head")
        command.check(config)  # falha se modelos e migrations divergirem
        command.downgrade(config, "base")
        engine = create_engine(empty_database)
        assert inspect(engine).get_table_names() == ["alembic_version"]
        engine.dispose()
        command.upgrade(config, "head")


def test_pgvector_answers_a_real_similarity_query(db: Session) -> None:
    distance = db.scalar(text("SELECT '[1,0]'::vector <=> '[0,1]'::vector"))
    assert distance == pytest.approx(1.0)


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_logs SET event_type = 'apagado'",
        "DELETE FROM audit_logs",
        "TRUNCATE audit_logs",
    ],
)
def test_audit_trail_cannot_be_rewritten(db: Session, owner: Account, statement: str) -> None:
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text(statement))
    db.rollback()
    assert db.scalar(text("SELECT count(*) FROM audit_logs")) == 1
