# ATLAS workspace — V2

The bilingual React workspace supports persistent conversations, managed PDF imports, memory and permissions, Markdown/GFM and LaTeX, native text streaming and a separate image-analysis workflow. The interface uses the local `/api` reverse proxy; Gemini inference runs in the cloud. See [conversation storage](conversations.md), [document library](documents.md), [agent controls](agent-controls.md), and [streaming](streaming.md) for details.

## Install and validate

The recommended runtime is [Docker Compose](docker.md). From `frontend/` for native frontend development, use `npm ci`, `npm run lint`, `npm test`, and `npm run build` (or `npm.cmd` in PowerShell). The frontend Docker build runs lint, tests and compilation. The phase 14 validation included 15 frontend tests.

To rebuild the frontend while the backend is healthy, from the repository root:

```sh
docker compose up -d --no-deps --build frontend
```

The backend and persistent volumes are unchanged. Open `http://127.0.0.1:5173/`.

## Interaction and rendering

- The sidebar provides conversation history, PDF imports and agent controls. Saved conversations can be reopened, renamed or deleted; a new conversation does not delete earlier saved threads.
- Enter sends a message; Shift+Enter inserts a newline. The composer supports Plan mode, image upload and browser speech controls. The wake phrase is optional while recognition is active; submission remains manual.
- The Markdown renderer loads on demand. It supports tables, highlighted code, copy controls and local KaTeX math. Raw HTML and automatic remote image loading are disabled; explicit links are restricted to HTTP(S) without embedded credentials. Model links are not independently verified citations.
- Speech uses the server's separate `speech_text` rather than reading source URLs aloud. Speech support depends on the browser and OS. Text streaming displays partial plain text and renders Markdown after completion; image analysis is non-streaming.
- Theme selection persists in browser local storage. Saved chats, documents and agent settings are stored in SQLite, not browser local storage. The right inspector reports tool activity and timing where available.

## Manual checks

Check both themes and languages, narrow layouts, keyboard input, code copying, math rendering, voice, a synthetic PDF with page references, a synthetic image, history reopening, cancellation and action approval. Keep screenshots and examples free of personal conversation titles, document names, memory values and credentials.

The local Nginx runtime applies security headers; the Vite development server does not use those headers. See [quality and security validation](quality.md) for measured results and limitations. The frontend is not an authentication boundary.
