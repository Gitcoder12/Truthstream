# TruthStream Local Setup Guide

**Accurate instructions to install, run, and test TruthStream locally on the `main` branch.**

> **Current mode:** `main` ships the offline Python MVP backend (deterministic claim extraction,
> in-memory demo evidence retriever, confidence scoring, provenance contract, FastAPI service with a
> built-in browser workbench at `/`, and CLI). A separate React frontend and live external providers
> remain proposed in unmerged PR #2 and are **not** present on `main`.

## Prerequisites

- Python 3.11+
- Git

## Quick Start (2 minutes)

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 2. Install TruthStream with development tools
pip install -e '.[dev]'

# 3. Verify lint and tests
ruff check src tests
pytest -v

# 4. Start the local API + browser workbench
uvicorn truthstream.api:app --reload
```

Leave that terminal running (press `Ctrl+C` to stop).

## Try It Immediately

### 1. Built-in Browser Workbench

Open **http://127.0.0.1:8000** in your browser.

- Click one of the three built-in demo claims (**AI Ban**, **Multilingual Research**, or
  **Unknown Claim**) or enter your own text.
- Inspect the confidence meter, status badge, **provenance summary**
  (`demo_or_incomplete` / `source_backed` / `no_evidence`), explanation, extracted entities, and
  evidence cards.
- Click **Dispute / File Complaint** on any verified claim card (or scroll to **Community Complaints
  & Discussion**) to file a verdict dispute, filter by status, upvote complaints, and post
  `support` / `challenge` / `context` replies with optional `https://` source links.

### 2. Interactive API Docs & Endpoints

- Interactive OpenAPI docs: **http://127.0.0.1:8000/docs**
- Health check: **http://127.0.0.1:8000/health**

```bash
curl http://127.0.0.1:8000/health

curl -X POST http://127.0.0.1:8000/verify \
  -H 'Content-Type: application/json' \
  -d '{"text":"Country X has banned AI systems.","source":"demo"}'
```

#### Community Complaints & Discussion API

Complaints default to an isolated in-memory SQLite database. Set `TRUTHSTREAM_COMPLAINTS_DB` to a
file path (for example `export TRUTHSTREAM_COMPLAINTS_DB=./data/complaints.db`) before starting
`uvicorn` to persist complaints and discussion threads across restarts.

- `POST /complaints` — file a complaint (`claim_text`, `category`, `summary`, optional `reported_verdict`, `source_url` using `https://`, and `author`)
- `GET /complaints` — list complaints newest first with optional `?status=open&category=outdated_source` filters and `comment_count`
- `GET /complaints/{complaint_id}` — fetch a complaint with its full discussion thread
- `POST /complaints/{complaint_id}/comments` — add a `support`, `challenge`, or `context` reply with an optional `https://` source URL
- `POST /complaints/{complaint_id}/upvote` — upvote a complaint to prioritize review
- `PATCH /complaints/{complaint_id}/status` — update status (`open`, `under_review`, `resolved`)

```bash
curl -X POST http://127.0.0.1:8000/complaints \
  -H 'Content-Type: application/json' \
  -d '{
    "claim_text": "Country X has banned AI systems.",
    "reported_verdict": "likely_false",
    "category": "outdated_source",
    "summary": "A newer regulatory bulletin clarified partial restrictions on high-risk models.",
    "source_url": "https://example.org/regulatory-bulletin"
  }'

curl "http://127.0.0.1:8000/complaints?status=open"
```

### 3. CLI Usage

```bash
# Basic verification (pretty JSON by default)
truthstream "Country X has banned AI systems."

# Attach a source label
truthstream --source demo "Recent research on multilingual misinformation is rising."

# Compact single-line JSON for scripting
truthstream --compact "The moon has a new public library."

# Read from stdin
echo "Country X has banned AI systems." | truthstream
```

## Demo Claims & Expected Behavior

Because the default retriever uses a small in-memory demonstration corpus, outputs are heuristic
decision support (`provenance.status = "demo_or_incomplete"` or `"no_evidence"`), **not** live
fact-checking:

| Claim | Expected status | Expected confidence | Provenance status |
|---|---|---|---|
| `"Country X has banned AI systems."` | `likely_false` | `0.0` (0%) | `demo_or_incomplete` |
| `"Recent research on multilingual misinformation is rising."` | `likely_true` | `1.0` (100%) | `demo_or_incomplete` |
| `"The moon has a new public library."` | `insufficient_evidence` | `0.5` (50%) | `no_evidence` |

See [`docs/PROVENANCE.md`](docs/PROVENANCE.md) for the provenance contract required before treating
any evidence as `source_backed`.

## Project Structure

```text
Truthstream/
├── docs/
│   └── PROVENANCE.md        # Evidence provenance contract
├── src/truthstream/
│   ├── __init__.py          # Public package exports (VerificationPipeline, ComplaintStore, ...)
│   ├── api.py               # FastAPI service (/ workbench, /health, /verify, /complaints)
│   ├── cli.py               # `truthstream` CLI entrypoint
│   ├── complaints.py        # Thread-safe SQLite store & models for complaints and discussions
│   ├── evidence.py          # EvidenceRetriever protocol + in-memory demo retriever
│   ├── extraction.py        # Deterministic claim and entity extraction
│   ├── models.py            # Domain dataclasses and validation
│   ├── pipeline.py          # End-to-end verification orchestration
│   ├── provenance.py        # Source-backed provenance assessment & HTTPS URL validation
│   └── scoring.py           # Credibility- and recency-weighted confidence scoring
├── tests/
│   ├── test_api.py          # FastAPI & workbench regression tests
│   ├── test_cli.py          # CLI regression tests
│   ├── test_complaints.py   # ComplaintStore persistence, API, validation, and XSS safety tests
│   ├── test_pipeline.py     # Extraction, retrieval, scoring, and pipeline tests
│   └── test_provenance.py   # Provenance contract tests
├── pyproject.toml           # Package metadata and dev dependencies
├── README.md                # Project overview
└── SETUP.md                 # This file
```

## Troubleshooting

- **Port 8000 already in use:** run `uvicorn truthstream.api:app --reload --port 8001` and open
  `http://127.0.0.1:8001`.
- **Blank text returns HTTP 422 / CLI exit code 2:** `text` must contain non-whitespace characters
  (up to 10,000 characters via `/verify`).
- **Dependency or install issues:** upgrade pip (`pip install --upgrade pip`) and reinstall with
  `pip install -e '.[dev]'`.

