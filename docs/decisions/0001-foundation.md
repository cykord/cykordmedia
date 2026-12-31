# ADR 0001 · Application and data boundaries

**Status** — Proposed implementation of the prescribed stack. Owner review pending.

**Context** — Three interfaces update the same commissions. Studio files are large, connectivity varies and clients must see only released work.

**Decision** — Keep domain services in one Flask deployment. Use PostgreSQL transactions for business state, private R2 for selected bytes and local workers for production. Keep server-rendered pages and REST handlers thin. Use one studio initially, explicit user-to-client links and project grants. Propose Pydantic for transport validation and psycopg 3 for PostgreSQL, subject to compatibility review before installation.

**Alternatives considered** — Independent services add deployment and transaction coordination. A full desktop database replica would expose excess records and complicate revocation. Proxying large uploads through web workers would tie request capacity to transfer time.

**Consequences** — Centralized access checks need cross-client tests. Object writes and database commits can fail independently, so pending uploads require verification, reconciliation and cleanup. Offline actions need explicit conflict handling. Revisit tenant boundaries before onboarding a second studio and worker separation when measured load warrants it.
