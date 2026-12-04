# Agent controls (phase 13)

## Usage

Open **Memory and permissions / Mémoire et permissions** in the sidebar. The control center lists pending actions, memory records, tool permissions and recent activity. Search by memory key, value or category; add a key/value/category, edit the value/category of an existing key, or confirm deletion. Existing memory records are preserved and uncategorized legacy keys receive a display category inferred from their key. Memory deletion removes the current record, not copies in prior conversations or freed SQLite pages. Do not store secrets or sensitive personal information. The credential filter is heuristic, not comprehensive detection.

Both optional smart-memory settings are off by default. Enable **Suggest lasting preferences** to let Gemini propose durable facts explicitly stated by the user, in addition to explicit remember requests. A proposal does not save anything until approved; false or unwanted suggestions should be rejected. Fictional/temporary facts should not be proposed, but model judgment is imperfect. Enable **Recall relevant memories in context** to attach up to five records selected by accent-insensitive word overlap with the current question (not semantic embeddings); unrelated records are not deliberately added. Matched records can be sent to Gemini. Explicit `recall_memory` remains available if permitted and returns the existing saved-memory map. Turning the setting off does not delete previous chat text. No model calls are added merely to select memories.

The **Plan** toggle in the text composer asks for a structured plan and permits read-only tools but blocks all state-changing tool proposals. Turn it off to request an actual action. Normal chat can perform several allowed read-only operations in the existing five model rounds, with at most 12 attempted tool calls per controlled turn. A plan is advisory text, not a persistent task queue, independent worker or scheduler. It does not grant new host access. Image analysis is not a planning workflow.

## Permissions and confirmation

Every existing tool can be disabled individually. Allowed read-only tools execute normally; `save_memory`, `create_note`, `create_reminder`, and `open_application` **always** require approval, even for explicit user requests. Gemini receives `confirmation_required`, not a claim of execution. The exact validated arguments are presented in the control center. After the model completes its response, open the panel and approve or reject each action. Approvals are single-use, expire after five minutes, and are rechecked against current permissions. Up to four distinct proposals per turn and 20 pending proposals per process are retained in RAM. Restarting the backend discards pending actions. A reminder's delay starts on approval; automatic notification delivery is still not implemented. Application opening remains restricted to native Windows and the existing allowlist (not Docker). Approval executes only the displayed arguments; it does not automatically resume the model or run another plan step. The actual local action status is authoritative; model text may be wrong.

`/chat` and `/chat/stream` share one tool-dispatch gate. Failed/incomplete streaming requests do not normally publish proposals; a disconnect just after publication may leave a pending proposal, but cannot execute it. No approval is implied by chat text, historical messages or retrieved documents. Direct Python storage functions remain usable by trusted local code and tests. The interactive CLI also asks for approval; other direct `run_agent` calls cannot execute mutations. The retrieval guard still prevents additional tool calls after document/web retrieval and blocks non-retrieval tools in that batch. Web search is blocked in a controlled turn after automatic memory injection or private tool reads (and after a proposed modification). This is a defense in depth, not full data-loss prevention: prior chats and user input may themselves contain confidential text. Do not treat an LLM prompt as a security boundary.

## Storage and API

New additive SQLite tables: `memory_metadata`, `agent_settings`, `blocked_tools`, `agent_activity`. No existing table is replaced. The activity log retains up to 200 entries, displays the latest 30, and stores action name, timestamp and status only—not prompts, arguments, results or raw errors. Pending action arguments are only in process memory; conversation text may contain those same details. All writes use the existing agent lock, SQL parameters and local origin checks. Control mutations require the explicit `X-ATLAS-Control: 1` header. This is a trusted local single-user application, not an authentication or multi-tenant security system. Keep the loopback binding. No new dependencies or volumes.

- `GET /controls`: settings, memory, permissions, pending proposals and activity; no-store.
- `PUT /controls/memory`: `{key,value,category}`; explicit local edit.
- `POST /controls/memory/delete`: `{key}`; explicit local deletion.
- `PATCH /controls/settings`: `{suggest_memory?,recall_context?}`.
- `PUT /controls/permissions/{name}`: `{enabled}`.
- `POST /controls/actions/{uuid}`: `{approved}`; one-use decision, 404 for expired/consumed IDs.
- Existing chat requests optionally accept `plan_only`; successful chat/stream terminal results add `pending_actions` (count). Existing response fields remain unchanged.

The benchmark now uses a temporary database as well as the synthetic legacy RAG index to avoid reading or changing user memory, permissions or activity. Offline tests use temporary SQLite files; provider calls are mocked. The previous streaming cancellation and persistence behavior is preserved.

## Validation

1. Rebuild Docker, confirm both services healthy, run backend pytest and frontend lint/test/build.
2. Open controls, confirm existing memory is present. Add, edit and remove a synthetic record. Enable suggestions and ask about a durable test preference. Verify proposal, no write before approval, rejection, approval and one-use execution.
3. Enable recall context, save a distinctive preference, ask a related question in a new conversation without explicitly requesting memory. Verify only relevant facts are used; disable again if desired.
4. Disable `calculate` and request a calculation using the tool. Verify the journal reports blocked, not merely a model claim. Re-enable and repeat. Ask to create a test note; reject first, then approve a new proposal. Check `list_notes`.
5. Enable Plan and ask for a multi-step plan involving a reminder and calculation. Confirm no reminder/proposal is created. Disable Plan, ask explicitly for a reminder, approve only if desired. Check actual saved reminders (no notification promise).
6. Verify a normal streamed response, TTFT, cancellation, PDF citations, vision and speech. Recreate Docker and check memory/settings/activity persistence. Verify pending proposals are not retained on restart.
