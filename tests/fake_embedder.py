"""Modelo de busca previsível, só para testes: conta letras em vez de entender o texto."""

import math

from backend.knowledge.embeddings import DIMENSION


class FakeEmbedder:
    name = "fake"

    def __init__(self) -> None:
        self.installed = True
        self.seen: list[str] = []

    def available(self) -> bool:
        return self.installed

    def passage(self, text: str) -> list[float]:
        self.seen.append(text)
        return self._vector(text)

    def query(self, text: str) -> list[float]:
        return self._vector(text)

    @staticmethod
    def _vector(text: str) -> list[float]:
        vector = [0.0] * DIMENSION
        vector[0] = 0.01
        for character in text.lower():
            vector[ord(character) % DIMENSION] += 1
        size = math.sqrt(sum(value * value for value in vector))
        return [value / size for value in vector]
