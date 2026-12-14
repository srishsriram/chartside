"""CPU text embeddings with fastembed (ONNX), shared by ingestion and search.

bge-small-en-v1.5 is small enough to embed every chunk on the CPU in minutes and
leaves the GPU to the LLM. bge models expect a query instruction; fastembed's
query_embed adds it, passage_embed does not.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from functools import cache

import numpy as np
from fastembed import TextEmbedding

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIM = 384


@cache
def _model() -> TextEmbedding:
    return TextEmbedding(model_name=EMBEDDING_MODEL)


def embed_passages(texts: Iterable[str], batch_size: int = 128) -> Iterator[np.ndarray]:
    yield from _model().passage_embed(list(texts), batch_size=batch_size)


def embed_query(query: str) -> np.ndarray:
    return next(iter(_model().query_embed(query)))
