# Commercial distribution plan

## Current release

The shipped Community Edition is MIT-licensed. It can be used commercially, modified, self-hosted and resold with the required notices. No embedded signing key, remote activation server, telemetry requirement, or fake paid feature gate exists.

Application name and accent color are tenant-configurable. Host/domain and deployment configuration belong to the operator. Custom logos, email templates, feature flags, SSO, multi-team permissions and licensed editions are future work, not purchasable functionality in this repository.

## Licensing boundary

`gateway/licensing.py` verifies an externally supplied Ed25519-signed payload with a public key. The signed claims include audience/deployment identity, edition and expiry. Tests cover valid signatures, altered payloads, wrong deployment and expiry. The private key is never included or generated for a publisher in the application distribution; tests generate disposable test keys.

This primitive is **not integrated** into runtime entitlement activation or edition-specific authorization. The dashboard therefore truthfully reports Community Edition. A license activation service, persisted entitlements, renewal/offline/grace behavior, key rotation and consistent server-side feature enforcement are required before a commercial edition can be sold as implemented.

## Suggested product packaging, not implemented promises

- **Community:** features currently in this repository.
- **Professional:** future policy management, enhanced reporting, branding and supported upgrade/backup tooling.
- **Enterprise:** future SSO/MFA, advanced tenant/team permissions, compliance exports and optional authorized isolated workers.

Choose proprietary add-on terms and support contracts with legal counsel. Permissive Community licensing permits third-party redistribution; it does not provide source exclusivity. If exclusive licensing is essential, resolve contributor rights and license strategy before accepting third-party contributions. No warranty/SLA, security certification or enterprise capability is implied by this plan.

Before resale: run the full acceptance matrix, verify real providers and deployments, audit dependency licenses, establish support/upgrade policies, resolve outstanding security work, produce reproducible signed releases/SBOMs, and retain required third-party notices. Do not market the current release as satisfying the entire enterprise specification.
