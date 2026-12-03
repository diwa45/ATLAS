# ATLAS workspace — V2

The frontend uses the existing `/api/health`, `/api/chat` and `/api/vision` contracts. The voice hook continues to use the server's `speech_text`, while the visual answer is rendered by React Markdown with GFM and code highlighting. Raw HTML and automatic remote image loading are disabled; links are restricted to explicit HTTP(S) URLs without embedded credentials. Links are model output, not verified citations.

## Install and validate

After applying the phase 9 source patch, run `npm install` in `frontend/` once to synchronize `package-lock.json` with the new dependencies. Commit the updated lockfile together with the source changes after verification. Then run `npm run lint`, `npm run test`, and `npm run build`. The frontend Docker build also runs these commands, including the Markdown regression tests.

To rebuild only the frontend while the backend is already healthy:

    docker compose up -d --no-deps --build frontend

The existing backend, database and volumes are unchanged. The app remains available at http://127.0.0.1:5173/.

## Manual checks

- Ask `Calcule 147 * 28.` and verify that the answer displays bold text without Markdown delimiters while preserving mathematical operators.
- Request a Python example and a Markdown table. Verify highlighting, code copy, table scrolling and safe links.
- Check both themes, FR/EN, a narrow browser window, dictation, wake mode, speech output and image upload. The theme preference is stored locally; message history is not.
- New conversation clears the displayed transcript after confirmation, not saved SQLite data. No persistent chat history or multi-turn API context was added in this phase.
- Live RAG validation in Docker is still pending. Browser speech support depends on the browser and its permissions.

## Loading and validation

The Markdown renderer and its highlighting dependencies are loaded on demand when the first assistant response is rendered. The copy control is independent so it does not force an eager import of the renderer. Initial and deferred chunk sizes must be checked using `npm run build`; the build warning threshold is unchanged.

The frontend Docker build runs lint, the five Markdown regression tests, and compilation. GitHub Actions builds the images with plain progress output so these checks are visible in the build log, then executes backend Pytest and HTTP smoke checks. No Gemini credentials or live external API calls are required by the automated tests.

The original phase 9 interface passed local lint, build, five frontend tests, and twelve manual UI checks. The final layout and lazy-loading changes require a fresh local build and browser check; the updated CI workflow must also be validated on GitHub. Live Docker RAG validation remains pending.
