from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class EmbeddingConfig:
    model_name: str
    query_prefix: str = ""  # E5 "query: " / "passage: "
    passage_prefix: str = ""
    batch_size: int = 32


PRESETS: dict[str, EmbeddingConfig] = {
    "e5-small": EmbeddingConfig("intfloat/multilingual-e5-small", "query: ", "passage: "),
    "e5-base": EmbeddingConfig("intfloat/multilingual-e5-base", "query: ", "passage: "),
    "minilm": EmbeddingConfig("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"),
    "bge-m3": EmbeddingConfig("BAAI/bge-m3"),
}

DEFAULT_PRESET = "e5-base"  # chosen on Syntec and real-document benchmarks, see devlog


class Embedder:
    def __init__(self, config: EmbeddingConfig, encoder: Any | None = None) -> None:
        self.config = config
        self._encoder = encoder

    @property
    def encoder(self) -> Any:
        if self._encoder is None:
            from sentence_transformers import SentenceTransformer

            self._encoder = SentenceTransformer(self.config.model_name)
        return self._encoder

    def _encode(self, texts: Sequence[str], prefix: str) -> np.ndarray:
        vectors = self.encoder.encode(
            [prefix + t for t in texts],
            batch_size=self.config.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)

    def embed_passages(self, texts: Sequence[str]) -> np.ndarray:
        """Shape (n, dim). Rows are unit-length, so dot product = cosine similarity."""
        return self._encode(texts, self.config.passage_prefix)

    def embed_query(self, text: str) -> np.ndarray:
        """Shape (dim,)."""
        return self._encode([text], self.config.query_prefix)[0]
