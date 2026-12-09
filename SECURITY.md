# Security policy

This is an early release, not a security certification. Do not publicly expose it with real customer data until your organization has reviewed and tested the deployment.

## Reporting

Do not open a public issue containing secrets, exploit payloads against live tenants, or private data. Use the repository's private GitHub vulnerability reporting channel if enabled, or contact the repository maintainer privately. No dedicated support email or response SLA is claimed.

## Implemented controls

- Argon2id passwords (64 MiB memory, three iterations), random 256-bit API/session/reset secrets and SHA-256 hash storage.
- Fernet authenticated encryption of provider credentials using an operator-supplied key.
- HttpOnly, SameSite=Strict, 24-hour session cookies; Secure by default; CSRF token on authenticated mutations and exact browser-origin checks.
- Explicit organization ownership checks and backend roles; frontend visibility is not the authorization boundary.
- Key scopes, expiry, atomic database request quotas/minute counters, immediate rotation/revocation on subsequent admissions.
- Database-backed registration and per-IP/per-account login throttles. No client-trusted forwarded IPs by default.
- Outbound exact-host allowlist, public-IP validation, IP-pinned TLS/SNI, HTTPS-only, redirect prohibition, no proxy environment inheritance.
- Input schemas, request-body bound, upstream response bounds, timeout/error normalization, output escaping and CSP.
- Sensitive credentials never returned on listing; no prompt/response content in analytics or structured completion logs.
- Tenant audit events for important configuration/account actions; API secrets never included.

## Known security/operational boundaries

- No MFA, SSO, email verification, self-service SMTP recovery, bot challenge, or external audit.
- Public registration allows unverified email ownership; disable it for a controlled enterprise deployment.
- PostgreSQL high-concurrency behavior, resource exhaustion controls, internet-exposed auth rate limiting, and actual provider TLS connectivity require deployment validation.
- Operators with server/database/encryption-key access are trusted. Environment secrets are not a managed KMS; transparent rotation is not supported.
- No private-network provider exception; local and metadata networks are always rejected. Deploy an egress firewall as defense in depth.
- In-flight requests may finish after revocation; revocation blocks new admissions, not provider work already sent.
- Reset invalidates sessions, not existing API keys. If compromise is suspected, revoke keys separately.
- Session/key quotas do not impose global per-tenant concurrent-stream caps. Place an authenticated edge proxy/resource policy in front of internet-facing deployments.
- Logs are operational, not tamper-evident compliance storage. Configure your own restricted log sink and retention.
- External-CDN Swagger/ReDoc routes are disabled. Use the self-contained dashboard API Documentation page or `/openapi.json`.
- Dependencies are pinned and updated during this implementation, but an external vulnerability database audit was not completed. Run your dependency/image scanner in release CI.

Never bypass CAPTCHA, provider access controls, automation prohibitions, or rate limits. Browser session integration is unsupported rather than evasive.
