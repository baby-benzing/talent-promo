# Web Playwright Tests

Playwright covers the browser behavior for the resume diff review UI.

Current e2e coverage lives in `apps/web/tests/e2e/` and verifies:

- The diff review page renders.
- Version dropdowns can compare arbitrary versions.
- Targeted feedback can be created from a generated line.
- The frontend sends selected text, instruction, line range, version ids, and resume snapshots to the revision API.
- Persisted feedback threads hydrate on page load.
- Applying a revision marks the thread as applied.
- Undo reopens the thread.

## Local Setup

Install Node dependencies from the repo root:

```bash
pnpm install
```

Install the Playwright browser runtime once:

```bash
pnpm --filter web exec playwright install chromium
```

If you are on Linux and need system browser dependencies, use:

```bash
pnpm --filter web exec playwright install --with-deps chromium
```

## Run The Tests

From the repo root:

```bash
pnpm test:e2e
```

Or from the web package only:

```bash
pnpm --filter web test:e2e
```

The Playwright config starts the Next.js dev server automatically at
`http://127.0.0.1:3000`. If that server is already running locally, Playwright
reuses it.

The tests mock the feedback API calls with `page.route()`. That means the e2e
suite does not require the FastAPI server to be running. API contract coverage
is split as follows:

- Frontend e2e tests verify the browser sends the expected request shape.
- Backend tests verify `/resume/review-feedback/*` validates, persists, and
  structures feedback for the LLM client.

## Useful Commands

Run one spec:

```bash
pnpm --filter web exec playwright test tests/e2e/resume-diff-review.spec.ts
```

Run in headed mode:

```bash
pnpm --filter web exec playwright test --headed
```

Open the last HTML report:

```bash
pnpm --filter web exec playwright show-report
```

Update snapshots if future tests add screenshots:

```bash
pnpm --filter web exec playwright test --update-snapshots
```

## CI

CI can and should include Playwright. The frontend job in
`.github/workflows/ci.yml` now runs:

```bash
pnpm --filter web lint
pnpm --filter web build
pnpm --filter web exec playwright install --with-deps chromium
pnpm --filter web test:e2e
```

On failure, CI uploads `apps/web/playwright-report/` and
`apps/web/test-results/` as a short-lived artifact so failed browser state can be
inspected.

