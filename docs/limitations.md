# Privacy, security and operational limitations

ATLAS V2 is a local-first, single-user software engineering prototype. The following boundaries are intentional and should be understood before using it with real information.

| Area | Boundary and recommended use |
| --- | --- |
| Deployment | Docker exposes only a loopback frontend; there is no authentication, multi-user isolation or production authorization layer. Do not bind to a public interface or expose through a tunnel. The local origin/header checks are not authentication. |
| Cloud inference | Gemini receives prompts, bounded conversation context and any selected memory/document passages, tool outputs or images needed for a request. Public search queries go to DDGS. Browser speech services may use the network. Do not submit information you cannot share with the relevant provider. |
| Local storage | SQLite stores transcripts, memory, notes, reminder records and managed documents in plaintext. Deletion is not secure erasure and does not remove copies in prior chats or provider systems. Keep private backups; never commit a database or `.env`. |
| Agent actions | Four registered mutation tools require explicit local approval. Approvals are one-use and expire after five minutes. Read-only tools may still disclose data or make network requests. Model prose is not proof that an action ran; verify actual status in the controls and journal. |
| Plan and cancellation | Plan mode permits allowed read-only operations and blocks mutation proposals. It is not a scheduler or autonomous background worker. Cancellation is cooperative and cannot roll back completed work; check history after interrupted requests. Reminders are records, without automatic notification delivery. |
| Prompt injection | Retrieved text and model calls are treated as untrusted. Tool policy is enforced in code, and retrieval/privacy guards and heuristic credential checks reduce some risks. They are not comprehensive data-loss prevention or a guarantee against malicious prompts. |
| Documents | Only import trusted text PDFs. No OCR, malware scanning or sandbox is implemented; complex PDFs can consume resources. Retrieval can miss relevant passages; page references are candidates returned by the search tool, not claim-by-claim verification. |
| Vision and voice | Images are processed by Gemini after local validation; original image bytes are not saved in conversation history. Vision has no tool execution or streaming. Voice and wake-phrase availability depend on browser/OS; commands are submitted manually. |
| System tools | CPU/RAM readings reflect the container runtime view. Host battery data and opening host applications are unsupported in Docker. Native Windows application launching is allowlisted and approval-gated; the native environment is not the validated V2 release path. |
| Provider availability | Network availability, API quota, model availability and provider errors affect results. Model selection is configurable. Free-tier access is not guaranteed and local hosting does not remove API usage costs. |
| Dependencies | Direct dependencies and selected transitives are pinned, but the complete Python graph and Docker base images are not digest-locked. An OpenTelemetry deprecation warning remains. Historical native `requirements.txt` has not received the same remediation/audit as Docker; use Docker for V2. |
| Security evidence | On December 4, 2026, the installed Python and npm package scans reported no known vulnerabilities in the audited packages after remediation. PyTorch CPU was skipped by the primary audit; the separate public-package OSV lookup is not a binary audit. The OS image and application have not received a comprehensive security assessment. |
| Performance evidence | Live benchmarks use a small synthetic suite with repeated scenarios. All five runs are retained in the results. Observed latency and success rates are not general accuracy, performance guarantees or controlled V1/V2 speed comparisons. |

## Safe local operation

- Keep `.env`, real documents, databases, generated indexes and local reports out of Git.
- Do not run `docker compose down -v` unless intentionally deleting persisted data.
- Review every proposed action before approval, and reject unexpected requests.
- Re-run dependency audits when the dependency graph or advisory databases change. Do not apply blanket upgrades or force-fixes without testing.
- Review any screenshot or log before publishing; use only synthetic or otherwise non-confidential inputs.

See [quality and security validation](quality.md), [agent controls](agent-controls.md), [document limits](documents.md) and [streaming behavior](streaming.md) for the implementation and evidence behind these boundaries.
