# DocOps AI

**Ask questions about your documents in plain language and get answers backed by citations** (document name and page number).

DocOps AI is an end-to-end RAG project (retrieval-augmented generation), built step by step with engineering practices from the start: tests, linting, reproducible setup, and measured decisions.

> **Work in progress.** The document-processing half of the pipeline (reading PDFs, cleaning them, splitting them into chunks) and the embedding step (with a measured model comparison) are built and tested. Vector search, answer generation, full evaluation and deployment come next. Every step is logged in [docs/devlog.md](docs/devlog.md).

## The problem

Language models write fluent answers, but they can invent facts and they know nothing about your private documents. **RAG** fixes both: first *find* the passages of your documents that are relevant to a question, then let the model answer using only those passages, and show where the answer came from.

Doing this well is mostly an engineering problem: PDFs are messy, search quality has to be measured rather than assumed, and the whole thing has to be reproducible. That is what this project focuses on.

## What it will do

*Illustrative example of the target behaviour (not implemented yet):*

```
Question:  Which MPI call starts a send without waiting for it to finish?
Answer:    MPI_Isend starts the send and returns immediately; completion is
           checked later with MPI_Wait or MPI_Waitall.
Sources:   lab_report.pdf, page 6
```

## How it works

| Stage | What it does | Status |
|---|---|---|
| 1. Parse | Read each PDF page by page: text, page number, metadata | Done |
| 2. Clean | Fix defects found in real PDFs (see below) | Done |
| 3. Chunk | Cut pages into overlapping passages of controlled size | Done |
| 4. Embed | Turn each passage into a vector that captures its meaning | Done |
| 5. Index and search | Store vectors in Qdrant, retrieve the closest passages to a question | Planned |
| 6. Answer | Give the passages to an LLM, require a cited answer | Planned |
| 7. Evaluate | Score retrieval and answers on a 100-question benchmark | Planned |
| 8. Ship | API, Docker, CI/CD, experiment tracking, monitoring | Planned |

## What is built so far

- **PDF ingestion.** One validated record per page, with page number, source file and a stable document ID (a hash of the file), so re-processing the same file never creates duplicates. Missing, corrupt and password-protected files raise one clear error, each covered by a test.
- **Cleaning of real-world defects**, found by running the code on real French PDFs (course material, lab reports, administrative documents) rather than clean samples:
  - invisible characters and typographic ligatures (`ﬁ` stored as one character), which break search;
  - words split by hyphens at line ends (`structu-` / `relles`);
  - repeated headers, footers and page numbers, removed at document level and kept in metadata rather than discarded;
  - source-code line numbers, which made 42-57% of a lab report's chunks mostly bare numbers. After the fix: 7-14%.
- **Page-aware chunking.** Configurable size and overlap; a chunk never crosses a page break, so every citation points to one exact page. Each chunk keeps its character offsets in the page text.
- **A measured default.** A small script compares chunk sizes and overlaps on real documents. Overlap removed tiny leftover fragments (smallest chunk went from 8 to 85 characters) at almost no cost, so the default is 800 characters with 100 overlap, to be re-checked on retrieval quality later.
- **Embeddings.** One `Embedder` interface over multilingual sentence-transformers models. Vectors are normalized (dot product equals cosine similarity) and the query/passage prefixes that E5 models require are applied automatically. Tests use a fake encoder, so they run without downloading any model.
- **A measured embedding comparison.** Retrieval is scored on the public French [Syntec](https://huggingface.co/datasets/mteb/SyntecRetrieval) benchmark (100 questions, 90 articles). The dataset has no pages, so a script lays the articles out as three real PDFs and records the page(s) of each answer. Those PDFs then go through the same ingestion, cleaning and chunking pipeline as any document (177 chunks).

  | Model | Dim | hit@1 | hit@5 | MRR | Embed time (177 chunks) |
  |---|---|---|---|---|---|
  | bge-m3 | 1024 | 0.84 | 0.96 | 0.89 | 7.4 s |
  | e5-base | 768 | 0.80 | 0.92 | 0.85 | 2.2 s |
  | e5-small | 384 | 0.61 | 0.93 | 0.74 | 0.8 s |
  | MiniLM | 384 | 0.53 | 0.88 | 0.67 | 0.4 s |

  `bge-m3` and `e5-base` lead, and their gap is within noise on 100 questions. `e5-small` finds the right page as often in the top 5 but ranks it lower. MiniLM reads only 128 tokens, so it truncates chunks, and is last on every metric. Limits: legal text, lenient page-level scoring (a page holds several articles), one chunking setup. Confirmed on two real French PDFs (255 chunks, 31 questions): bge-m3 0.84, e5-base 0.81, e5-small 0.71, MiniLM 0.55 hit@1, the same ranking. Default model: e5-base, equal to bge-m3 within noise, about 3× faster.
- **Engineering base.** Reproducible environment (`uv` and a lockfile), automated tests (`pytest`), linting and formatting (`ruff`), pre-commit hooks, and work done through pull requests.

## Skills demonstrated

| Skill | Evidence in this repo | Status |
|---|---|---|
| Document processing and data cleaning | Ingestion, cleaning, layout handling | Built |
| Software engineering practices | Tests, linting, pre-commit, pull requests, reproducible setup | Built |
| Evidence-based decisions | Chunking stats script, embedding comparison tables in the devlog | Built |
| RAG: embeddings, vector search, cited answers | Multilingual embeddings built and compared; Qdrant and LLM generation planned | In progress |
| Evaluation | Retrieval scoring (hit@k, MRR) on a public benchmark; own 100-question benchmark planned | In progress |
| MLOps | Docker, GitHub Actions CI, MLflow experiment tracking | Planned |
| Agentic AI and safety | Structured outputs, tool calling, guardrails, prompt-injection tests | Planned |

## Roadmap

- [x] Project skeleton, tooling, first push
- [x] PDF ingestion: text, page number, metadata
- [x] Text cleaning and chunking, compared on real documents
- [x] Embeddings (multilingual model comparison)
- [ ] Qdrant setup and retrieval
- [ ] First end-to-end question returning relevant chunks (MVP)
- [ ] LLM generation with citations
- [ ] Retrieval experiments: chunk size, overlap, embedding model, top-k, reranking
- [ ] 100-question evaluation benchmark and first formal evaluation
- [ ] Service layer: FastAPI, PostgreSQL, Docker, structured logging, error handling
- [ ] MLOps: MLflow experiment tracking, GitHub Actions CI, versioned Docker image
- [ ] Security and monitoring: prompt-injection and data-leakage tests, structured outputs and guardrails
- [ ] Cloud deployment (AWS); Kubernetes only if everything else is solid

## Try it

```bash
git clone git@github.com:aissameddine/docops-ai.git
cd docops-ai
uv sync
make test
```

```python
from docops_ai.chunking import ChunkingConfig, chunk_pages
from docops_ai.embeddings import PRESETS, Embedder
from docops_ai.ingestion import ingest_pdf

pages = ingest_pdf("data/raw/report.pdf")  # your own PDF (data/raw is git-ignored)
chunks = chunk_pages(pages, ChunkingConfig(chunk_size=800, overlap=100))
print(len(pages), "pages ->", len(chunks), "chunks")

embedder = Embedder(PRESETS["e5-base"])  # downloads the model on first use
vectors = embedder.embed_passages([c.text for c in chunks])
query = embedder.embed_query("Which MPI call starts a send without waiting?")
best = (vectors @ query).argmax()
print(chunks[best].source, "page", chunks[best].page_number)
```

Reproduce the model comparison (downloads the Syntec dataset and several models, a few GB in total):

```bash
uv run python scripts/build_syntec_pdfs.py
uv run python scripts/compare_embeddings.py --pdf-dir data/syntec \
    --gold data/syntec/gold.json --models e5-small e5-base minilm bge-m3
```

The Syntec license is listed as unknown, so the generated files stay out of git (`data/syntec/` is ignored).

<details>
<summary><b>Glossary for non-specialists</b></summary>

- **RAG (retrieval-augmented generation):** search your documents first, then let an AI model answer using only what was found.
- **Chunk:** a short passage of a document (here around 800 characters), the unit that gets searched.
- **Embedding:** a list of numbers representing the meaning of a text, so that similar texts end up close together.
- **Vector database (Qdrant):** a database that finds the closest embeddings to a question quickly.
- **Evaluation benchmark:** a fixed set of questions with known answers, used to measure whether a change really improves the system.
- **hit@k:** the share of questions for which a correct page appears among the top k results (hit@1: first result, hit@5: top five).
- **MRR (mean reciprocal rank):** the average of 1/rank of the first correct result, so finding the answer first scores 1, second scores 0.5, and so on.
- **MLOps:** the practices that make an ML system reproducible, tested and deployable.

</details>

## Tech stack

Python 3.12 · PyMuPDF · Pydantic · sentence-transformers · pytest · ruff · uv
Planned: Qdrant · FastAPI · PostgreSQL · MLflow · Docker · GitHub Actions · AWS

## Author

Aissam Eddine Boukhelkhal, Master 2 Data Science, looking for an AI / ML engineering internship starting early 2027.
[LinkedIn](https://www.linkedin.com/in/aissam-eddine-boukhelkhal-769162192) · aissam-eddine.boukhelkhal@etu.univ-lyon1.fr