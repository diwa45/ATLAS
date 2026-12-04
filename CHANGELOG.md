# Changelog

## 2.0.0 — V2 release candidate

Compared with the preserved `v1.0.0` baseline (`a991fbb`). The release tag is created only after final validation and merge approval.

### Added

- Docker Compose runtime with separate frontend/backend services, loopback binding and persistent data/model volumes.
- GitHub Actions builds, frontend lint/tests/compilation, backend tests and HTTP smoke checks.
- Persistent conversation history, search by title, rename/delete and bounded per-thread context.
- Managed multi-PDF library with local indexing, SHA-256 duplicate detection, file/page limits and retrieved-page references.
- Native Gemini text streaming with cancellation, NDJSON protocol, tool status and server-measured first-text-fragment latency.
- Agent controls: individual tool permissions, explicit one-use approvals, Plan mode, activity journal and optional bilingual lexical memory recall.
- Safe Markdown tables, highlighted code, copy controls, LaTeX rendering, dark/light themes and responsive bilingual workspace.
- Live benchmark support for standard chat, streaming and controlled autonomy; coverage and security validation documentation.
- Contributor guidance for AI-assisted development in `AGENTS.md` and `CLAUDE.md`.

### Changed

- Separated provider initialization, tool registration, agent prompts and SQLite persistence into focused modules.
- Separated visual output, speech text and source references; URLs are omitted from normal speech output.
- Organized tests around isolated storage and bundled a synthetic PDF fixture; increased the validated automated inventory from 25 to 250 cases.
- Added configurable IANA timezone for Docker, with UTC as the default.
- Improved rejection/status reporting for blocked tool calls and explicitly requested read-only calculations in Plan mode.
- Updated Docker packaging tools (`pip` 26.3, `setuptools` 84.2.1) and math-rendering dependencies following dependency audits.
- Disabled unused FastAPI native telemetry and pinned OpenTelemetry API 1.46.0 after a compatibility regression; restored the complete backend suite.

### Security and scope

- Enforced approval on the four registered mutation tools and retained host/origin checks, local write guards and retrieval restrictions.
- Added a same-origin Content Security Policy and other browser security headers in Nginx, with inline styles allowed for KaTeX.
- Preserved legacy native execution as a development path, not the audited V2 installation path. The application remains a local single-user prototype with cloud inference, not a public or authenticated service.
- Documented residual risks, the upstream deprecation warning, incomplete dependency locking and audit exclusions in [limitations](docs/limitations.md) and [quality](docs/quality.md).

### Validation during V2 development

250 automated tests passed (235 Python, 15 frontend), 83% combined Python statement/branch coverage. The five full live benchmark runs passed 40/42 scenario executions; the latest result of each suite totals 30/30. Both common runs passed 20/20 combined tool-selection checks. See [quality validation](docs/quality.md) for dates, failure history, latency definitions and reproduction steps. The final release commit will be verified separately.

## 1.0.0 — Initial release

Initial bilingual multimodal assistant: Gemini tool calling, local SQLite memory and notes, reminder records, system utilities, calculator and unit conversions, web search, PDF/TXT RAG, image analysis and browser voice controls. The original version remains accessible through the `v1.0.0` tag.
