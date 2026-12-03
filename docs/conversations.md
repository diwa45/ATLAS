# Local conversations (phase 10)

The web workspace saves completed user/assistant exchanges automatically in the existing SQLite database. New conversations are created on the first completed exchange, not when opening a blank draft. The sidebar lists threads by recent activity, filters titles, and provides rename and confirmed deletion. Select a thread after refresh to reopen it. No new package or Docker volume is needed.

## Storage and context

Two new tables are created lazily; existing memory, notes and reminders are preserved. Each turn is written in one SQLite transaction. A thread deletion cascades to its transcript, not to explicit memory, notes or reminders. It is not a secure disk erase. Failed HTTP requests are not appended; side effects from tools that already ran are not rolled back. The UI restores the failed draft; avoid blindly repeating requests that may have performed actions.

Text chat sends at most 12 recent complete turns and 24,000 characters of prior transcript to Gemini, plus the new question. Very large turns may be omitted. Full saved transcripts remain available locally. The model can still use shared explicit memory when requested; threads are not separate user accounts. Prior tool execution payloads are not replayed. The HTTP API is no longer coupled to the CLI's in-memory history. Legacy /chat and /vision requests without save_history or conversation_id retain their response fields and do not save transcripts; legacy text chat is now stateless.

Vision continues to analyze the current image independently, saving its basename, question and textual answer only. Original image bytes are not stored or replayed. No prior images can be reanalyzed without uploading them again.

## Privacy

This is a single-user loopback-only app, not an authenticated multi-user service. Conversation text is stored in plaintext SQLite, and bounded text context is sent to the cloud Gemini provider. Do not include secrets or confidential documents/messages. The frontend exposes a deletion confirmation. Tool logging now prints tool names and outcome only, without their raw arguments/results. Do not publish DB files. Do not use `docker compose down -v` unless intending to delete all stored Docker data. Existing local and Docker DBs remain separate. Backup the database privately if needed.

## HTTP API

- `GET /conversations`: list metadata.
- `GET /conversations/{uuid}`: retrieve messages and metadata.
- `PATCH /conversations/{uuid}`: rename using JSON `{"title":"..."}`.
- `DELETE /conversations/{uuid}`: delete one thread.
- `POST /chat`: optional `save_history` boolean and `conversation_id` UUID.
- `POST /vision`: equivalent optional form fields; no vision history replay.
- Saved chat/vision responses include a `conversation` metadata object; existing response fields stay intact.

The local origin and trusted host checks still apply. No remote deployment is included.

## Validation

Run backend pytest, frontend lint/test/build, then rebuild both Docker services. Verify two independent chats, follow-up context, refresh/reopen, rename, filter, deletion, image text persistence, and persistence after `docker compose down` followed by `docker compose up -d --no-build --pull never`. Verify memory is preserved separately. Real Gemini context behavior, mobile layout and complete CI require live validation.
