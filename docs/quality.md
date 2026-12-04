# Phase 14 — Quality and security validation

## Setup and validation

Starting point: `96772a03efadfb1b27877dc924a76d9be34b0141` on `develop/v2`.
The patch does not change data schemas or volumes. Do not replace `.env` or delete Docker volumes.

The math dependencies and override are already committed in the package manifest and lockfile. From `frontend` on Windows, install and validate the locked dependencies:

```powershell
npm.cmd ci
npm.cmd ls katex
npm.cmd test
npm.cmd run lint
npm.cmd run build
```

Keep both the updated package manifest and the lockfile. The override prevents the math plugins from resolving an old vulnerable KaTeX version. Verify all resolved KaTeX copies are 0.19.1. KaTeX `trust` is false; expansion and size limits are set. Local styles and fonts are bundled, not loaded from a CDN. Currency can be ambiguous with single-dollar Markdown delimiters; prefer `50 CAD`. Unsupported TeX can fall back to a parse-error display. Test math, code, PDF references, voice and image preview in the browser.

For Docker, add the following line to the existing `.env` (do not overwrite the API key):

```dotenv
ATLAS_TZ=America/Toronto
```

Other IANA time zones are supported; the default remains UTC in Docker. Native mode uses the OS local time when no zone is configured; Windows needs an IANA zoneinfo database for an explicit zone. Dates in storage remain UTC/epoch based as before. The `get_datetime` tool includes offset and ISO datetime; reminders continue using the runtime timezone.

From the repository root:

```powershell
docker compose up -d --build
docker compose ps
docker compose exec backend python -m pytest -q
```

On December 4, 2026, local validation on Windows 11 with Docker passed 235 backend tests and 15 frontend tests (250 total, compared with 25 in V1). Frontend lint and production build also passed before the final backend dependency changes. These automated tests are not live Gemini accuracy measurements. A subsequent local Docker rebuild with the explicit OpenTelemetry pin passed all 235 backend tests in 6.41 s; GitHub Actions run #8 passed in 2 min 53 s for commit `e6b8784`.

## Coverage

Install the coverage tool into a disposable directory in the running container; this avoids rebuilding the large PyTorch layer and does not alter the application's dependency lock:

```powershell
docker compose exec backend python -m pip install --target /tmp/atlas-quality-tools coverage==7.13.3
docker compose exec -e PYTHONPATH=/tmp/atlas-quality-tools -e COVERAGE_FILE=/tmp/atlas.coverage backend python -m coverage run --branch --source=. --omit="*/tests/*,*/benchmark_*.py" -m pytest -q
docker compose exec -e PYTHONPATH=/tmp/atlas-quality-tools -e COVERAGE_FILE=/tmp/atlas.coverage backend python -m coverage report -m
```

Coverage measures the production Python files, including CLI branches, excluding tests and benchmark harnesses. It combines statement and branch opportunities; it is not a security or correctness guarantee. The final Docker coverage run passed 235 tests in 15.17 s, with one upstream deprecation warning. Coverage.py 7.13.3 reported 83% combined statement/branch coverage: 1,508 statements, 214 missed, 460 branch opportunities and 76 partially covered branches. Statement-only coverage was 1,294/1,508 (85.81%). API coverage was 91%. Tests and benchmark harnesses are excluded.

## Live benchmarking (run separately from CI)

Each command below consumes Gemini quota. Start with one run; a higher repeat count may exhaust the free tier. All cases count, including network failures and rate limits. No real user documents or memory are read. The original 12 common scenarios, criteria and synthetic PDF are preserved from the V1 benchmark; use the same model, network conditions and repetition count if comparing releases. Historical V1 timings were collected in a different runtime and are descriptive, not a controlled speed comparison. The second command uses the streaming endpoint for text cases, and the third evaluates V2-specific controls. `--output-dir /tmp` avoids writes to the non-root image's `/app` directory.

```powershell
docker compose exec backend python benchmark_atlas.py --output-dir /tmp
docker compose exec backend python benchmark_atlas.py --stream --output-dir /tmp
docker compose exec backend python benchmark_controls.py --output-dir /tmp
```

Optional `--skip-web` avoids public search calls (10 cases instead of 12). Optional `--repeats 2` or `--repeats 3` repeats the common suite. TTFT is the backend's first text fragment of the final round, including previous tool work; TestClient buffers the HTTP stream, so this is not a measurement of browser rendering/network latency. P95 uses nearest-rank and is unstable on small samples. `benchmark_controls.py` uses a temporary database and synthetic preferences, blocks external searches and host actions, and approves only its own synthetic note. It checks actual state and fresh journal events. The timing of that last case includes approval. Copy the reports to a local directory before recreating Docker:

```powershell
New-Item -ItemType Directory -Force quality_reports
# Replace the filename with the exact Full report path printed by the benchmark.
docker compose cp backend:/tmp/benchmark_results_EXACT_NAME.json ./quality_reports/
```

### Recorded live results (December 4, 2026)

Gemini model: `gemini-3.5-flash-lite`; Docker on Windows 11; synthetic PDF and isolated benchmark data. All times are seconds. The common suite includes two non-streaming vision cases even in streaming mode.

| Run | Passed | Mean | Median | P95 | TTFT mean / median / P95 |
|---|---:|---:|---:|---:|---|
| Common, standard | 12/12 | 3.263 | 1.739 | 10.641 | Not measured |
| Common, streaming | 12/12 | 2.951 | 1.734 | 8.712 | 3.143 / 1.740 / 8.656 (10 text cases) |
| Controls, initial | 5/6 | 8.015 | 1.309 | 25.647 | 7.894 / 1.264 / 25.455 (6 cases) |
| Controls, after Plan fix | 5/6 | 7.373 | 7.336 | 17.081 | 6.755 / 7.946 / 9.558 (5 cases) |
| Controls, final run | 6/6 | 7.797 | 8.502 | 12.210 | 7.696 / 8.444 / 12.099 (6 cases) |

Both common runs passed all 10 tool-selection checks (20/20 combined). The latest result from each suite totals 30/30 scenario executions; all five full runs total 40/42 (95.24%), including 16/18 controls executions. These are repeated scenario executions, not 42 distinct scenarios or a general accuracy estimate. The standard and streaming runs precede the Plan fix; all live runs precede the final dependency/telemetry changes. Timing differences are descriptive, not a controlled performance comparison.

The second controls run executed the calculation in Plan mode but failed with a ValueError and no completed response. A separate diagnostic succeeded without proposing an action or saving a note, and the third complete run passed all six cases. The exact intermittent error was not reproduced. Preserve all five full reports; the diagnostic is not included in the aggregate.

The local `quality_reports/` directory is ignored by Git and contains the benchmark reports, final coverage JSON and dependency snapshot. Reports are retained locally rather than publishing potentially sensitive raw outputs.

## Security review and follow-up

- Browser-facing Docker Nginx now emits a same-origin Content Security Policy, frame denial, no-sniff and no-referrer. Inline styles remain allowed for math rendering; scripts are same-origin. The Vite dev server does not receive these Nginx headers.
- The existing server-side origin/host checks, explicit mutation header, tool allowlist, one-use approvals and retrieval restrictions remain. A new regression test simulates an adversarial PDF result followed by a model mutation call. A synchronous model round explicitly reporting a non-STOP finish cannot propose actions. Approval remains the authoritative execution boundary, not model prose.
- Mutating tool calls that were blocked return a structured blocked status and append a deterministic, localized notice to completed answers and history. Gemini can still generate incorrect prose, but the notice identifies blocked calls; the controls and journal remain the authoritative source. Failed or cancelled calls are not a promise of rollback.
- The memory matcher adds a small bilingual vocabulary, excludes generic preference words from scoring and retains the opt-in and five-record cap. It is lexical, not semantic, and can miss synonyms. Do not use saved values as instructions. The credential filter is heuristic; public search now rejects common credential patterns but is not comprehensive data-loss prevention. User text and historical chat can still contain private data.
- PDF limits and local storage remain. Complex PDFs can consume resources during parsing; this is not an isolated malware sandbox. SQLite is not encrypted by ATLAS, and deleted records may remain in conversation text or freed pages. The local single-user control header is not authentication. Keep the loopback binding; do not expose to LAN or Internet.
- Dependency vulnerability scanning requires network access and current advisories. Run `npm.cmd audit` in `frontend`; do not use `npm audit fix --force` automatically. Python dependency auditing must be performed against the installed Docker packages with a current audit tool. Record findings and remediation before release. See the dated audit results below.


### Plan-mode follow-up

The initial live controls evaluation passed 5/6 cases. In `plan_only`, the model described the requested calculation rather than executing it, so the unchanged evaluator failed the case. The follow-up clarifies that explicitly requested, permitted read-only tools should run now and their results should appear in the plan. Mutations and proposals remain blocked by the same server-side gate. The regression test checks the prompt contract and local dispatch, not live Gemini compliance. Preserve the initial benchmark report and record subsequent runs separately; do not substitute a successful retry for the original failure.


### Dependency audit and compatibility remediation

On December 4, 2026, `pip-audit==2.10.1` reported 17 entries (9 distinct advisory identifiers) in pip 25.0.1 and setuptools 78.1.0. The Dockerfile was updated to install pip 26.3 and setuptools 84.2.1. A subsequent installed-package audit reported no known vulnerabilities, except that the PyTorch 2.15.0+cpu distribution was skipped because it could not be found on PyPI. A separate OSV lookup of the public `torch==2.15.0` package reported no known vulnerabilities; it did not scan the CPU binary. The frontend npm audit reported zero known vulnerabilities at the earlier dependency installation. These results are point-in-time checks, not a complete security assessment of the application or container OS. The historical native Windows `requirements.txt` still lists setuptools 78.1.0 and has not received the equivalent dependency remediation and audit; use the validated Docker path for V2.

The rebuilt image exposed an incompatibility between FastAPI 0.165.0 and OpenTelemetry API 1.46.0: 55 HTTP tests failed at the native telemetry logger call. ATLAS does not require FastAPI native telemetry. Disabling native tracing, metrics, logs and automatic configuration restored all 235 backend tests. The existing ATLAS activity journal and timing measurements are separate from this telemetry. OpenTelemetry API 1.46.0 was explicitly pinned in `requirements-docker.txt`; the pin was validated by the subsequent local rebuild and CI run #8. The local `pip freeze` comparison showed no differences from the previously audited environment. `pip check` reported no broken requirements in the tested image. An upstream OpenTelemetry deprecation warning remains. Direct dependencies and this selected transitive dependency are pinned, but the complete dependency graph and base image are not locked by digest.

To reproduce the installed-package audit without modifying the application environment:

```powershell
docker compose exec backend python -m venv /tmp/atlas-audit
docker compose exec backend /tmp/atlas-audit/bin/python -m pip install pip-audit==2.10.1
docker compose exec backend /tmp/atlas-audit/bin/python -m pip_audit --path /usr/local/lib/python3.12/site-packages
docker compose exec backend python -m pip check
docker compose exec backend sh -c "echo torch==2.15.0 > /tmp/atlas-torch-audit.txt"
docker compose exec backend /tmp/atlas-audit/bin/python -m pip_audit -r /tmp/atlas-torch-audit.txt --no-deps --disable-pip -s osv
```

Do not interpret a clean dependency scan as proof that arbitrary documents, prompts or tool calls are safe. Re-audit when dependencies or advisory databases change.
