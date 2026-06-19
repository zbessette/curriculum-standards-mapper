from __future__ import annotations

import hashlib
import math


class FakeEmbeddingClient:
    """Deterministic, unit-length embeddings derived from text — for tests."""

    def __init__(self, dim: int = 8) -> None:
        if dim > 32:
            raise ValueError(
                "dim must be <= 32 (SHA-256 digest length); "
                "larger dims would produce correlated dimensions"
            )
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        vals = [digest[i % len(digest)] / 255.0 for i in range(self.dim)]
        norm = math.sqrt(sum(v * v for v in vals)) or 1.0
        return [v / norm for v in vals]
