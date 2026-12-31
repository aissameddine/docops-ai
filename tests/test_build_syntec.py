import importlib.util
import json
import re
from pathlib import Path

import pymupdf

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_syntec_pdfs.py"
spec = importlib.util.spec_from_file_location("build_syntec_pdfs", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def fake_data(n=14):
    corpus = [
        {
            "_id": f"a{i}",
            "title": f"Article {i}",
            "text": (f"Clause numéro {i} : l’employeur verse « une prime » de {i} euros. " * 40)
            + "Œuvre terminée.",
        }
        for i in range(n)
    ]
    queries = [{"_id": f"q{i}", "text": f"Question sur la clause {i} ?"} for i in (0, 5, 13)]
    qrels = [{"query-id": f"q{i}", "corpus-id": f"a{i}", "score": 1} for i in (0, 5, 13)]
    return corpus, queries, qrels


def norm(s):
    return re.sub(r"\s+", " ", s)


def test_gold_pages_really_contain_the_article(tmp_path):
    corpus, queries, qrels = fake_data()
    stats = mod.build(corpus, queries, qrels, tmp_path, n_docs=2)
    assert stats == {"articles": 14, "questions": 3, "skipped": 0}

    gold = json.loads((tmp_path / "gold.json").read_text(encoding="utf-8"))
    for item in gold:
        number = re.search(r"\d+", item["question"]).group()
        needle = f"Clause numero {number}".replace("numero", "numéro")
        doc = pymupdf.open(tmp_path / item["source"])
        text = " ".join(norm(doc[p - 1].get_text()) for p in item["pages"])
        assert needle in text


def test_articles_are_split_across_documents(tmp_path):
    corpus, queries, qrels = fake_data()
    mod.build(corpus, queries, qrels, tmp_path, n_docs=2)
    assert sorted(p.name for p in tmp_path.glob("*.pdf")) == [
        "syntec_part1.pdf",
        "syntec_part2.pdf",
    ]


def test_to_latin1_maps_typographic_characters():
    assert mod.to_latin1("l’œuvre « ok » – fin") == "l'oeuvre « ok » - fin"
    assert mod.to_latin1("日本") == "??"
