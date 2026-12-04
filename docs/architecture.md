# ATLAS V2 architecture

ATLAS separates the browser workspace, HTTP transport, model orchestration, policy enforcement and persistence. The validated deployment is a local Docker Compose application with cloud inference, not a hosted service.

## Runtime and trust boundaries

```mermaid
flowchart TB
    U[User / browser - React and Web Speech APIs]
    subgraph LOCAL[Local Docker Compose runtime]
        N[Nginx - frontend port 5173 on loopback]
        A[FastAPI - request validation and shared agent lock]
        F[Response formatting - text, speech, sources]
        C[Conversation and document endpoints]
        O[Sync or streamed agent loop]
        P[Permission and retrieval gate]
        Q[Pending approvals in process memory]
        T[Registered local tools]
        R[PDF extraction and multilingual E5 retrieval]
        V[Pillow image validation - no executable tools]
        D[(SQLite - atlas_data)]
        I[(Legacy JSON index - atlas_data)]
        M[(Embedding model cache - atlas_models)]
        H[Read-only host documents]
        N <--> A
        A --> O
        O <--> P
        P -->|Permitted read-only calls| T
        P -->|Mutation proposal only| Q
        A -->|Explicit approval and recheck| Q
        Q -->|Approved once| T
        T <--> D
        T <--> R
        R <--> D
        R <--> I
        R --> M
        H --> R
        A <--> C
        C <--> D
        C --> R
        A --> V
        O --> F
        V --> F
        F --> A
        A -->|Completed saved exchanges| D
    end
    subgraph EXTERNAL[External services]
        G[Gemini cloud inference]
        W[DDGS public search]
        HF[Model download service]
    end
    U <-->|HTTP / NDJSON| N
    O <-->|Model requests / tool calls and results| G
    V <-->|Image and question / text answer| G
    T <-->|Public query / snippets| W
    HF -->|Initial model download| M
```

Nginx serves the built React application and proxies `/api/` to the internal backend on port 8000. The only host port published by Compose is `127.0.0.1:5173`. The browser does not receive the Gemini API key. Browser speech recognition may use OS/browser vendor services; it is not guaranteed offline.

## Module map

| Component | Responsibility |
| --- | --- |
| `frontend/src/App.tsx` | Workspace, history, image upload, settings and session metrics |
| `frontend/src/chatStream.ts`, `useAtlasVoice.ts`, `MarkdownMessage.tsx` | NDJSON parsing, browser speech, final Markdown/KaTeX rendering |
| `frontend/src/AgentControls.tsx`, `DocumentLibrary.tsx` | Explicit user approvals, memory, permissions and PDF imports |
| `api.py` | Request schemas, host/origin checks, shared lock, HTTP endpoints and response persistence |
| `main.py`, `stream_agent.py`, `stream_transport.py` | Bounded synchronous/streaming Gemini orchestration, cancellation and NDJSON events |
| `agent_prompts.py`, `agent_tools.py`, `gemini_provider.py` | Agent instructions, tool schemas/registry and lazy provider client |
| `agent_control.py` | Policy enforcement, optional lexical memory recall, pending proposals and activity journal |
| `rag.py`, `document_store.py` | Local extraction, embedding, retrieval and managed PDF persistence |
| `database.py`, `conversations.py`, `memory.py`, `productivity.py` | SQLite connections, transcripts, notes, memory and reminder records |
| `tools.py`, `web_search.py`, `vision.py`, `response_format.py` | System utilities, public search, image validation and response/speech formatting |

## Text request lifecycle

1. The browser submits text to `/api/chat/stream` (or an API client uses `/chat`). FastAPI validates the request and retrieves bounded conversation context.
2. Optional memory recall adds up to five lexically relevant records. The agent sends the request and permitted context to Gemini through the backend SDK.
3. A completed tool-request round passes through the server-side dispatch gate. Read-only tools may execute when allowed; state-changing calls can only create pending proposals. Retrieval restrictions and the tool-attempt limit apply.
4. Gemini receives tool results and produces text. The streaming route emits NDJSON fragments, resets provisional text when required, and finalizes a structured response. The final answer is formatted for Markdown, separate speech and source references.
5. Successful completed exchanges are saved when requested by the workspace. The browser validates the final event, renders the answer and shows available timing metrics.

`/vision` is a separate non-streaming request path. It validates and resizes the image before calling Gemini without the agent tool registry. History stores only the image basename, question and answer, not the original image bytes.

## Approval lifecycle

Four registered operations (`save_memory`, `create_note`, `create_reminder`, `open_application`) require explicit approval. Pending proposals expire after five minutes, are single-use and are rechecked against current permissions. Plan mode blocks mutation proposals. The browser control panel displays the exact validated arguments; approval is a separate API request, not an instruction embedded in conversation text. The activity journal records names, timestamps and statuses. This is a local policy boundary, not user authentication.

## Storage and retrieval

The `atlas_data` volume contains SQLite state and the legacy JSON vector index. Managed PDFs, their extracted passages, metadata and embeddings are stored in SQLite. Legacy host documents are mounted read-only. The multilingual E5-small embedding model runs on CPU and produces 384-dimensional vectors; local cosine-similarity ranking supplies candidate passages and page references. The `atlas_models` volume caches model files. Imports and embedding generation do not require Gemini inference, but selected passages sent for answering do. The source panel shows retrieval candidates, not independently verified citations for every statement.

See [streaming](streaming.md), [agent controls](agent-controls.md), [documents](documents.md), [Docker](docker.md) and [limitations](limitations.md) for operational details.
