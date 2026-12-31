# ADR 0003 · GitHub branching and deployment

**Accepted by the owner on 2026-12-31.** This standard applies to Phase 01 and all later phases. [F13](../../PROJECT_PLAN.md#phase-01-exit-evidence) tracks implementation. Approval of the standard grants no operational permissions.

## Decision

Use two long-lived branches. A single production branch keeps release history traceable. A separate integration branch lets the studio test changes together before selecting a release.

| Branch | Created from | Pull request destination | Deployment authority |
|---|---|---|---|
| `feature/*` | `develop` | `develop` | Local work and CI only |
| `develop` | Reviewed foundation commit at bootstrap | Cut a release branch when ready | Staging after approval |
| `release/*` | Tested `develop` commit | `main` | Approved pre-production validation only |
| `hotfix/*` | `main` | `main` | Isolated emergency validation only |
| `main` | Existing protected branch | Sync released changes back to `develop` by PR | Sole production source, with explicit owner approval |

Do not create a parallel `production` branch. Keep release branches limited to stabilization fixes. After releases and hotfixes, open a sync PR for any changes missing from `develop` and active release branches. Resolve conflicts and rerun CI. Use the same protections for urgent fixes.

## Protection and promotion

- Require pull requests into both long-lived branches. Block direct pushes, force pushes and deletion. Keep bypass lists empty. Require an up-to-date branch and successful `web`, `desktop (macos-latest)` and `desktop (windows-latest)` checks on the proposed commit. Preserve existing stricter controls.
- Ordinary PRs may have zero additional reviewers. Record owner release approval for the exact candidate before merging into `main`. Separately require owner approval for each production deployment. A green check, tag or branch update alone cannot authorize deployment.
- Use separate GitHub environments named `staging` and `production`. Restrict deployment sources to `develop` and `main` respectively. Automate staging only within explicit deployment authorization. Keep production closed until its release milestone. If required controls are unavailable, keep deployment disabled and document the gap.
- Keep credentials scoped to their environment and out of PR jobs. Separate databases, identity configuration, storage and service accounts. Use synthetic data outside production. Validate release candidates in isolation without creating a permanent additional environment. Do not provision production resources or create live secrets for Phase 01.
- Record the reviewed commit, required check results, artifact digest, environment, approver and previous working version. Verify the release artifact matches the tested source. After an authorized merge, tag the exact approved `main` commit as `vMAJOR.MINOR.PATCH`. Never move a published tag. Tag publication requires authorization.
- After deployment, verify health, anonymous denial and an authorized synthetic read. On failure, stop promotion. With rollback approval, restore the prior verified artifact after checking schema compatibility. If there is no prior release, follow the [first-deployment procedure](../runbooks/RECOVERY.md). Handle incompatible schema changes through a reviewed recovery plan. Record the outcome and correct code through a PR.

## Phase 01 transition and proof

1. Review the final foundation candidate and record its exact SHA. After explicit Git authorization, seed `develop` from that reviewed commit. Verify both branch rules before routine integration. The existing foundation and candidate branches are transitional.
2. Inventory the two [staging deployment sources](../runbooks/DIGITALOCEAN_STAGING.md), build contexts and rollback revisions. Keep `deploy/flask-staging` and `deploy/keycloak-staging` intact until equivalent builds from the reviewed source are verified and an authorized cutover succeeds. Record remaining dependencies and retirement decisions. Obtain separate approval before deleting branches.
3. Verify environment restrictions, approval gates and secret separation with a non-deploying rehearsal using placeholders. Check that feature PRs cannot deploy and that production cannot proceed without owner approval. Record unavailable controls as open items.
4. Demonstrate a failing required check blocking a PR into `develop`, then a corrected head passing all three jobs. Reuse valid `main` evidence if unchanged. Trace a sample release and hotfix through review, version selection, rollback and synchronization without publishing a real release. Link sanitized evidence in the [acceptance review](../PHASE_01_REVIEW.md).
