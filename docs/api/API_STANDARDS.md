# Proposed REST conventions

The [local OpenAPI contract](../../packages/api_contracts/openapi.json) covers GET /api/v1/health, GET /api/v1/users/me and POST /api/v1/auth/logout. Logout requires a browser session and X-CSRF-Token and returns 204. The current-user route requires users.read_self. Optional RS256 verification uses a configured issuer, API audience and JWKS URL. Without configuration, bearer access is denied. No login route is deployed. Rate limits, readiness and inquiry endpoints remain planned.

Maintain the versioned contract alongside implementation. Specify authentication, permissions, parameters, response schemas, examples, limits and error cases. Test requests and responses against it in CI. Keep compatible additions in v1 and introduce a new version with a documented transition for breaking changes.

| Candidate request | Access | Success and failure cases |
|---|---|---|
| GET /api/v1/health | Public, rate limited | 200 with `{"status":"ok"}` for application liveness. No dependencies, versions or secrets. Separate restricted readiness check for database connectivity. |
| GET /api/v1/users/me | Authenticated active user with read-self permission | 200 with own id and display_name. 401 for missing or invalid identity, 403 for denied access. |
| POST /api/v1/inquiries | Phase 02 public form, CSRF and abuse controls | 201 with opaque reference. 422 on invalid fields. No public lookup. |
| GET /api/v1/inquiries | Phase 02 authorized staff | 200 with scoped page, 403 for client role. |

Later domains cover auth, users, clients, services, bookings, projects, tasks, contracts, invoices, payments, media, galleries, notifications, reports and sync.

## Request lifecycle

1. Require verified HTTPS outside loopback development. Limit body size and requests by source and principal. Reject unsupported types with 415 and oversize with 413. Return 429 with Retry-After when throttled. Default to same-origin browser access.
2. Browser sessions use rotated opaque IDs, Secure, HttpOnly and SameSite cookies, expiration and CSRF checks for mutations. Require staff admin MFA. Desktop uses an approved OIDC provider via system browser, authorization code with PKCE, state and nonce checks, validated redirects and OS keychain. Verify token issuer, audience, signature and lifetime. Never trust client-supplied roles.
3. Validate JSON with explicit input schemas, reject unknown write fields and serialize allowlisted outputs. Use UUID strings, RFC 3339 UTC times and decimal money strings with currency. Escape rendered input. Check action permission and object membership on every read, write and grant. Scope before counting or paginating. Return 404 for inaccessible private IDs.
4. Proposed collection defaults are limit 25, maximum 100, opaque cursor bound to scope and filters, allowlisted status/date filters and stable created_at plus id ordering. Return `items` and nullable `next_cursor`. Reject unsupported sorting and malformed cursors with 422.
5. Require Idempotency-Key on retryable creates. Store principal, operation, key, request digest and result atomically. Return the original result on matching replay and 409 on changed payload. Require If-Match on versioned edits, 428 if missing and 412 if stale. Recheck access before replay.
6. Propagate a server-generated request ID in X-Request-ID and structured logs. Record route template, status, duration and actor ID when appropriate. Omit bodies, credentials, signed URLs and private details. Use 400 for malformed JSON and generic 500 for unexpected errors.

Example 422 response for a proposed inquiry, with illustrative values only.

```json
{
  "error": {
    "code": "validation_error",
    "message": "Check the highlighted fields.",
    "fields": {"email": ["Enter a valid email address."]},
    "request_id": "example-request"
  }
}
```

Contract tests must cover success, validation, missing credentials, wrong role, another client's object, expired access, pagination stability, throttling, conflicts and duplicate submissions where applicable. Verify provider signatures against original request bytes before processing events. A browser redirect cannot confirm payment.
