from __future__ import annotations

from typing import Protocol, Sequence

import numpy as np


class VectorIndex(Protocol):
    def add(self, vector_id: int, vector: Sequence[float]) -> None: ...
    def search(self, query: Sequence[float], k: int) -> list[tuple[int, float]]: ...


def _unit(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    return v / n if n else v


class NumpyVectorIndex:
    """Brute-force cosine index. Adequate for small corpora; swappable later."""

    def __init__(self) -> None:
        self._ids: list[int] = []
        self._mat: np.ndarray | None = None

    def add(self, vector_id: int, vector: Sequence[float]) -> None:
        v = _unit(np.asarray(vector, dtype=np.float32))
        self._ids.append(vector_id)
        self._mat = v[None, :] if self._mat is None else np.vstack([self._mat, v])

    def search(self, query: Sequence[float], k: int) -> list[tuple[int, float]]:
        if self._mat is None:
            return []
        q = _unit(np.asarray(query, dtype=np.float32))
        sims = self._mat @ q
        order = np.argsort(-sims)[:k]
        return [(self._ids[i], float(sims[i])) for i in order]
