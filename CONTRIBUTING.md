# Contributing

1. Read README, architecture and security boundaries before adding features.
2. Use Python 3.11+ and Node 22. Install the pinned Python lockfile and `npm ci`.
3. Keep domain/security behavior in backend modules, not frontend-only checks. All tenant resources need explicit ownership checks.
4. Add tests for both authorized success and denied/failure cases. Provider adapters must never require paid credentials for the default suite.
5. Generate a new Alembic migration for schema changes; never edit an already released migration. Test both fresh install and upgrade/restore.
6. Run `.venv/bin/pytest -q`, `npm test`, `npm run typecheck`, and `npm run test:e2e`.
7. Format Python with Black and frontend/SDK sources with Prettier. Keep generated OpenAPI in sync with runtime.
8. Never commit `.env`, database files, credentials, raw prompts, account cookies, screenshots with private data, or build/dependency directories.
9. Update endpoint documentation, capability matrix and implementation status whenever behavior changes.
10. Do not advertise unfinished features. Browser integration needs explicit authorization and isolated infrastructure.

Regenerate OpenAPI:
```sh
PYTHONPATH=apps/api .venv/bin/python -c 'import json; from gateway.main import app; print(json.dumps(app.openapi(), indent=2))' > docs/openapi.json
```

CI tests SQLite and a PostgreSQL service, browser workflow, TypeScript compilation and the Docker build. Locally verified results are recorded separately from configured CI checks; a workflow file is not proof a remote run passed.
