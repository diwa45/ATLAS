# Streaming text chat (phase 12)

## Behavior

The React text composer calls `POST /chat/stream`, which uses Gemini's `generate_content_stream` rather than generating the full answer and replaying it. Text appears incrementally as plain text, then the existing safe Markdown renderer, source panel, copy control and speech formatting are used for the completed response. Voice reads the final answer only. `/chat` (JSON), CLI, `/vision` (non-streamed image analysis), document endpoints and previous transcripts remain compatible. No new dependencies, volumes or database tables are needed.

The stop button aborts the browser fetch; the backend cooperatively stops on disconnect. Partial text is discarded and the original draft is restored. There is no guarantee that a running SDK request or local tool stops immediately: the worker checks cancellation between chunks, before and after tools, and before saving. Already executed tools are not undone. A disconnect racing with a completed SQLite transaction may leave a saved exchange even if the final event was not received. Refresh the history and reopen the thread before retrying. A single bounded streaming worker slot remains occupied until the real worker exits; the shared agent lock still serializes tools, document changes and generation. Do not repeatedly retry a busy or unconfirmed operation.

## Transport and protocol

`POST /chat/stream` accepts the same JSON request as `/chat`. It validates the origin, message and conversation ID, then streams `application/x-ndjson` (one UTF-8 JSON object per newline). The nginx streaming route disables proxy buffering, caching and gzip; normal API routes are unchanged. The server emits a heartbeat during silent periods and never includes raw tool arguments, tool results, provider exceptions or model thought content in the status events. Events:

- `working`: waiting for a model round; clears the tool label.
- `delta`: text fragment, `text` string.
- `reset`: discard provisional text if that round requests tools.
- `tool`: tool name, `name` string (not its arguments or output).
- `heartbeat`: transport keepalive, not content.
- `done`: full final `response`, `speech_text`, `sources`, `status`, `response_time`, `ttft`, and optional `conversation` metadata. The final answer is persisted only after a completed successful model round. The client checks the assembled text against the final response.
- `error`: generic `message`; a stream can fail after HTTP 200, and EOF without `done` is also a failure. Invalid requests before streaming return the usual HTTP error statuses.

Manual tool execution uses the existing registry, retrieval guard and five-round limit. Tool calls execute only after a successful complete provider round. Provider parts (including opaque signatures) are retained for tool responses, but thoughts are not displayed. Partial function-call arguments and non-successful finish reasons are rejected rather than executed. After document/web retrieval, the existing tools-disabled configuration remains active. Document references come from actual retrieval results and the final formatted response uses the same conversation persistence path as `/chat`.

## Metrics and limits

`ttft` is the server-measured time from acceptance of the request to the first visible text fragment of the final answer round, including queue wait and tools. It is a first-text-fragment proxy for time to first token, not tokenizer-level timing or browser paint latency. `response_time` includes generation, formatting and persistence. Both are seconds. The UI reports only successful requests. A model may deliver several tokens at once; streaming does not guarantee faster total generation. The new output limit is 200,000 characters per model round; the parser also bounds its buffer. The provider's existing timeout/retry settings still apply. Streaming is text-only for now.

## Validation

- `docker compose up -d --build` and `docker compose ps`.
- `docker compose exec backend python -m pytest -q`; frontend `npm run lint`, `npm run test`, `npm run build` execute during Docker build.
- Ask for a long explanation, confirm real incremental text and final Markdown; check first-fragment and total times. Ask for a calculation, web search and a known PDF fact, then verify tool status, source panel, and final speech.
- Stop a long answer before completion; verify the draft is restored, no partial transcript is saved, and a new request works after the worker exits. Reopen history if the final event was not received. Never use a destructive tool for the cancellation test.
- Reopen the completed chat after refresh; check that sources and context persist. Check an image analysis still works without streaming. Test both languages.
- Automated tests mock provider responses. Real Gemini streaming, browser behavior and the exact Docker dependency versions require live validation. Do not publish latency improvements without repeated real measurements.
