# A.T.L.A.S. — Autonomous Task and Language Assistance System

ATLAS is a bilingual, multimodal AI assistant built as a personal software engineering project. It combines a Gemini language model with a Python agent execution loop, local tools, persistent memory, semantic document retrieval, web search, image understanding, and a React interface.

The project explores how a language model can select and invoke structured tools, retrieve relevant evidence, and interact with a local application through a REST API. ATLAS is a Windows-first, single-user prototype, not a production security system.

## Results at a glance

| Metric | Observed result |
| --- | ---: |
| Registered agent tools | 15 |
| REST API endpoints | 5 |
| Automated test suite | 25/25 passed (17.83 s) |
| Live benchmark attempts | 24 (12 scenarios, two runs) |
| Overall task success across both runs | 21/24 (87.5%) |
| Overall tool selection success | 19/20 (95%) |
| Second benchmark task success | 12/12 (100%) |
| Second benchmark mean / median latency | 1.610 s / 1.188 s |
| Embedding dimensions | 384 |

These are observed results on a small test suite, not guarantees of general accuracy or reliability.

## Key features

- **Agentic tool calling:** Gemini selects structured Python tools; the application executes registered functions and returns their results to the model.
- **Bilingual conversation:** English and French text interaction, browser-based speech recognition and text-to-speech.
- **Voice activation:** Optional “Hey ATLAS” recognition while the microphone mode is active. Commands are submitted manually.
- **Local automation:** System time, CPU and RAM usage, battery status, and allowlisted Windows application launches.
- **Persistent memory:** SQLite-backed key/value memory, notes and scheduled reminder records.
- **Productivity:** Restricted arithmetic evaluation and unit conversions.
- **Retrieval-augmented generation (RAG):** Local PDF/TXT indexing with multilingual E5 embeddings and source/page attribution.
- **Web search:** Retrieval of public search-result snippets and URLs through DDGS.
- **Computer vision:** Manual image upload, validation and multimodal analysis with Gemini.
- **Quality assurance:** Automated tests and a live benchmark harness with latency, answer and tool-call checks.

## Architecture

```mermaid
flowchart TD
    UI[React + TypeScript interface] -->|Local REST API| API[FastAPI]
    VOICE[Browser speech APIs] <--> UI
    API -->|POST /chat| AGENT[Python agent execution loop]
    AGENT <-->|Structured function calls and results| LLM[Gemini API]
    AGENT --> TOOLS[Registered Python tools]
    TOOLS --> SYS[Windows system utilities]
    TOOLS --> DB[(SQLite memory and reminders)]
    TOOLS --> RAG[Local semantic retrieval]
    RAG --> IDX[(JSON vector index)]
    TOOLS --> WEB[DDGS web search]
    API -->|POST /vision| IMG[Pillow image validation]
    IMG -->|Image and question| LLM
```

The frontend sends text or image requests through the Vite development proxy. FastAPI handles request validation and serializes agent calls with a lock. The agent uses a bounded, manually managed function-calling loop. Image analysis uses a separate route without access to the agent's executable tools.

## Technology stack

| Layer | Technologies |
| --- | --- |
| Frontend | React, TypeScript, Vite, CSS, Web Speech API |
| Backend | Python 3.12, FastAPI, Uvicorn, Pydantic |
| AI | Google Gen AI SDK, Gemini, structured function calling |
| RAG | Sentence Transformers, multilingual E5-small, CPU PyTorch, NumPy, pypdf |
| Persistence | SQLite, JSON vector index |
| Vision | Pillow, Gemini multimodal input |
| Web retrieval | DDGS |
| Testing | pytest, HTTPX, FastAPI TestClient |

## Agent tools

| Category | Registered tools |
| --- | --- |
| System utilities | `get_datetime`, `get_cpu_usage`, `get_memory_usage`, `get_battery_status`, `open_application` |
| Memory and notes | `save_memory`, `recall_memory`, `create_note`, `list_notes` |
| Productivity | `calculate`, `convert_units`, `create_reminder`, `list_reminders` |
| Retrieval | `search_documents`, `search_web` |

There are 15 registered callable tools. Computer vision is provided separately through its own API endpoint.

## Document retrieval (RAG)

1. Extract text from local PDF pages and TXT files.
2. Split text into overlapping chunks of up to 120 words with a 30-word overlap.
3. Encode passages with `intfloat/multilingual-e5-small` into normalized, 384-dimensional vectors.
4. Store vectors and source metadata in a local JSON index.
5. Embed the query, rank passages by cosine similarity (dot product of normalized vectors), and retrieve up to four chunks.
6. Supply retrieved evidence to Gemini for a grounded response with file/page citations where applicable.

The embedding computation and index remain local. Retrieved passages used to generate an answer are sent to Gemini. Similarity scores are retrieval scores, not calibrated confidence estimates.

## Computer vision

The `/vision` endpoint accepts PNG, JPEG and WebP images up to 8 MiB. Pillow validates the input, rejects excessive resolution, corrects orientation, and converts the image to RGB JPEG with a maximum dimension of 2,048 pixels before sending it to Gemini alongside the question. Vision does not execute Windows actions or call the agent's other tools.

## REST API

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/` | Application metadata |
| GET | `/health` | Backend status and available tool count |
| GET | `/tools` | Registered tool names |
| POST | `/chat` | Text interaction and tool execution (`message` JSON field) |
| POST | `/vision` | Image analysis (`message` and `image` multipart fields) |

Interactive API documentation is available at `http://127.0.0.1:8000/docs` while the backend is running.

## Installation and usage

### Prerequisites

- Windows 11 (development environment)
- Python 3.12 (tested with 3.12.10)
- Node.js and npm, Git
- A Gemini API key with access to a compatible tool-calling and multimodal model
- Internet access for dependency/model downloads and live cloud requests

Clone this repository using its GitHub Code menu, open PowerShell in the project root, and run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu "torch==2.15.0+cpu"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
Copy-Item .env.example .env
```

The pinned dependencies reflect the original Windows development environment. The CPU-specific PyTorch wheel is installed first from its dedicated index. A clean installation on another machine has not yet been verified.

Open `.env` locally and replace the placeholder with your own Gemini API key. Set `GEMINI_MODEL` to a model available to that key that supports both function calling and image input. Never commit the populated `.env` file.

Install frontend dependencies:

```powershell
cd frontend
npm.cmd install
cd ..
```

Start the backend in one terminal:

```powershell
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Start the frontend in a second terminal:

```powershell
cd frontend
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open `http://127.0.0.1:5173/` in a browser. Speech support depends on browser capabilities and permissions.

### Index documents

Create the `documents/` directory if it is not already present, add only non-sensitive test PDFs or TXT files, then run from the project root:

```powershell
New-Item -ItemType Directory -Path documents -Force
.\.venv\Scripts\python.exe rag.py
```

The first indexing run may download the embedding model. Rebuild the index when documents change. Ask ATLAS a question about an indexed document and request its source.

### Example prompts

- “Calculate 17 * 23 using your calculator.”
- “Quelle est l'utilisation actuelle de ma mémoire RAM ?”
- “Convert 2 km into meters.”
- “According to my indexed documents, what is the experimental identification code?”
- “Find the official Python documentation and cite the URL.”
- Attach a non-sensitive screenshot and ask ATLAS to explain the visible error.

## Automated tests

Run the local test suite from the project root (Uvicorn does not need to be running):

```powershell
.\.venv\Scripts\python.exe -m pytest test_atlas.py -v
```

The observed run completed with **25 passed in 17.83 seconds**. The suite checks API contracts, input validation, arithmetic, conversions, image processing, vision endpoints, and document chunking/index behavior. Cloud calls in API contract tests are mocked; the test suite does not establish live-model accuracy or comprehensive security coverage.

## Live performance benchmarks

```powershell
.\.venv\Scripts\python.exe benchmark_atlas.py
# Optional: repeat each scenario twice in one execution
.\.venv\Scripts\python.exe benchmark_atlas.py --repeats 2
```

The harness requires `documents/atlas_test.pdf`, a one-page fictional fixture. To recreate it, put the following text on one page and export it as a text-based PDF with that exact filename:

> ATLAS — Internal Test Documentation. System specifications: The ATLAS prototype has been assigned the experimental identification code ORION-7842. The fictional development team consists of 12 engineers. The official testing laboratory is located in room B-407. Security procedures: All experimental system access requests must be approved by two administrators. The maximum authorized session duration is 45 minutes. The emergency recovery protocol is named BLUE PHOENIX. Project information: The fictional project budget is $87,500 CAD. The prototype's official demonstration date is December 15, 2026.

Do not add a project director's name: one scenario explicitly tests how the agent handles missing information. All fixture details are synthetic and unrelated to any real organization.

The benchmark uses real Gemini calls through an in-process FastAPI TestClient, clears chat history between cases, generates synthetic images, and builds an isolated RAG index before timing. It checks expected answers, citations, HTTP status, and actual tool selection. Mutating tools are disabled in the benchmark. Reports are written to `benchmark_results_*.json` locally. Live runs consume API quota.

### Observed results

| Metric | Run 1 | Run 2 | Both runs |
| --- | ---: | ---: | ---: |
| Task success | 9/12 (75%) | 12/12 (100%) | 21/24 (87.5%) |
| Tool selection | 9/10 (90%) | 10/10 (100%) | 19/20 (95%) |
| Mean latency, all attempts | 1.875 s | 1.610 s | — |
| Median latency, all attempts | 1.259 s | 1.188 s | — |
| HTTP 502 errors | 3 | 0 | 3 |

| Category | Run 1 | Run 2 | Run 2 mean latency |
| --- | ---: | ---: | ---: |
| Calculations and conversions | 4/4 | 4/4 | 1.163 s |
| RAG | 3/4 | 4/4 | 1.294 s |
| Vision | 2/2 | 2/2 | 0.767 s |
| Web search | 0/2 | 2/2 | 3.978 s |

The first run had three HTTP 502 failures; the second run succeeded on every case. The underlying cause of the earlier failures was not established. Both runs are included to avoid selecting only the best outcome. Timings include the backend and live cloud requests, but exclude frontend rendering and initial RAG index construction. The same 12 scenarios were repeated, so the 24 attempts do not represent 24 distinct tasks. The small corpus, synthetic images, explicit tool requests in several prompts, and changing cloud/network conditions limit generalization.

## Security and privacy

- API keys are stored in environment variables; secrets, local databases, document files and generated indexes are excluded from Git.
- Localhost binding, trusted-host checks and origin checks limit the intended access surface. These checks are not authentication.
- Windows application launches use an allowlist; calculations use a restricted expression evaluator.
- Retrieved text is treated as untrusted data, with restrictions on additional tool calls after retrieval. These measures are not a comprehensive prompt-injection defense.
- Uploaded images are validated and analyzed through an isolated vision route.
- User questions, retrieved excerpts and uploaded images may be sent to Gemini. Search queries may be sent to external search providers. Use public or synthetic data only, especially with free-tier services.

## Limitations and future improvements

ATLAS is a local, single-user prototype. It is not designed for public deployment or confidential operational data. Current limitations include cloud API availability and quota, manual document indexing, no OCR for scanned PDFs, no continuous screen monitoring, browser-dependent voice support, and reminders that store due times without automatic notifications. Future work includes larger evaluation datasets, persistent conversation management, automated reminder notifications, stronger tool authorization and prompt-injection defenses, and cross-platform support.

## Screenshots and Demonstrations

### Main Dashboard
![ATLAS Dashboard](screenshots/dashboard.png)

### Retrieval-Augmented Generation (RAG)
![RAG Demonstration](screenshots/rag-demo.png)

### Computer Vision
![Computer Vision Demonstration](screenshots/vision-demo.png)

### Real-Time Web Search
![Web Search Demonstration](screenshots/web-search-demo.png)

### Automated Testing
![25 Automated Tests Passed](screenshots/tests.png)