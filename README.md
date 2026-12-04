# ATLAS — Personal AI Workspace

[![ATLAS CI](https://github.com/diwa45/ATLAS/actions/workflows/ci.yml/badge.svg)](https://github.com/diwa45/ATLAS/actions/workflows/ci.yml)

**Autonomous Task and Language Assistance System · V2.0.0**

A bilingual, multimodal AI assistant connecting Gemini to local Python tools, persistent memory and semantic PDF retrieval, with controlled and inspectable agent behavior.

![ATLAS V2 workspace](screenshots/dashboard-v2.png)

## Features

- **Document intelligence:** multi-PDF RAG with local embeddings and page references.
- **Controlled autonomy:** 15 tools, individual permissions, action approvals and read-only Plan mode.
- **Persistent context:** searchable conversations, notes, reminder records and optional bilingual memory recall.
- **Real-time interaction:** Gemini streaming, cancellation, timing metrics, Markdown, code highlighting and LaTeX.
- **Multimodal:** image analysis, web search, French/English voice controls and light/dark themes.

| Document retrieval | Action approval |
| :---: | :---: |
| [![RAG](screenshots/rag-v2.png)](screenshots/rag-v2.png) | [![Approval](screenshots/agent-controls-v2.png)](screenshots/agent-controls-v2.png) |

[More screenshots](docs/screenshots.md)

## Architecture
```mermaid
flowchart LR
    B[React workspace] <-->|HTTP / NDJSON| N[Nginx] <--> A[FastAPI] <--> L[Agent and permissions]
    L <--> G[Gemini API - cloud]
    L <--> R[Local RAG and tools] <--> S[(SQLite)]
    A <--> S
    R <--> W[Web search]
```
**Stack:** Python 3.12, FastAPI, React, TypeScript, Gemini API, Sentence Transformers, CPU PyTorch, SQLite, Docker Compose and GitHub Actions. [Architecture details](docs/architecture.md)

## Run locally

Requires Git, Docker Compose, internet access and a [Gemini API key](https://aistudio.google.com/).

```powershell
git clone https://github.com/diwa45/ATLAS.git
cd ATLAS
Copy-Item .env.example .env
New-Item -ItemType Directory -Force documents
```
Set `GEMINI_API_KEY` and `GEMINI_MODEL` in `.env`; optionally set `ATLAS_TZ`. Never overwrite an existing `.env` or commit credentials. See the [Docker guide](docs/docker.md) for Linux/macOS setup.
Run `docker compose up -d --build` and open http://127.0.0.1:5173/. Stop with `docker compose down` (without `-v`).

## Engineering validation

- **250 automated tests passed** (235 backend + 15 frontend); **83%** combined Python statement/branch coverage.
- **30/30** latest scenario executions across three benchmark suites; **40/42 (95.24%)** across all five live runs, including earlier failures.
- **20/20** tool-selection checks; **1.740 s** median server-side TTFT (10 text cases in the common streaming suite).

Recorded Dec. 4, 2026 on V2 development builds; synthetic scenarios, not general accuracy or browser latency. Live runs preceded final dependency/telemetry fixes. [Results and reproduction](docs/quality.md). Run backend tests: `docker compose exec backend python -m pytest -q`.

## Privacy and documentation

Local single-user prototype with cloud inference: prompts, relevant context, PDF excerpts and images may be sent to Gemini. Keep the loopback binding; no automatic reminder notifications or host app launching in Docker. See [limitations](docs/limitations.md), [agent controls](docs/agent-controls.md), [Docker](docs/docker.md) and [changelog](CHANGELOG.md).
