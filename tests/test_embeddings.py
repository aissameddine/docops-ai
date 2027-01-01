import numpy as np

from docops_ai.embeddings import DEFAULT_PRESET, PRESETS, Embedder, EmbeddingConfig

class FakeEncoder:
    def __init__(self):
        self.seen: list[str] = []

    def encode(self, sentences, **kwargs):
        self.seen.extend(sentences)
        return np.tile(np.array([3.0, 4.0]), (len(sentences), 1)) / 5.0


def make(prefixes=("", "")):
    cfg = EmbeddingConfig("fake", query_prefix=prefixes[0], passage_prefix=prefixes[1])
    enc = FakeEncoder()
    return Embedder(cfg, encoder=enc), enc


def test_passages_shape_and_dtype():
    emb, _ = make()
    out = emb.embed_passages(["a", "b", "c"])
    assert out.shape == (3, 2)
    assert out.dtype == np.float32


def test_query_is_one_dimensional():
    emb, _ = make()
    assert emb.embed_query("hello").shape == (2,)


def test_prefixes_are_applied():
    emb, enc = make(("query: ", "passage: "))
    emb.embed_passages(["doc"])
    emb.embed_query("question")
    assert enc.seen == ["passage: doc", "query: question"]


def test_no_model_loaded_when_encoder_injected():
    emb, _ = make()
    assert emb.encoder is not None

def test_default_preset_exists():
    assert DEFAULT_PRESET in PRESETS