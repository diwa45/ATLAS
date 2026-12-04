# Local Docker mode

Prerequisites: Docker Engine with Compose (Docker Desktop on Windows/macOS), a valid `.env` containing `GEMINI_API_KEY` and `GEMINI_MODEL`, and sufficient disk space for CPU PyTorch and the embedding model. No public hosting is configured.

From the repository root:

```sh
mkdir -p documents # if missing; on PowerShell use New-Item -ItemType Directory -Force documents
# Validate without printing environment secrets.
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

Open `http://127.0.0.1:5173/`. The frontend proxies `/api/` to the backend; only the frontend port is published, on loopback. Stop native Vite first to avoid a port conflict. To inspect backend status, use `docker compose logs --tail=60 backend`; redact private tool inputs and results before sharing logs.

## Documents and data

The managed PDF library in the browser stores PDFs, extracted passages and vectors in SQLite; see [document library](documents.md). Existing legacy `documents/` is mounted read-only. Add PDFs or TXT files on the host, then run `docker compose exec backend python rag.py` to create the Docker index. The first indexing operation downloads the embedding model, and needs Internet access. On Linux ensure the documents are readable by the container user (UID 10001).

The Docker SQLite database and RAG index live in `atlas_data`; Hugging Face models are cached in `atlas_models`. These volumes start separately from the existing native database and index. No existing native database is copied or overwritten. `docker compose down` preserves volumes; `docker compose down -v` deletes Docker data and is not recommended for ordinary shutdown.

## Tests

```sh
docker compose exec backend python -m pytest -q -p no:cacheprovider
```

Frontend lint, automated tests and production build run during image construction. Native execution is a historical development path; the native dependency manifest has not received the same remediation and audit as Docker. Use Docker for V2. Opening host apps is unsupported in Docker and on non-Windows native systems in this iteration. CPU/RAM metrics in Docker describe the runtime view, not the host desktop, and host battery information is unavailable. The container timezone defaults to UTC; optionally set `ATLAS_TZ` in `.env` (for example `America/Toronto`). Browser voice support depends on the browser and OS. Gemini still requires network access and retrieved content may be sent to the Gemini API. This is a local single-user deployment, not a hardened public service. AMD64/ARM64 image builds and real runtime behavior must be validated before claiming cross-platform support.
