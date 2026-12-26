"""O modelo de verdade, quando está instalado. Sem ele, estes testes são pulados."""

from pathlib import Path

import pytest

from backend.knowledge.embeddings import DIMENSION, FILES, LocalEmbedder

DIRECTORY = Path.home() / ".nexus-ai" / "models" / "multilingual-e5-small"
PASSAGES = [
    "Férias: cada pessoa tem direito a trinta dias por ano, divididos em até três períodos.",
    "Reembolso: despesas de viagem são pagas em até dez dias após o envio das notas.",
    "O contrato de aluguel do escritório vence em março e tem multa de três meses.",
]


@pytest.mark.skipif(not LocalEmbedder(DIRECTORY).available(), reason="modelo não instalado")
def test_real_model_finds_the_passage_by_meaning() -> None:
    embedder = LocalEmbedder(DIRECTORY)
    vectors = [embedder.passage(text) for text in PASSAGES]
    assert {len(vector) for vector in vectors} == {DIMENSION}
    for expected, question in enumerate(
        (
            "quantos dias posso descansar no ano?",
            "quando recebo de volta o dinheiro da viagem?",
            "até quando vai a locação da sala?",
        )
    ):
        query = embedder.query(question)
        scores = [sum(a * b for a, b in zip(query, vector, strict=True)) for vector in vectors]
        assert scores.index(max(scores)) == expected


def test_a_changed_model_file_is_never_loaded(tmp_path: Path) -> None:
    embedder = LocalEmbedder(tmp_path)
    assert not embedder.available()
    for item in FILES:
        path = tmp_path / item.path
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as file:
            file.truncate(item.size)
    assert embedder.available()
    with pytest.raises(RuntimeError, match="alterado"):
        embedder.query("teste")
