# Architecture

## Technical decisions

**Backend:** Python, FastAPI, Pydantic, SQLAlchemy 2, Alembic. HTTPX supplies an async outbound transport; Argon2id hashes passwords; Fernet provides authenticated credential encryption. PostgreSQL is the intended production database. SQLite with foreign keys, WAL, and a busy timeout is the lightweight development option.

**Frontend:** Browser-native ES modules and semantic HTML/CSS. No runtime framework, CDN fonts, third-party trackers, remote scripts, or client-side persisted credentials. The API serves the frontend from the same origin, avoiding cross-origin credential sharing and browser-to-localhost problems. Prettier, TypeScript, Node's test runner, and Playwright are development tools only.

**Why not browser scraping:** A generic web URL is not an integration contract. Only a registered, explicitly supported adapter can create a provider. Browser access is a separate future subsystem, not a fallback for API failures.

## Request paths

```text
Browser dashboard ── session cookie + CSRF ──> /api/* management routers
                                                      │
External application ── scoped Bearer key ──> /v1/* gateway routers
                                                      │
                            Tenant + capability + quota authorization
                                                      │
                    Adapter registry ──> Mock / OpenAI / compatible API
                                                      │
                   Allowlist → DNS check → IP-pinned TLS → no redirects
                                                      │
                                 JSON response or bounded SSE stream
                                                      │
                              Sanitized request/usage record + logs
```

## Component boundaries

| Component | Responsibility |
|---|---|
| `config.py` | Environment configuration; secrets are never checked into source |
| `db.py` | Relational entities, connection/session lifecycle, audit insertion |
| `security.py` | Hashing, encryption, session validation, CSRF and role dependencies |
| `services.py` | Ownership checks, key authorization/quota reservation, record/report logic |
| `adapters.py` | Common interface, registry, mock and official/compatible transports, normalization |
| `routes_auth.py` | Account registration/login/logout and reset completion |
| `routes_providers.py`, `routes_keys.py` | Provider and access-key lifecycles |
| `routes_gateway.py` | OpenAI-style API and streaming lifecycle |
| `routes_analytics.py`, `routes_administration.py` | Tenant reports, members, organizations, settings, audits |
| `main.py` | Composition root, middleware, exception handlers, static app and OpenAPI |
| `cli.py` | Operator-only recovery and retention tasks |
| `licensing.py` | Standalone public-key signature verification, not entitlement activation |

FastAPI dependency injection provides database sessions and authorization contexts. Adapters are selected by an explicit registry. No uploaded executable plugins or arbitrary Python module paths can be activated from the dashboard.

## Data model

- **users:** global normalized unique email, display name, Argon2id password hash.
- **organizations:** tenant name and validated branding JSON.
- **memberships:** composite user/organization identity; role enum validated at API boundary.
- **sessions:** only SHA-256 digest of a random cookie; active organization, CSRF token, expiry.
- **password_resets:** single-use hashed token, user, expiry; consumed with session revocation.
- **providers:** tenant/owner, adapter kind, URL, encrypted credential, validation status, discovered model JSON.
- **api_keys:** hash, public prefix, ownership, optional provider restriction, scopes, expiration, request budget and atomic minute counters.
- **api_requests:** request ID, key/provider/organization, selected model, outcome, duration, streaming flag, optional upstream usage. No prompts or response bodies.
- **audit_logs:** tenant/actor/action/resource/time, no credential or prompt details.
- **throttles:** shared login/registration fixed-window counters.

Foreign keys and tenant/time indexes support referential integrity and bounded reports. Provider settings/models and usage records are deliberately embedded in their parent records for this release rather than split into empty entities. Roles are application constants, not customizable database permissions. Browser sessions and commercial license entities are not implemented.

## Transaction and concurrency model

- Key admission uses one conditional SQL UPDATE for both request budget and minute counters. This prevents concurrent requests from exceeding the configured admission limit.
- Rotation changes the secret/hash on the same key record; it does not reset expiry, quotas, or activity history.
- Membership removal revokes tenant sessions and keys transactionally.
- Provider disable clears the encrypted credential, empties the model list and revokes provider-scoped keys.
- Completion accounting uses a new short-lived session, including stream finalization; usage may be lost if the process crashes before finalization. There is no durable job queue or exactly-once billing guarantee.
- SQLite should not be used for a high-concurrency multi-worker deployment. PostgreSQL and capacity testing are required before scale-up.

## Streaming and conversation state

Conversation history is client-provided in `messages`. The gateway is stateless with respect to conversations; it does not store transcripts or provider-native conversation identifiers.

The gateway primes the first upstream event before returning HTTP 200. Later failures become sanitized SSE error frames. Cancellation closes the upstream generator and records a 499 when cancellation occurs during the downstream stream. Completion latency includes the full streaming duration. No fake token counts are created.

## Observability limits

Connection health is last successful discovery, not continuous uptime monitoring. `/v1/health` verifies database reachability, not provider availability. Analytics cover actual admitted completion attempts that reach the adapter, capped at the latest 10,000 rows in the selected interval. Pre-adapter authentication, validation and quota rejections are not completion records. Dashboard reports are operational telemetry, not billing-grade accounting.

## Production evolution

Before enterprise GA: a durable accounting/outbox pipeline, managed secret rotation, SSO/MFA, email verification/recovery, configurable resource permissions and teams, signed edition activation, isolated authorized browser workers, provider-specific capability manifests, PostgreSQL load tests, external security review, and a release/upgrade compatibility policy.
