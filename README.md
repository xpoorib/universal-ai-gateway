# Universal AI Gateway

**One API for your AI infrastructure. Self-hosted, tenant-isolated, and explicit about what it supports.**

A working gateway and dark-first administration dashboard with OpenAI-compatible text chat, SSE, provider validation, scoped API keys, organization roles, and actual request analytics.

> **Release status: 0.1.0 — functional foundation, not an enterprise GA release.**
> The core workflow is implemented and browser-tested. This repository does not yet satisfy every feature in the full commercial product specification. Browser automation, self-service email recovery, commercial entitlement enforcement, SSO, token budgets, and several enterprise administration features are not shipped. See [the delivery report](docs/IMPLEMENTATION_REPORT.md) for implemented, tested, and outstanding work.

## Quick start

Requires Python 3.11+ (3.12 recommended).

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.lock
cp .env.example .env
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
# Set ENCRYPTION_KEY in .env to the generated value.
alembic upgrade head
PYTHONPATH=apps/api uvicorn gateway.main:app --host 0.0.0.0 --port 8000 --no-access-log
```

Open `http://localhost:8000`. Register a workspace, add **Mock Echo**, validate it, create an API key, and send a streaming request in **API Playground**. No paid credentials or seeded accounts are necessary. Mock responses are explicitly labelled; usage is not invented.

For remote HTTPS access, configure `APP_URL` to the exact public origin and `SECURE_COOKIES=true`. Keep `.env` private. Never use the development configuration for a public production deployment.

## What works

- Registration, Argon2id passwords, hashed 24-hour sessions, logout, operator-assisted one-time password reset.
- Organization isolation, owner/administrator/developer/viewer permissions, member assignment/removal, workspace switching.
- Mock Echo, official OpenAI, and allowlisted OpenAI-compatible API adapters; explicit connection validation and discovered model IDs.
- `/v1/chat/completions`, `/v1/models`, `/v1/providers`, `/v1/health`, `/v1/usage`; text chat and SSE with normalized errors.
- Hashed API keys: provider restrictions, scopes, expiry, rotation, revocation, per-minute and lifetime request limits.
- Real request history, latency, success/failure rates, UTC date filtering, JSON export, provider-reported usage only.
- Responsive dashboard, provider details, API playground, API documentation, team management, audit events, and health checks.
- Organization-specific application name and accent color.
- Alembic migrations, PostgreSQL connection support, lightweight SQLite development, Compose/Caddy configuration.
- Python and TypeScript clients, OpenAPI contract, CI, unit/integration/security/browser tests.

## Supported integration boundaries

| Adapter | Discovery | Text chat | Streaming | Embeddings | Network |
|---|---|---|---|---|---|
| Mock Echo | Local model | Deterministic echo | Yes | No | None |
| OpenAI | Official `/models` | Official `/chat/completions` | Yes | No | `api.openai.com` |
| OpenAI-compatible | `/models` required | Same contract | Same SSE contract | No | Operator allowlist |
| Arbitrary website / browser session | **Unsupported** | No | No | No | None |

A successful model-list request validates credentials and discovery; it is **not** a guarantee that every returned model supports text chat or every optional parameter. The upstream provider remains authoritative. No tools, vision, audio, Responses API, automatic provider fallback, or arbitrary custom HTTP mapping is advertised.

## Repository

```text
apps/api/gateway/     Configuration, models, security, services, route modules, adapters
apps/web/             Dependency-free browser dashboard and shared UI helpers
packages/sdk-python/  Python HTTP/SSE client
packages/sdk-typescript/ TypeScript HTTP/SSE client
packages/browser-worker/ Explicit future isolation boundary (not a working worker)
migrations/           Versioned Alembic schema
examples/             Client integrations
tests/                Backend, adapters, security, migration, SDK, UI and browser tests
deploy/               Caddy and backup configuration
docs/                 Architecture, API, operations, adapter guide, delivery report
.github/workflows/    Automated test and build workflow
```

## Test

```sh
.venv/bin/pytest -q
npm ci
npm test
npm run typecheck
npm run test:sdk
npm run test:e2e
```

The browser test starts a temporary, isolated SQLite deployment on port 8100, runs a real headless Chromium workflow, then removes its database. Screenshots go to ignored `.artifacts/`. Node 22 and Linux are recommended for the bundled headless Chromium binary. Python tests never require paid credentials.

## Documentation

- [Architecture and data model](docs/ARCHITECTURE.md)
- [Installation, HTTPS, backups and recovery](docs/INSTALLATION.md)
- [API contract, authentication and errors](docs/API.md)
- [OpenAPI JSON](docs/openapi.json) · also served at `/openapi.json`
- [Provider adapter development](docs/ADAPTERS.md)
- [Commercial distribution strategy](docs/COMMERCIAL.md)
- [Implementation and verification report](docs/IMPLEMENTATION_REPORT.md)
- [Security policy](SECURITY.md) · [Contributing](CONTRIBUTING.md)

## License

Community code is MIT-licensed, allowing commercial use and resale with the required notices. No paid entitlement is needed for features shipped here. The license-verification primitive is isolated and tested, but commercial activation and edition gates are **not implemented**. Review the distribution strategy before publishing a commercial offering.
