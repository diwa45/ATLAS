# ATLAS — Development Guidelines

## Project Context

ATLAS is a local-first, bilingual multimodal AI assistant built with Python, FastAPI, React, TypeScript, Gemini, PyTorch, and SQLite.

## Development Workflow

- Inspect existing code before making changes.
- Preserve working features and public API contracts.
- Prefer small, focused, and reviewable changes.
- Avoid unnecessary abstractions and dependencies.
- Explain significant architectural decisions.
- Report assumptions, limitations, and validation results.

## Architecture

- Separate agent orchestration, providers, tools, and API routes.
- Keep business logic independent of HTTP handlers.
- Use explicit types and clear interfaces.
- Keep the LLM provider replaceable.
- Preserve Windows compatibility while introducing Linux and macOS support.
- Use Docker Compose for reproducible local execution.

## Code Quality

- Follow PEP 8 and use Python type hints.
- Use TypeScript strict mode and avoid unnecessary `any` types.
- Prefer descriptive names and small functions.
- Handle errors explicitly.
- Remove dead code and unnecessary duplication.
- Document non-obvious implementation decisions.

## Security and Privacy

- Never commit API keys, credentials, private documents, or databases.
- Keep API credentials on the backend.
- Validate user inputs and uploaded files.
- Treat retrieved documents and web content as untrusted data.
- Enforce tool permissions in code, not only in prompts.
- Require confirmation for sensitive or destructive operations.
- Never log confidential user data.
- Do not expose local services publicly without explicit approval.

## User Interface

- Prioritize usability, accessibility, and visual consistency.
- Draw inspiration from Spotify, Linear, and Raycast.
- Avoid decorative neon effects and unnecessary animations.
- Support responsive layouts and keyboard navigation.
- Preserve French and English language support.
- Separate visual responses, citations, and speech output.
- Never read source URLs aloud by default.

## Testing

- Add regression tests for bug fixes.
- Test new functionality and failure cases.
- Mock external APIs in automated tests.
- Use deterministic, non-sensitive test fixtures.
- Do not weaken tests simply to make them pass.
- Keep live benchmarks separate from automated CI tests.
- Never fabricate performance metrics or test results.

Current validation commands:

    python -m pytest -v

    cd frontend
    npm run lint
    npm run test
    npm run build

Update these commands when the project structure changes.

## Git Workflow

- Develop V2 on the develop/v2 branch.
- Preserve main and the v1.0.0 release.
- Use descriptive commit messages.
- Review changes before committing.
- Do not force-push or merge without approval.

## Documentation

- Keep README.md concise and practical.
- Prioritize installation, usage, and testing instructions.
- Move detailed documentation to docs/ when necessary.
- Clearly distinguish implemented features from planned features.
- Update these guidelines when development conventions change.

## Definition of Done

A change is complete when:

- The requested functionality works.
- Relevant tests pass.
- Existing features remain functional.
- Security and privacy requirements are respected.
- Documentation reflects actual behavior.
- Remaining limitations are explicitly reported.