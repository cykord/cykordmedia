# Cykord Media development

- Read PROJECT_INSTRUCTIONS.md, PROJECT_STATUS.md, PROJECT_PLAN.md and relevant docs first. Inspect affected files and Git status. Preserve user edits. Change PROJECT_INSTRUCTIONS.md only with owner approval.
- Follow the current approved phase. The master's 28-week phase boundaries supersede the overlapping first-month sketch. Present scope, files, dependencies, acceptance checks, risks and compatibility before substantial work. Review each exit gate and get explicit approval before advancing.
- Keep one modular Flask backend on Python 3.12+, SQLAlchemy 2.x, PostgreSQL and Alembic. Use Jinja2, HTML/CSS and JS/jQuery for web. Share services and object authorization. Update OpenAPI and tests for versioned /api/v1/ changes. Use reviewed migrations only.
- Keep PySide6 Qt Widgets/QSS separate from HTTPX services, SQLite and Qt workers. No slow I/O on the UI thread or direct desktop access to production PostgreSQL. Use OS credential storage. Protect originals and backups. Upload approved exports directly with scoped, expiring authorization.
- Enforce least privilege, verified TLS, session/CSRF protections, input validation and audit trails. Keep secrets, private media and real client data out of Git, logs and tests. Verify payment events and deduplicate financial writes. Never store card data.
- Use typed modular Python, Ruff and pytest with isolated databases and explicit integration doubles. Report actual checks, failures, setup, limitations and next steps. Update status, changelog and affected docs. Record architecture decisions and seek approval for stack changes.
- Follow PROJECT_INSTRUCTIONS.md section 18 and docs/decisions/0003-branching-and-deployment.md. Use main only for production, develop for integration and staging, and feature/*, release/* and hotfix/* for scoped work. Preserve the approved transition and deployment gates.
- No automatic commits, pushes, merges, destructive actions, paid resources, production changes or deployments without authorization. Never bypass a security control to make a check pass.

## Credit-efficient development for all remaining phases

- Use medium reasoning by default. Reserve high reasoning for security-sensitive work.
- Use project documentation for continuity. After the required project review, inspect only relevant files and sections. Keep updates and tool output concise.
- Prefer CLI or API operations over browser automation. Batch related changes and CI runs, and avoid frequent polling while jobs are queued.
- Run focused tests during development and full regression tests at milestone completion. Reuse valid evidence for unchanged work. Repeat checks when changes affect their results.
- Update documentation at milestones and when decisions or blockers change. Avoid unnecessary reports, screenshots and generated artifacts.
- Use subagents only when the owner requests them. Preserve all security requirements, acceptance checks and approval gates.
