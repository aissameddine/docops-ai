from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

from docops_ai.chunking import ChunkingConfig, chunk_pages
from docops_ai.embeddings import PRESETS, Embedder
from docops_ai.ingestion import ingest_pdf


def load_chunks(pdf_dir: Path, size: int, overlap: int):
    chunks = []
    for pdf in sorted(pdf_dir.glob("*.pdf")):
        pages = ingest_pdf(pdf)
        chunks += chunk_pages(pages, ChunkingConfig(chunk_size=size, overlap=overlap))
    return chunks


def is_hit(chunk, item) -> bool:
    return Path(str(chunk.source)).name == item["source"] and chunk.page_number in item["pages"]


def evaluate(embedder: Embedder, chunks, gold, k: int) -> dict:
    _ = embedder.encoder
    t0 = time.perf_counter()
    matrix = embedder.embed_passages([c.text for c in chunks])
    embed_s = time.perf_counter() - t0
    hit1 = hitk = rr = 0.0
    for item in gold:
        scores = matrix @ embedder.embed_query(item["question"])
        order = np.argsort(-scores)
        rank = next((r for r, i in enumerate(order, 1) if is_hit(chunks[i], item)), None)
        if rank:
            hit1 += rank == 1
            hitk += rank <= k
            rr += 1 / rank
    n = len(gold)
    return {
        "hit@1": hit1 / n,
        f"hit@{k}": hitk / n,
        "mrr": rr / n,
        "dim": matrix.shape[1],
        "max_tokens": getattr(embedder.encoder, "max_seq_length", None),
        "embed_s": embed_s,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf-dir", type=Path, default=Path("data/raw"))
    ap.add_argument("--gold", type=Path, default=Path("data/eval/mini_gold.json"))
    ap.add_argument("--models", nargs="+", default=["e5-small", "e5-base", "minilm"])
    ap.add_argument("--size", type=int, default=800)
    ap.add_argument("--overlap", type=int, default=100)
    ap.add_argument("--k", type=int, default=5)
    args = ap.parse_args()

    gold = json.loads(args.gold.read_text(encoding="utf-8"))
    chunks = load_chunks(args.pdf_dir, args.size, args.overlap)
    print(f"{len(chunks)} chunks, {len(gold)} questions\n")

    k = args.k
    print(f"| model | dim | max tokens | hit@1 | hit@{k} | MRR | embed time (s) |")
    print("|---|---|---|---|---|---|---|")
    for name in args.models:
        r = evaluate(Embedder(PRESETS[name]), chunks, gold, k)
        print(
            f"| {name} | {r['dim']} | {r['max_tokens']} | {r['hit@1']:.2f} "
            f"| {r[f'hit@{k}']:.2f} | {r['mrr']:.2f} | {r['embed_s']:.1f} |"
        )


if __name__ == "__main__":
    main()