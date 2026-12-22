# Webhooks & REST API (NimbusDesk Developer Guide)

## Outbound webhooks
Register endpoints under Settings → Developer → Webhooks. Each endpoint has a signing secret (whsec_...) that can be rotated. During rotation the previous secret remains valid for 24 hours, after which only the new secret signs deliveries.

Deliveries include:
- X-Nimbus-Signature: t=<unix timestamp>,v1=<hex digest>
- X-Nimbus-Event: event type
- X-Nimbus-Delivery: unique delivery ID

The signature is HMAC-SHA256 over the string `<timestamp>.<raw request body>` using the signing secret. Receivers must compute the digest over the raw request body bytes, before JSON parsing or middleware that rewrites the payload. A signature mismatch should be answered with 401. Deliveries that receive non-2xx responses are retried with exponential backoff for 24 hours and can be replayed manually from Settings → Developer → Webhook delivery logs, either individually or all failed deliveries for an endpoint.

## REST API authentication
Create API keys under Settings → API keys. Keys inherit the workspace plan entitlements. Plan changes can take up to 10 minutes to propagate to existing keys; rotating/creating a new key forces immediate entitlement refresh. Send the key as `Authorization: Bearer nk_live_...`.

## Rate limits and retries
Rate limits are applied per workspace per minute and are listed in response headers:
- X-RateLimit-Limit
- X-RateLimit-Remaining
- X-RateLimit-Reset
- Retry-After (included on 429 responses)

Clients should honor Retry-After using exponential backoff with jitter and should not retry immediately. Bulk operations should use the /batch endpoints (up to 100 records per request) instead of sending individual requests in parallel. 429 responses return error code rate_limit_exceeded.

## Webhook event types
ticket.created, ticket.updated, conversation.message_added, contact.created, contact.updated, import.completed. Payloads are JSON:API style with a top-level data object and metadata containing event ID and workspace ID.
