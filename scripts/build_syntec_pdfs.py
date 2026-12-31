"""Turn the public Syntec retrieval dataset into PDFs plus a page-level gold file.

The dataset (mteb/SyntecRetrieval) has 90 articles and 100 questions, each question
labeled with the article that answers it. It has no pages, so we lay the articles out
as a real multi-page PDF and record which page(s) each answer article lands on.

    uv run python scripts/build_syntec_pdfs.py
    uv run python scripts/compare_embeddings.py --pdf-dir data/syntec \
        --gold data/syntec/gold.json --models e5-small e5-base minilm

Text is mapped to Latin-1 (curly quotes -> straight, "oe" ligature -> "oe") because the
built-in PDF font cannot draw other characters. This affects every model equally.
The dataset license is "unknown": keep data/syntec out of git.
"""

from __future__ import annotations

import argparse
import json
import unicodedata
from collections import defaultdict
from pathlib import Path

import pymupdf

PAGE_W, PAGE_H = 595, 842
MARGIN_X, TOP, BOTTOM = 56, 80, 790
FONT, BOLD, SIZE, LEADING = "helv", "hebo", 10.5, 14
WIDTH = PAGE_W - 2 * MARGIN_X
LINES_PER_PAGE = int((BOTTOM - TOP) / LEADING)

_CHAR_MAP = {
    "\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-",
    "\u2014": "-", "\u2026": "...", "\u00a0": " ", "\u202f": " ", "\u0153": "oe",
    "\u0152": "OE", "\u20ac": "EUR", "\u2022": "-", "\u2212": "-", "\t": " ", "\r": "",
}  # fmt: skip


def to_latin1(text: str) -> str:
    out = []
    for ch in unicodedata.normalize("NFC", text):
        ch = _CHAR_MAP.get(ch, ch)
        out.append(ch if all(ord(c) < 256 for c in ch) else "?")
    return "".join(out)


def wrap(text: str, font: str) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        words = para.split()
        if not words:
            lines.append("")
            continue
        cur = ""
        for word in words:
            trial = f"{cur} {word}".strip()
            if pymupdf.get_text_length(trial, fontname=font, fontsize=SIZE) <= WIDTH:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


def layout(articles: list[tuple[str, str]]):
    """articles: (heading, body). Returns pages of (text, bold) lines and the page set
    (1-based) that each article touches."""
    pages: list[list[tuple[str, bool]]] = [[]]
    spans: list[set[int]] = []

    def add(line: str, bold: bool, idx: int | None) -> None:
        if len(pages[-1]) == LINES_PER_PAGE:
            pages.append([])
        if not line and not pages[-1]:
            return  # no blank line at the top of a page
        pages[-1].append((line, bold))
        if line and idx is not None:
            spans[idx].add(len(pages))

    for idx, (heading, body) in enumerate(articles):
        spans.append(set())
        if LINES_PER_PAGE - len(pages[-1]) < 3 and pages[-1]:
            pages.append([])  # keep a heading together with some of its text
        for line in wrap(heading, BOLD):
            add(line, True, idx)
        for line in wrap(body, FONT):
            add(line, False, idx)
        add("", False, None)
    return pages, spans


def render(pages, title: str, path: Path) -> None:
    doc = pymupdf.open()
    for n, lines in enumerate(pages, 1):
        page = doc.new_page(width=PAGE_W, height=PAGE_H)
        page.insert_text((MARGIN_X, 45), title, fontsize=9, fontname=FONT)
        for i, (text, bold) in enumerate(lines):
            if text:
                page.insert_text(
                    (MARGIN_X, TOP + i * LEADING), text, fontsize=SIZE,
                    fontname=BOLD if bold else FONT,
                )  # fmt: skip
        page.insert_text((PAGE_W / 2 - 20, 815), f"Page {n}", fontsize=9, fontname=FONT)
    doc.set_metadata({"title": title})
    doc.save(path)
    doc.close()


def build(corpus, queries, qrels, out_dir: Path, n_docs: int = 3) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    arts = []
    for row in corpus:
        aid = str(row["_id"])
        heading = to_latin1((row.get("title") or "").strip()) or f"Article {aid}"
        arts.append((aid, heading, to_latin1(row["text"])))

    base, extra = divmod(len(arts), n_docs)
    location: dict[str, tuple[str, set[int]]] = {}
    start = 0
    for d in range(n_docs):
        size = base + (d < extra)
        part = arts[start : start + size]
        start += size
        name = f"syntec_part{d + 1}.pdf"
        title = f"Convention collective Syntec - extrait {d + 1}/{n_docs}"
        pages, spans = layout([(h, b) for _, h, b in part])
        render(pages, title, out_dir / name)
        for (aid, _, _), span in zip(part, spans, strict=True):
            location[aid] = (name, span)

    relevant: dict[str, list[str]] = defaultdict(list)
    for r in qrels:
        if r["score"] > 0:
            relevant[str(r["query-id"])].append(str(r["corpus-id"]))

    gold, skipped = [], 0
    for q in queries:
        targets = [location[a] for a in relevant.get(str(q["_id"]), []) if a in location]
        files = {name for name, _ in targets}
        if len(files) != 1:  # unlabeled, or answer spread over several PDFs
            skipped += 1
            continue
        pages_hit = sorted(set().union(*(span for _, span in targets)))
        gold.append({
            "question": q["text"],
            "source": files.pop(),
            "pages": pages_hit,
            "article_ids": relevant[str(q["_id"])],
        })  # fmt: skip
    (out_dir / "gold.json").write_text(
        json.dumps(gold, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {"articles": len(arts), "questions": len(gold), "skipped": skipped}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=Path("data/syntec"))
    ap.add_argument("--n-docs", type=int, default=3)
    args = ap.parse_args()

    from datasets import load_dataset

    def load(config: str):
        return load_dataset("mteb/SyntecRetrieval", config, split="test")

    stats = build(load("corpus"), load("queries"), load("qrels"), args.out_dir, args.n_docs)
    print(stats)


if __name__ == "__main__":
    main()
