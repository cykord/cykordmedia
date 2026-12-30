# Proposed interface design

Use imagery as the focus of public pages and prioritize next actions inside the portal and studio. Brand, copy and imagery await approval. All examples below are sketches with fictional labels.

## Sitemap

- Home → About, Photography, Videography, Services and packages, Pricing, Testimonials, FAQ, Contact, Request a booking, Request a consultation, Client sign-in.
- Photography and Videography → collection → work detail → inquiry with service preselected. Public pages include descriptive titles, metadata, canonical links and approved social links.
- Client sign-in → registration, verification or recovery → dashboard → bookings, projects, proposals, contracts, invoices, galleries, video review, downloads, messages, notifications and profile.
- Staff administration → pages, portfolio, testimonials, services and inquiries. Use draft, preview and permission-checked publication.

## Wireframes

Public home and mobile inquiry

```text
Cykord Media    Photography   Films   Services   Client sign-in
+-------------------------------------------------------------+
|                Featured approved photograph                 |
| Studio introduction                [Explore work]           |
+-------------------------------------------------------------+
[Photography collection]    [Film poster with play control]
Packages and pricing        [Request a booking]
Testimonials                FAQ     Contact     Social links

Mobile
Cykord Media           [Menu]
Request a booking
Service               [    v]
Preferred date        [     ]
Name                  [     ]
Email                 [     ]
Message               [     ]
[Send request]
Availability confirmed separately
```

Client project

```text
My projects / Project A                  Messages   Profile
Editing in progress                      [View timeline]
Next step    Select photographs          [Open proofs]
Proposal     Accepted        Contract    [Review document]
Invoice      Deposit pending             [View invoice]
Proofs       3 selected      Film v2     [Review at 00:42]
Downloads    Awaiting release
```

Studio desktop

```text
[Collapse]   Studio / Projects    [Search projects]   Alerts
Dashboard    [Due today]    [Awaiting review]    [Transfers]
CRM          Status [All v]  Owner [Me v]       [New project]
Calendar     Project       Stage          Due        Owner
Projects     Project A     Editing        Fri        Me
Media        Project B     Proofing       Mon        Me
Billing      ------------------------------------------------
Reports      Upload 2 of 5   [=======   ]   [Pause] [Cancel]
Settings     Online                         [View activity]
```

CRM includes inquiries, leads, clients and communication history. Calendar includes bookings and availability. Projects include milestones, tasks, contracts and assignments. Media includes photo and video imports, transfer queue, galleries and delivery. Billing includes quotes, invoices, deposits and refunds. Settings includes services, storage roots, theme and synchronization. Display only permitted actions.

## Interaction and review checks

- Start with neutral surfaces, high-contrast text, one accent, 8 px spacing increments and 16 px web body text. Use native scalable Qt fonts and QSS light/dark tokens. Pair every status color with text. Verify normal text contrast of at least 4.5 to 1.
- At 360 px use stacked cards and a menu. At 768 px allow two columns. At 1440 px show full navigation. Check keyboard order, visible focus, labeled inputs, inline errors, image alternatives, captions and no horizontal page overflow. Avoid autoplay.
- In Qt collapse the sidebar to labeled icons with accessible names, keep filters and sortable headers, support file picker alongside drag-and-drop and test at 100% and 200% scaling. Reuse confirmation dialogs for consequential actions.
- Every collection needs loading, empty and retry states. Preserve entered data after recoverable failures. Show queued, offline, conflict, denied and expired states separately. Keep progress and cancellation available while workers run. A submitted inquiry shows its reference and the next contact step.
