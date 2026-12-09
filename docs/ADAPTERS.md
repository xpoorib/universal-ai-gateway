# Developing provider adapters

The adapter registry in `apps/api/gateway/adapters.py` is an explicit list of reviewed implementations. Do not infer connectivity from URL reachability or HTML content. An adapter must use an official/documented API or a provider-authorized mechanism.

## Contract

```python
class Adapter(Protocol):
    capabilities: Capabilities
    async def models(self) -> list[str]: ...
    async def complete(self, payload: dict) -> dict: ...
    def stream(self, payload: dict) -> AsyncIterator[dict]: ...
```

Initialization receives the persisted provider configuration and decrypts credentials only within the backend. `models()` doubles as connection/authentication validation in this release; an exception leaves the provider in error state. A new provider is always unverified. Conversation history is explicit in messages, not stored in a global adapter instance.

- `complete` returns an OpenAI-style text completion, preserving actual provider usage when available.
- `stream` yields parsed OpenAI-style chunks. Do not construct fake usage or fake success.
- Errors must become `Problem(status, code, safe_message)`; do not return upstream credential-bearing request bodies or raw exception messages.
- Capability flags are conservative: unsupported parameters are rejected. A list of model IDs is not a per-model capability manifest.
- Close HTTP responses/clients in `finally`, support async cancellation, and bound response sizes/timeouts.

## Adding an adapter

1. Establish provider authorization and API documentation. Record restrictions.
2. Implement the contract in a dedicated module, including explicit authentication and health/discovery validation.
3. Add a constant registry entry and an allowed provider kind in `schemas.py`. No dynamic user-uploaded code loading.
4. Reuse the validated outbound policy. Never call a user URL through an unguarded HTTP client. Exact host allowlist, HTTPS/443, public DNS results, no redirects, TLS verification and a pinned destination must be preserved.
5. Add frontend selection/capability labels and document limitations.
6. Test success, auth failure, timeout, upstream 429, invalid JSON, malformed/interrupted SSE, cancellation, excessive response size, and unavailable models with a mocked transport.
7. Perform a live provider smoke test using an authorized account in a controlled deployment, not checked-in credentials.
8. Update OpenAPI/documentation and the supported-provider matrix.

The bundled OpenAI-compatible adapter requires `/models` and `/chat/completions`. It is not a universal custom HTTP mapper. The official OpenAI adapter uses the fixed official endpoint; both share the same documented wire protocol implementation. Model-specific advanced capabilities are not inferred.

## Network policy

`safe_url` rejects non-HTTPS schemes, userinfo, query/fragment, non-443 ports, unapproved hostnames, private/reserved/metadata DNS results and mixed unsafe DNS answers. The transport replaces the connection hostname with the checked public IP and uses the original Host header and TLS SNI name. This prevents a second DNS resolution from rebinding the connection. Redirect following and environment proxy inheritance are disabled.

An infrastructure egress firewall is still recommended. Internal/private AI endpoints and custom CAs require a separately designed operator-controlled policy and are currently rejected, not silently allowed.

## Browser boundary

See `packages/browser-worker/README.md`. There is no working generic browser session adapter. Do not add session UI controls that imply it exists. Any future worker needs separate process/container isolation, explicit permission, tenant-scoped encrypted sessions and lifecycle testing before activation.
