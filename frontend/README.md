# ATLAS frontend

React and TypeScript workspace for the ATLAS local-first assistant. See the [project README](../README.md) and [UI documentation](../docs/ui.md) for usage and deployment boundaries.

## Development

Use Node.js 22 (22.12 or later) and npm. From this directory:

```sh
npm ci
npm run dev
```

The Vite server listens on `127.0.0.1:5173` and proxies `/api` to a separately running FastAPI backend on port 8000. The recommended V2 runtime is Docker Compose from the repository root; do not run Vite on the same port at the same time.

## Validation

```sh
npm run lint
npm test
npm run build
```

Use `npm.cmd` in Windows PowerShell if script execution policy blocks `npm`. The frontend Docker build runs all three checks. The locked dependencies include KaTeX for local math rendering; remote images and raw Markdown HTML are disabled. Browser speech support depends on browser and OS capabilities. No Gemini API key belongs in the frontend.
