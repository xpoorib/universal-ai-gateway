# Browser worker integration boundary — not shipped as a working integration

No provider-specific browser adapter is implemented. The API explicitly reports
browser sessions as unsupported; it does not accept session cookies or credentials.

A future worker must run as a separate unprivileged service, not in the API container.
Before release it needs all of:
- Written permission/documented provider authorization to automate the service.
- An adapter implementing explicit model discovery, session validation, revocation,
  expiration, conversation isolation, and normalized completion/streaming semantics.
- Interactive, user-controlled sign-in. No password collection or CAPTCHA handling.
- Tenant-specific encrypted storage, ephemeral browser contexts, restricted egress,
  authenticated job queue, worker resource quotas, and tenant authorization on jobs.
- Tests for cross-tenant session isolation, expiration, cancellation, revocation,
  browser escape hardening, and an operational cleanup/monitoring process.

Do not enable browser sessions simply because a website can be loaded. API adapters
are the only integrations supported in this release.
