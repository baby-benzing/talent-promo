# Talent Promo

Application to help talent to best present themselves.

## Project Structure

```
talent-promo/
├── apps/
│   ├── web/          # Next.js frontend
│   └── api/          # FastAPI backend
├── packages/
│   └── shared/       # Shared types and utilities
└── temporal/         # Temporal workflows
```

## Getting Started

### Prerequisites

- Node.js 18+
- Python 3.11+
- pnpm

### Development

Install dependencies:

```bash
pnpm install
cd apps/api && pip install -r requirements.txt
```

Run development servers:

```bash
# Frontend
pnpm --filter web dev

# Backend
cd apps/api && uvicorn main:app --reload
```

Targeted resume feedback uses Anthropic. Set `ANTHROPIC_API_KEY` and,
optionally, `ANTHROPIC_MODEL` in your shell, `apps/api/.env`, or repo-root
`.env` before starting the backend. If `ANTHROPIC_MODEL` is omitted, the API
uses `claude-sonnet-4-6`.

### Browser Tests

The web app has Playwright e2e coverage for the resume diff review flow.

```bash
pnpm --filter web exec playwright install chromium
pnpm test:e2e
```

See [apps/web/tests/README.md](apps/web/tests/README.md) for local usage,
debugging commands, and CI details.

## Tech Stack

- **Frontend**: Next.js 14, React, TypeScript
- **Backend**: FastAPI, Python
- **Workflows**: Temporal
- **AI**: Anthropic Messages API
