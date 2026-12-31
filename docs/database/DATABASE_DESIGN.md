# Logical PostgreSQL design · review draft

The approved [local migration](../../apps/web/migrations/versions/0001_identity.py) implements identity.users, roles, permissions, user_roles, role_permissions, sessions and system.audit_logs. Users are inactive by default. The remaining model is proposed. This model assumes one studio. Each diagram uses unqualified table names. The catalog assigns schemas and adds key attributes. Read a solid pair of bars as exactly one, a circle and bar as zero or one, and a circle and fork as zero or many. Child rows carry the parent's foreign key unless a link is explicitly optional. Review each slice before writing its migration.

## Access, sales and production

```mermaid
erDiagram
  users ||--o{ sessions : opens
  users ||--o{ user_roles : holds
  roles ||--o{ user_roles : assigned
  roles ||--o{ role_permissions : allows
  permissions ||--o{ role_permissions : defines
  clients ||--o{ contacts : has
  users |o--o{ contacts : claims
  contacts ||--o{ project_grants : receives
  projects ||--o{ project_grants : scopes
  leads |o--o{ inquiries : groups
  clients |o--o{ leads : converts
  inquiries |o--o{ communications : starts
  contacts |o--o{ communications : exchanges
  services ||--o{ packages : offers
  services |o--o{ inquiries : interests
  inquiries |o--o{ bookings : prompts
  clients ||--o{ bookings : requests
  packages ||--o{ bookings : prices
  bookings ||--o{ reservations : occupies
  resources ||--o{ reservations : reserved
  resources ||--o{ availability : defines
  bookings ||--o| projects : creates
  projects ||--o{ project_milestones : tracks
  projects ||--o{ project_tasks : contains
  project_milestones |o--o{ project_tasks : groups
  users |o--o{ project_tasks : owns
  users ||--o{ project_assignments : works
  projects ||--o{ project_assignments : assigns
```

| Schema | Tables and main attributes | Integrity rules |
|---|---|---|
| identity | users (issuer, subject, display_name, status), sessions (token_digest, expires_at, revoked_at), roles and permissions (code), user_roles, role_permissions | Unique issuer/subject, session digest, codes and each join pair. No plaintext tokens. |
| crm | clients (name, status), contacts (email, verified_at, user_id optional), leads (stage, owner_user_id, converted_client_id), inquiries (kind, name, email, desired_date, message, status), communications (direction, channel, body, sent_at) | An anonymous inquiry needs no login. Link to a lead during triage. Require a contact or inquiry for correspondence. Email alone never grants access. |
| booking | services (slug, name), packages (version, price, currency, terms), bookings (start_at, end_at, timezone, status, price_snapshot), resources (kind, staff_user_id optional), availability and reservations (time_range, status, hold_expiry where relevant) | Unique service slug and package revision per service and package code. End after start. Transactionally reject overlapping active reservations per resource with a PostgreSQL exclusion constraint. Explicitly expire old holds. |
| production | projects (booking_id, stage, due_at), project_milestones (title, due_at), project_tasks (title, status, assignee_id, due_at), project_assignments (role), project_grants (contact_id, project_id, scope, expires_at, revoked_at) | Unique booking per project and unique assignment pair. Enforce milestone and task belong to same project. Check contact's client against booking client and require active scoped grants. |

## Proposals, signatures and money

```mermaid
erDiagram
  bookings ||--o{ proposals : quotes
  proposals ||--o{ proposal_items : details
  proposals |o--o{ contracts : informs
  bookings ||--o{ contracts : governs
  contract_templates ||--o{ contracts : renders
  contracts ||--o{ contract_signatures : requires
  contacts ||--o{ contract_signatures : signs
  bookings ||--o{ invoices : billed
  invoices ||--o{ invoice_items : contains
  invoices ||--o{ payments : settles
  payments ||--o{ refunds : reverses
  provider_events ||--o{ event_effects : records
```

| Schema | Tables and main attributes | Integrity rules |
|---|---|---|
| documents | proposals (revision, expires_at, status, currency), proposal_items (position, description, quantity, unit_price), contract_templates (code, version, body), contracts (revision, rendered_key, digest, signed_key, status, expires_at), contract_signatures (provider_request_id, signer, signed_at, evidence_key) | Unique template code/version, proposal and contract revisions per booking, signer per revision and provider request/signer pair. Freeze sent snapshots. A new version needs fresh signatures. Match proposal and signers to booking client. |
| billing | invoices (number, kind, currency, issued_at, due_at, status, total), invoice_items (position, description, quantity, unit_price, discount, tax), payments (provider_payment_id, amount, currency, status, settled_at), refunds (provider_refund_id, amount, currency, status) | Unique invoice number, line position per invoice and provider IDs. Positive payment/refund amounts, matching currencies, nonnegative line totals. Each payment belongs to one invoice. Deposits can be partial payments. |
| system | provider_events (provider, external_id, digest, received_at, state), event_effects (event_id, payment_id, refund_id, signature_id, action) | Unique provider/event pair. Each effect references exactly one target by FK. Keep a unique action per event and target. Record verified events only. |

A draft booking can exist before confirmation. Give invited contacts explicit booking-level access via booking_grants (booking_id, contact_id, scope, expiry, revoked_at, unique active scope per pair) in booking. Project grants govern subsequent production access independently.

```mermaid
erDiagram
  bookings ||--o{ booking_grants : scopes
  contacts ||--o{ booking_grants : receives
  payments |o--o{ event_effects : affected
  refunds |o--o{ event_effects : affected
  contract_signatures |o--o{ event_effects : affected
```

Lock the invoice and affected payment when reconciling. Deduplicate provider events and settlement IDs, validate amount and currency, cap total refunds at settled payment, record the effect and audit in one transaction. Derive balance from issued total minus settled payments plus successful refunds, with credit adjustments subject to policy review. Reconcile out-of-order events before changing state. Never store card data.

## Media, publishing and operations

```mermaid
erDiagram
  projects ||--o{ media_assets : owns
  media_assets ||--o{ media_versions : revises
  media_versions ||--o{ uploads : transfers
  uploads ||--o{ upload_parts : resumes
  projects ||--o{ galleries : groups
  galleries ||--o{ gallery_items : displays
  media_versions ||--o{ gallery_items : pins
  gallery_items ||--o{ proof_selections : selected
  users ||--o{ proof_selections : chooses
  media_versions ||--o{ review_comments : anchors
  users ||--o{ review_comments : writes
  media_versions ||--o{ deliverables : releases
  users ||--o{ deliverables : authorizes
  portfolio_collections ||--o{ portfolio_items : curates
  media_versions ||--o{ portfolio_items : derives
  users ||--o{ notifications : receives
  users |o--o{ audit_logs : acts
  users ||--o{ sync_operations : submits
  background_jobs ||--o{ job_runs : attempts
  users |o--o{ idempotency_keys : scopes
```

| Schema | Tables and main attributes | Integrity rules |
|---|---|---|
| media | media_assets (kind, checksum, metadata), media_versions (revision, object_key, bytes, checksum, duration_ms, state), uploads (provider_upload_id, state, expires_at), upload_parts (part_number, receipt) | Unique asset/revision, private key and upload/part pair. Check size and digest before release. Index project/checksum for duplicate review. |
| media | galleries (title, state, expires_at), gallery_items (position, version_id), proof_selections (selected_at), review_comments (time_ms, body, kind, status), deliverables (approved_by, released_at, expires_at) | Unique gallery/version and user/item pairs. Enforce same project. Validate time against pinned version duration. Revision requests and approvals are typed review entries. Require download permission even after release. |
| content | pages (slug, revision, title, body, SEO fields), testimonials (quote, consent_at), portfolio_collections (slug, title), portfolio_items (public_derivative_key, rights_reference, position) | Track publication state and publisher FK to users. Unique page slug/revision, one live revision per slug. Block publishing without rights. Never expose private keys. |
| system | notifications (kind, message, read_at), audit_logs (actor, action, target_type, target_id, request_id, occurred_at), background_jobs (kind, dedupe_key, status, next_run_at), job_runs (attempt, outcome) | Append-only redacted audit history with immutable target reference. Unique job key and job/attempt pair. Index unread by recipient and due work by status/time. |
| system | sync_operations (device_id, operation_id, base_version, outcome), idempotency_keys (scope, operation, key, request_digest, result_ref, expires_at) | Unique actor/device/operation and scope/operation/key. Anonymous scope must be bound to a trusted request context. Recheck access on replay. |

## Shared constraints and rollout

- Use plural snake_case names, UUID primary keys, explicit indexed foreign keys, created_at and updated_at as UTC timestamptz. Use checked status transitions, row_version for concurrent edits and matching composite keys for parent consistency. Restrict deletion of referenced business records. Revoke or archive instead. Review retention before enabling erasure.
- Store exact numeric quantities and amounts with explicit ISO currency on financial aggregates and provider transactions. Lines inherit parent currency. Confirm precision and rounding before billing migrations. Index inquiries by status and creation, bookings by client and start, tasks by assignee and due date, audit records by target and time.
- Phase 01 reviews only identity and audit. Phase 02 adds content and standalone inquiries. Add client, service and project links in 03 with staged backfills. Phase 04 introduces documents, billing and verified events. Add media tables and portfolio source links in 05–06. Add cloud sync and jobs in 07. Introduce shared idempotency and notifications with their first consumer. Test Alembic upgrades, rollback or forward repair and integrity failures in isolation.
- Desktop SQLite stores scoped cached projections, cursor, pending operations with base version, attempts and next retry, and a distinct transfer queue with source fingerprint and part receipts. Local paths stay local. Never treat cache or queue state as proof of payment, signature or authorization.
