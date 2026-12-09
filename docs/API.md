# API, authentication, and SDK guide

Machine-readable contract: [`openapi.json`](openapi.json), generated from the application and served at `/openapi.json`. The built-in dashboard Documentation page is self-contained; external Swagger CDN assets are not required.

## Authentication

### Dashboard API

1. `POST /api/auth/register`: `{name, organization, email, password}`. Password length 12–128. Registration creates a user, organization, owner membership and a 24-hour session.
2. Or `POST /api/auth/login`: `{email, password}`.
3. Store the HttpOnly, SameSite=Strict `uag_session` cookie using your HTTP client's cookie jar. Responses include a `csrf` value; `GET /api/auth/me` also supplies it.
4. Include `X-CSRF-Token` for every authenticated mutation. Browser write requests with an `Origin` different from `APP_URL` are denied. Cross-origin CORS is intentionally not enabled.
5. `POST /api/auth/logout` deletes the current session.

Password reset is operator-assisted: issue a 30-minute one-time token with the CLI, securely deliver it to the verified account owner, then `POST /api/auth/reset` with `{token, password}`. Reset invalidates all account sessions. There is no self-service email delivery or email verification in this release.

### Gateway API

Use `Authorization: Bearer uag_…`. Secrets are shown only when created/rotated, never returned by key listing. Server stores SHA-256 hashes of high-entropy random secrets. Keys are checked against current organization membership/role on every request; viewer keys cannot access the gateway.

Scopes: `chat`, `models`, `providers`, `usage`. Keys can be restricted to one provider. Every authorized `/v1` call except public health consumes its fixed-window rate limit and lifetime **request** budget, including calls that later fail. Unknown scopes are rejected. Token budgets are not available.

## Gateway endpoints

| Method | Path | Permission | Behavior |
|---|---|---|---|
| POST | `/v1/chat/completions` | chat | Text completion or SSE |
| GET | `/v1/models` | models | Connected, accessible providers' discovered models |
| GET | `/v1/providers` | providers | Accessible provider metadata, never credentials |
| GET | `/v1/usage` | usage | Completion report restricted to this API key |
| GET | `/v1/health` | public | Database connectivity and service version |
| POST | `/v1/embeddings` | chat | Always 400 `capability_unsupported`; no embedding adapter is installed |

### Model selection

Use `provider-uuid/provider-model-id`, returned by `/v1/models`. This disambiguates providers offering the same model. Provider-scoped keys cannot select another provider.

### Completion

```sh
export UAG_BASE_URL=https://gateway.example.com/v1
# Set UAG_API_KEY through a secret manager or local environment; never commit it.
curl "$UAG_BASE_URL/models" -H "Authorization: Bearer $UAG_API_KEY"
curl "$UAG_BASE_URL/chat/completions" \
  -H "Authorization: Bearer $UAG_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"PROVIDER_ID/MODEL_ID","messages":[{"role":"system","content":"Be concise."},{"role":"user","content":"Hello"}],"stream":false}'
```

Supported fields:
- `model`: required string, maximum 256 characters.
- `messages`: 1–100 items; `role` is `system`, `user`, or `assistant`; `content` is text, maximum 100,000 characters per message, subject to the overall request-body limit.
- `stream`: boolean, defaults false.
- `temperature`: optional 0–2; forwarded for real adapters, rejected by Mock Echo.
- `max_tokens`: optional 1–131072; forwarded for real adapters, rejected by Mock Echo.

Unknown fields are rejected with 422, not silently ignored. No tool calls, JSON response modes, image/audio inputs, multiple candidates, or persistence of conversations. Specific real models may reject system messages or tuning fields; upstream rejection is normalized without inventing capabilities.

Non-streaming response uses `object: chat.completion`, gateway-generated request-specific `id`, qualified `model`, and upstream `choices`. `usage` is passed through only when supplied. Mock Echo never reports token usage.

### Streaming

```sh
curl -N "$UAG_BASE_URL/chat/completions" \
  -H "Authorization: Bearer $UAG_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"PROVIDER_ID/MODEL_ID","messages":[{"role":"user","content":"Hello"}],"stream":true}'
```

Response is `text/event-stream`, one JSON object per `data:` frame, with `data: [DONE]` terminating normal completion. The response disables proxy buffering. The first upstream frame is fetched before HTTP 200, preserving upstream authentication errors as non-200 responses.

After headers, failures are sent as `data: {"error":{"code":"…","message":"…","request_id":"…"}}`, followed by `[DONE]`. Clients must inspect error frames and treat a missing final marker as an interrupted stream. Usage may be absent for streaming; no counting/estimation is performed. Compatible upstreams must use single-line JSON SSE data frames.

### Errors

```json
{"error":{"message":"API key invalid or expired.","type":"gateway_error","code":"invalid_api_key","request_id":"request-uuid"}}
```

All normal application responses carry `X-Request-ID`. Input-validation errors provide field paths but omit submitted values. Early body-limit/origin failures are compact errors. Unexpected failures return a generic internal error, not a traceback.

| HTTP | Code examples | Action |
|---|---|---|
| 400 | unsafe_url, host_not_allowed, capability_unsupported, model_not_found, invalid_reset | Fix configuration/request |
| 401 | unauthenticated, invalid_credentials, invalid_api_key | Reauthenticate or replace key |
| 403 | forbidden, csrf_failed, origin_forbidden, insufficient_scope, provider_forbidden | Correct permissions/origin/token |
| 404 | not_found, user_not_found | Check resource and tenant |
| 409 | registration_failed, provider_not_connected | Resolve account/connection state |
| 413 | body_too_large | Keep request under 256 KiB |
| 422 | validation_error | Follow request schema |
| 429 | rate_limited, quota_exceeded, provider_rate_limited | Reduce request rate or increase authorized budget |
| 502 | provider_auth_failed, provider_error, provider_unavailable, invalid_provider_response, provider_response_too_large, stream_interrupted, dns_failed | Check provider configuration/availability |
| 504 | provider_timeout | Retry only when appropriate |

There is no automatic retry/fallback of completions, avoiding accidental duplicate provider charges.

## Management endpoints

| Endpoint | Methods | Minimum role |
|---|---|---|
| `/api/auth/me` | GET | Any member |
| `/api/providers` | GET / POST | Member / administrator |
| `/api/providers/{id}/validate` | POST | Administrator |
| `/api/providers/{id}` | DELETE (disable, erase secret) | Administrator |
| `/api/keys` | GET / POST | Member / developer |
| `/api/keys/{id}` | DELETE | Key owner or administrator |
| `/api/keys/{id}/rotate` | POST | Key owner or administrator |
| `/api/usage?days=30&provider_id=…` | GET | Member |
| `/api/audit` | GET | Administrator |
| `/api/members` | GET / POST (assign or update role) | Member / organization owner |
| `/api/members/{user_id}` | DELETE | Organization owner |
| `/api/organizations` | GET | Member, own memberships only |
| `/api/organizations/{id}/switch` | POST | Member of selected organization |
| `/api/settings` | PUT | Administrator |
| `/api/system` | GET | Member |

Owner includes administrator permissions. Developers cannot manage providers. A viewer can inspect organization providers, operational reports and membership, but cannot mutate resources or use gateway keys. Existing users must register before an owner assigns them; no email invitations are sent. Owner membership cannot be removed or demoted through the member endpoint.

Provider creation accepts `{name, kind, base_url, api_key}`; `kind` is `mock`, `openai`, or `openai-compatible`. Official OpenAI fixes the endpoint to `https://api.openai.com/v1`. Compatible endpoints must already be allowlisted. Creation does **not** mark the connection as successful: call validate separately.

Key creation accepts `{name, provider_id?, scopes?, rpm?, request_limit?, expires_days?}`. Defaults: chat/models, 60/min, 10,000 lifetime calls, 90 days. Rotation preserves counters, expiry and ownership. Store its returned `key` once.

Settings accepts only `{app_name, accent}` with a six-digit hex color. There is no arbitrary CSS, remote logo, domain, or secret write interface.

## Analytics semantics

Reports use the latest 10,000 matching completion records within 1–365 days and return up to 100 recent rows. `truncated` signals the cap. Counts exclude rejected pre-adapter requests; key admission counters therefore need not equal completion report counts. `reported_tokens` is null if no upstream supplied total tokens. `usage_reporting_requests` identifies how many requests supplied totals. Latency includes the full streaming duration; errors and cancelled streams are separate failed records. JSON export exports this bounded report, not all database history.

## SDKs

Python:
```sh
pip install ./packages/sdk-python
```
```python
from uag_client import Gateway
with Gateway("https://gateway.example.com/v1", api_key) as gateway:
    model = gateway.models()["data"][0]["id"]
    response = gateway.complete(model, [{"role": "user", "content": "Hello"}])
    for event in gateway.stream(model, [{"role": "user", "content": "Hello"}]):
        print(event["choices"][0]["delta"].get("content", ""), end="")
```

TypeScript (native fetch, Node 22 or a modern browser; prefer server-side use):
```sh
npm ci
npm --prefix packages/sdk-typescript run build
```
```ts
import { Gateway } from './packages/sdk-typescript/dist/index.js';
const gateway = new Gateway('https://gateway.example.com/v1', apiKey);
const { data } = await gateway.models();
for await (const chunk of gateway.stream(data[0].id, [{ role: 'user', content: 'Hello' }])) {
  process.stdout.write(chunk.choices[0]?.delta.content ?? '');
}
```

Clients raise typed gateway errors and detect interrupted streams. Python is synchronous; TypeScript streaming accepts an AbortSignal. These packages have not been published to public registries.
