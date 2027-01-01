"""Turn a questions file with text anchors into a page-level gold file.

Each question has an `anchor`: a short exact phrase from the passage that answers it.
We search every page of your local PDF copy for that phrase and record the PDF page
number(s). Printed page numbers often differ from PDF page indices (cover pages, double-page
spreads), so resolving against the real file keeps the labels correct.

    uv run python scripts/resolve_gold.py
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

import pymupdf


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("\u00ad", "")
    for src, dst in (("\u2019", "'"), ("\u2018", "'"), ("\u201c", '"'), ("\u201d", '"')):
        text = text.replace(src, dst)
    return re.sub(r"\s+", " ", text.lower()).strip()


def page_texts(pdf_path: Path) -> list[tuple[str, str]]:
    """Per page: normalized text, and the same text with line-end hyphens joined."""
    with pymupdf.open(pdf_path) as doc:
        return [
            (normalize(page.get_text()), normalize(page.get_text().replace("-\n", "")))
            for page in doc
        ]


def resolve(items: list[dict], pdf_dir: Path) -> tuple[list[dict], list[str]]:
    cache: dict[str, list[tuple[str, str]]] = {}
    gold, problems = [], []
    for n, item in enumerate(items, 1):
        source = item["source"]
        if source not in cache:
            path = pdf_dir / source
            if not path.exists():
                raise FileNotFoundError(f"{path} not found (question {n})")
            cache[source] = page_texts(path)
        needle = normalize(item["anchor"])
        pages = [i for i, (a, b) in enumerate(cache[source], 1) if needle in a or needle in b]
        if not pages:
            problems.append(f"NOT FOUND  q{n}: {item['anchor']!r} in {source}")
            continue
        if len(pages) > 1:
            problems.append(f"MULTIPLE   q{n}: {item['anchor']!r} on pages {pages}")
        gold.append(
            {
                "question": item["question"],
                "source": source,
                "pages": pages,
                "anchor": item["anchor"],
            }
        )
    return gold, problems


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", type=Path, default=Path("data/real/questions.json"))
    ap.add_argument("--pdf-dir", type=Path, default=Path("data/real"))
    ap.add_argument("--out", type=Path, default=Path("data/real/gold.json"))
    args = ap.parse_args()

    items = json.loads(args.questions.read_text(encoding="utf-8"))
    gold, problems = resolve(items, args.pdf_dir)
    args.out.write_text(json.dumps(gold, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(gold)}/{len(items)} questions resolved -> {args.out}")
    for line in problems:
        print(line)
    if any(p.startswith("NOT FOUND") for p in problems):
        sys.exit(1)


if __name__ == "__main__":
    main()
