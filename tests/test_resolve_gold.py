import importlib.util
from pathlib import Path

import pymupdf
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "resolve_gold.py"
spec = importlib.util.spec_from_file_location("resolve_gold", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

PAGES = [
    "Couverture du document.",
    "Le délai de réponse est d'un mois au maximum pour toute demande.",
    "Les journaux sont conservés un an. Rappel : le délai de réponse est important.",
]


@pytest.fixture
def pdf_dir(tmp_path):
    doc = pymupdf.open()
    for text in PAGES:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(50, 50, 545, 780), text, fontsize=11)
    doc.save(tmp_path / "doc.pdf")
    return tmp_path


def item(anchor):
    return {"question": "Q ?", "source": "doc.pdf", "anchor": anchor}


def test_finds_the_pdf_page_not_the_printed_one(pdf_dir):
    gold, problems = mod.resolve([item("un mois au maximum")], pdf_dir)
    assert gold[0]["pages"] == [2]
    assert problems == []


def test_typographic_apostrophe_and_case_do_not_matter(pdf_dir):
    gold, _ = mod.resolve([item("Le DÉLAI de réponse est d\u2019un mois")], pdf_dir)
    assert gold[0]["pages"] == [2]


def test_multiple_matches_are_reported_but_kept(pdf_dir):
    gold, problems = mod.resolve([item("délai de réponse")], pdf_dir)
    assert gold[0]["pages"] == [2, 3]
    assert problems[0].startswith("MULTIPLE")


def test_missing_anchor_is_reported_and_skipped(pdf_dir):
    gold, problems = mod.resolve([item("phrase absente du document")], pdf_dir)
    assert gold == []
    assert problems[0].startswith("NOT FOUND")


def test_missing_pdf_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        mod.resolve([item("x")], tmp_path)
