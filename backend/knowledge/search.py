"""Busca por palavras e por significado, combinadas."""

import logging
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Text, cast, func, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session

from backend.core.database import Vector
from backend.knowledge.embeddings import DIMENSION, Embedder
from backend.knowledge.models import AgentMemory, DocumentChunk

logger = logging.getLogger(__name__)

_CANDIDATES = 20
# Constante usual da fusão de listas (RRF): evita que o primeiro lugar de uma decida tudo.
_FUSION = 60


def ranked(
    db: Session,
    embedder: Embedder,
    model: type[DocumentChunk] | type[AgentMemory],
    allowed: ColumnElement[bool],
    query: str,
    limit: int,
) -> Sequence[UUID]:
    """Ids em ordem de relevância. `allowed` filtra antes: o que não pode ser lido não concorre.

    A comparação de vetores é exata. Com alguns milhares de trechos ela é rápida, e um índice
    aproximado perderia resultados justamente quando o filtro de acesso é restritivo.
    """
    # Uma pergunta inteira raramente tem todas as palavras no texto: basta ter algumas.
    words = cast(
        func.replace(cast(func.plainto_tsquery("portuguese", query), Text), "&", "|"), TSQUERY
    )
    lists = [
        db.scalars(
            select(model.id)
            .where(allowed, model.words.op("@@")(words))
            .order_by(func.ts_rank_cd(model.words, words).desc(), model.id)
            .limit(_CANDIDATES)
        ).all()
    ]
    if vector := _vector(embedder, query):
        distance: ColumnElement[Any] = model.embedding.op("<=>")(cast(vector, Vector(DIMENSION)))
        lists.append(
            db.scalars(
                select(model.id)
                .where(allowed, model.embedding_model == embedder.name)
                .order_by(distance, model.id)
                .limit(_CANDIDATES)
            ).all()
        )
    scores: dict[UUID, float] = {}
    for found in lists:
        for position, row_id in enumerate(found):
            scores[row_id] = scores.get(row_id, 0) + 1 / (_FUSION + position)
    return sorted(scores, key=lambda row_id: -scores[row_id])[:limit]


def _vector(embedder: Embedder, query: str) -> list[float] | None:
    if not embedder.available():
        return None
    try:
        return embedder.query(query)
    except Exception:
        # Sem o modelo, a busca por palavras continua valendo.
        logger.exception("embedding_failed")
        return None
