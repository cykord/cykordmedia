# Proposed studio workflows

## Who can do what

Start with deny-by-default permissions. Combine roles only by explicit assignment. Check active identity, action, client relationship and object scope on the server. Record grants, revocations, publication, financial changes and downloads in the audit trail.

| Actor | Permitted scope | Boundary |
|---|---|---|
| Visitor | Read published pages and submit an inquiry | No saved record lookup |
| Client | Manage own profile, request bookings and use granted booking or project features | Verified contact plus specific grant. Sign only as designated signer. No other contacts' private data. |
| Coordinator | Assigned leads, communications, scheduling, proposals, project creation and invitations | Cannot refund, change roles or release media by default |
| Photographer or editor | Assigned projects, tasks, local processing and draft uploads | Cannot publish or view financial data by default |
| Publisher | Approve selected gallery versions, releases and consent-cleared public content | Private work never becomes public automatically |
| Finance | Assigned invoices, payment reconciliation and authorized refunds | Cannot edit executed contracts or grant roles |
| Administrator | Manage staff access, settings and audit review with MFA | Business actions still require explicit permissions |

## From first contact to delivery

```mermaid
flowchart TD
  Inquiry[Inquiry received] --> Triage{Qualified?}
  Triage -->|No| Close[Record decline or follow-up]
  Triage -->|Yes| Draft[Client and draft booking]
  Draft --> Offer[Send versioned proposal]
  Offer -->|Changes| Draft
  Offer -->|Accepted| Terms[Collect required signatures and deposit]
  Terms --> Check{Terms met and slot available?}
  Check -->|No| Review[Staff review or reschedule]
  Check -->|Yes| Confirm[Confirm booking and create project]
  Confirm --> Produce[Import and edit locally]
  Produce --> Proof[Publish verified proof version]
  Proof -->|Revision| Produce
  Proof -->|Approved| Release[Authorize final downloads]
  Release --> Archive[Reconcile and archive]
```

1. **Inquiry.** Validate kind, name, email, service if supplied, preferred date and message. Apply abuse limits and deduplicate retries. Show a reference after commit. On failure retain safe form fields and explain retry. Staff qualify, link an existing client after verification or create one, and record communication history.
2. **Scheduling.** Capture the requested timezone, resource, package snapshot and provisional slot. Check for overlap under transaction. Staff may confirm manually in Phase 03. Once commercial rules apply, require verified prerequisites. Expired holds, duplicate confirmation or a lost slot after payment require reconciliation before further charges. Cancellations release reservations and preserve history.
3. **Client access.** Registration verifies identity without granting business records. Redeem a short-lived single-use invitation for the intended contact. Scope booking grants to proposal, signature or billing actions. On confirmation create one project, assign milestones and tasks, and grant project access explicitly. Revocation stops new requests and links. Existing signed links remain a risk until expiry.
4. **Commercial documents.** Staff issue a dated proposal with line items. On acceptance render a reviewed contract template to an immutable PDF revision. Track expiry, reminders and evidence. A declined or expired revision returns to staff. Issue the invoice, redirect to hosted payment collection and display pending until verified reconciliation. Invalid events have no effect. Record partial payments and refunds independently. Notify only after commit.
5. **Studio production.** Under a configurable storage root, separate active projects, shared assets, archive and temporary work. Give each project independent RAW photo, RAW video, audio, editing, proxy, export, proof, delivery and document folders. Copy without overwriting, checksum, flag duplicates, extract metadata and generate thumbnails or video proxies. Verify independent backups before archiving. Keep source media intact on failure.
6. **Review.** Staff choose exports, request scoped multipart grants, persist completed parts and verify the unchanged source on resume. Cancel or retry safely. Verify remote size, type, checksum and scanning policy before publication. Clients select photos or submit timed comments on a particular cut. Revisions create new versions. Recheck approval, project access and delivery terms for each download. Expired links require fresh authorization.
7. **Offline recovery.** Queue allowed task drafts with operation ID and base version. On reconnect reauthenticate, retry transient failures with bounded exponential backoff and stop on permission denial. A version conflict shows local and remote values for human resolution. Keep financial, signature, access and release actions online.

## Walkthrough for approval

Use two synthetic clients and one staff member. Submit the same inquiry twice with one operation key, qualify it once and attempt two reservations for one time. Confirm only one. Invite client A and verify B cannot see A's invoice, proof, comment or download by direct ID. Replay a payment event, resume a cancelled network transfer, request a cut revision and verify the old approval cannot release a new version. These are acceptance scenarios for later phases.
