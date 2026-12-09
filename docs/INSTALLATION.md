# Installation and operations

## Local installation (verified)

Use the README quickstart. All commands run from the repository root. Migrations are explicit: the application does not silently create tables on startup. The encryption key is mandatory; generate it with `cryptography.fernet.Fernet.generate_key()` and store it in the private `.env` file. `chmod 600 .env` is recommended.

Use Python 3.11+ and install the exact lockfile. SQLite is created as `gateway.db`; migrations enable schema version tracking. Do not check the database, secret file, backups, or browser artifacts into source control.

```sh
.venv/bin/alembic upgrade head
PYTHONPATH=apps/api .venv/bin/uvicorn gateway.main:app \
  --host 0.0.0.0 --port 8000 --no-access-log
```

Set `APP_URL` to the exact browser-facing origin (no trailing slash). When exposed through a development preview proxy, use its HTTPS origin rather than localhost. Frontend requests are relative URLs; no frontend backend-URL substitution is needed. Preview uses the same application server.

## Production Compose (provided, not locally executed in this sandbox)

Requirements: Docker Engine + Compose v2, a domain pointed to the server, ports 80/443 reachable, outbound HTTPS to the selected provider and Caddy's certificate issuer. The development sandbox did not have Docker or access to provider hosts, so production deployment and paid-provider smoke testing remain operator acceptance steps.

1. Copy `.env.example` to `.env`; set a unique encryption key and a strong **URL-safe** PostgreSQL password (e.g. `python -c 'import secrets; print(secrets.token_hex(32))'`). Never use an example password.
2. Set `DOMAIN=gateway.your-domain.example`, `SECURE_COOKIES=true`, and `APP_URL=https://gateway.your-domain.example`. Compose explicitly uses HTTPS and secure cookies.
3. For initial provisioning only, set `REGISTRATION_ENABLED=true`. Registration does not verify email, so limit exposure while bootstrapping. Register the owner, then set it false and recreate the API service unless public registration is intentional.
4. Set `PROVIDER_HOSTS=api.openai.com,api.your-approved-provider.example` to exact authorized hostnames. Private-network integrations are not supported in this release.
5. Validate and launch:
   ```sh
   docker compose config --quiet
   docker compose up -d --build
   docker compose ps
   docker compose logs --tail=100 migrate api
   ```
6. Verify `https://your-domain/v1/health`, registration/login, provider validation, a real non-streaming/streaming completion and key revocation.
7. Confirm the database has no published port, HTTP redirects to HTTPS, certificates renew, secrets are backed up, and quota behavior matches expected traffic.

The migration service waits for PostgreSQL and exits only after `alembic upgrade head`. API waits for successful migration; Caddy waits for the API health check. Only Caddy publishes ports. API runs as UID 10001 with a read-only filesystem, dropped capabilities and no-new-privileges. Persistent PostgreSQL and Caddy volumes are declared. Pin image digests and review images before an audited release.

The API intentionally ignores forwarded headers in Compose. Authentication throttling therefore sees the reverse proxy as a shared source; per-account limits still apply, but an edge rate limiter is needed for public registration/login at scale. Do not blindly trust arbitrary `X-Forwarded-For` headers to evade limits.

## Configuration

| Variable | Default / meaning |
|---|---|
| `DATABASE_URL` | `sqlite:///./gateway.db`; PostgreSQL uses `postgresql+psycopg://…` |
| `ENCRYPTION_KEY` | Required Fernet key, never generated silently |
| `APP_URL` | `http://localhost:8000`; exact permitted browser origin |
| `SECURE_COOKIES` | true in code; `.env.example` sets false for localhost only |
| `REGISTRATION_ENABLED` | true in code, Compose defaults false if unset |
| `PROVIDER_HOSTS` | `api.openai.com`; exact comma-separated DNS allowlist |
| `REQUEST_BODY_LIMIT` | 262144 bytes |
| `RETENTION_DAYS` | 90; applied by explicit prune command |
| `DOMAIN`, `POSTGRES_PASSWORD` | Compose variables; not editable through dashboard |

`LICENSE_PUBLIC_KEY` is reserved configuration for the standalone verification primitive; it does not activate any commercial edition.

## Upgrades and migrations

Back up first. Test migrations and rollback on a restored staging database. Build the new image, run the migration service, and then recreate API/proxy. Single migration execution is recommended, not multiple competing API startups. The initial migration has a downgrade for testing; destructive downgrades delete data and must never be used as a substitute for tested restore.

```sh
docker compose build
docker compose run --rm migrate
docker compose up -d api proxy
```

## Backup and restore

PostgreSQL:
```sh
./deploy/backup.sh
# Move the dump to encrypted off-host storage and test it regularly.
```

Restore to a **separate clean staging database** first. The following production operation is destructive and requires a maintenance window and a verified backup:
```sh
docker compose stop api
docker compose exec -T db pg_restore -U gateway -d gateway \
  --clean --if-exists --no-owner < backups/SELECTED_BACKUP.dump
docker compose run --rm migrate
docker compose start api
```

Back up the encryption key separately through your secret manager. Losing it permanently loses access to encrypted provider credentials. Replacing it without decrypt/re-encrypt migration makes existing credentials unreadable. Automated key rotation is not implemented.

SQLite: stop the app or use SQLite's online backup API; never copy only the `.db` file while WAL writes are active:
```python
import sqlite3
with sqlite3.connect('gateway.db') as source, sqlite3.connect('backups/gateway.db') as dest:
    source.backup(dest)
```

Restore a SQLite backup with the API stopped, then run migrations. Preserve file ownership and restrictive permissions.

## Password recovery

After verifying the account owner's identity, an operator runs:
```sh
PYTHONPATH=apps/api .venv/bin/python -m gateway.cli reset-password user@example.com
# Compose: docker compose exec api python -m gateway.cli reset-password user@example.com
```

The command prints a single-use token; deliver it over a secure verified channel. Do not paste it into logs, issue trackers, URLs, or chat. Submit it in the body of `POST /api/auth/reset` with the new password. It expires in 30 minutes and revokes all sessions on use. No SMTP service is installed.

## Retention and maintenance

Schedule daily, using a single operator job:
```sh
PYTHONPATH=apps/api .venv/bin/python -m gateway.cli prune
# Compose: docker compose exec -T api python -m gateway.cli prune
```

Prune removes expired reset/session/throttle records and completion rows older than `RETENTION_DAYS`. Audit records and API-key lifetime counters are retained. Database growth, audit retention/legal holds, credential access, certificate expiry, and off-host backups require an operator policy. There is no built-in metrics exporter, scheduled provider health monitor, or automatic backup scheduler.

## Scaling and release gates

Use PostgreSQL, not SQLite, for concurrent workers. There is no distributed queue, global upstream concurrency limit, billing ledger, or automatic high availability. Benchmark requests, long streams, cancellation, maximum body size and report queries at target volume. Review the security policy and outstanding delivery items before commercial launch.
