"""Vetores de significado, calculados neste computador. Nenhum texto sai daqui.

A API do Claude não oferece embeddings. O modelo é o multilingual-e5-small (licença MIT), em uma
versão ONNX reduzida, com revisão e hashes fixos.
"""

import hashlib
import logging
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import httpx2

logger = logging.getLogger(__name__)

# Precisa ser igual à coluna `embedding` do banco.
DIMENSION = 384
_REPOSITORY = "https://huggingface.co/Xenova/multilingual-e5-small/resolve"
_REVISION = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
_MAX_TOKENS = 512


@dataclass(frozen=True)
class ModelFile:
    path: str
    size: int
    sha256: str


FILES = (
    ModelFile(
        "onnx/model_quantized.onnx",
        118_308_185,
        "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
    ),
    ModelFile(
        "tokenizer.json",
        17_082_730,
        "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    ),
)


class Embedder(Protocol):
    """Porta para um modelo de embeddings. `name` identifica quem gerou cada vetor."""

    @property
    def name(self) -> str: ...

    def available(self) -> bool: ...

    def passage(self, text: str) -> list[float]: ...

    def query(self, text: str) -> list[float]: ...


class LocalEmbedder:
    name = f"multilingual-e5-small-q8@{_REVISION[:8]}"

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._lock = threading.Lock()
        self._loaded: tuple[Any, Any] | None = None

    def available(self) -> bool:
        return all(
            (path := self._directory / item.path).is_file() and path.stat().st_size == item.size
            for item in FILES
        )

    def passage(self, text: str) -> list[float]:
        return self._embed(f"passage: {text}")

    def query(self, text: str) -> list[float]:
        return self._embed(f"query: {text}")

    def _load(self) -> tuple[Any, Any]:
        with self._lock:
            if self._loaded is None:
                # Só quem usa a busca paga o carregamento, de cerca de um segundo.
                import onnxruntime
                from tokenizers import Tokenizer, Truncation

                for item in FILES:
                    if _digest(self._directory / item.path) != item.sha256:
                        raise RuntimeError(f"{item.path} foi alterado. Baixe o modelo de novo.")
                options = onnxruntime.SessionOptions()
                options.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2) // 2))
                session = onnxruntime.InferenceSession(
                    self._directory / FILES[0].path, options, providers=["CPUExecutionProvider"]
                )
                tokenizer = Tokenizer.from_file(str(self._directory / FILES[1].path))
                tokenizer.truncation = Truncation(max_length=_MAX_TOKENS)
                self._loaded = session, tokenizer.compile()
            return self._loaded

    def _embed(self, text: str) -> list[float]:
        import numpy

        session, tokenizer = self._load()
        # Um texto por vez: nesta versão reduzida, o preenchimento de um lote muda os vetores.
        encoding = tokenizer.encode(text, encode_special_tokens=True)
        ids = numpy.array([encoding.ids], dtype=numpy.int64)
        hidden = session.run(
            None,
            {
                "input_ids": ids,
                "attention_mask": numpy.ones_like(ids),
                "token_type_ids": numpy.zeros_like(ids),
            },
        )[0]
        mean = hidden[0].mean(axis=0)
        vector: list[float] = (mean / numpy.linalg.norm(mean)).tolist()
        return vector


def download(directory: Path) -> None:
    """Baixa os arquivos que faltam e só os aceita se o hash conferir."""
    for item in FILES:
        target = directory / item.path
        if target.is_file() and _digest(target) == item.sha256:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(f"{target.name}.part")
        url = f"{_REPOSITORY}/{_REVISION}/{item.path}"
        with (
            httpx2.stream("GET", url, follow_redirects=True, timeout=60) as response,
            partial.open("wb") as file,
        ):
            response.raise_for_status()
            for block in response.iter_bytes():
                file.write(block)
        if _digest(partial) != item.sha256:
            partial.unlink()
            raise RuntimeError(f"{item.path} chegou diferente do esperado e foi descartado.")
        partial.replace(target)


def _digest(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()
