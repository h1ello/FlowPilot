# Changelog

## Unreleased

- Refined the support workbench layout, ticket and review surfaces, responsive
  navigation, cobalt/light palette, and evaluation metrics. Added a live-data workflow breakdown and
  preserved local approval and connector controls.

- Added offline per-workspace SQLite backup, integrity verification and restore
  to a new isolated directory, with pending-review and duplicate-delivery
  regression tests.

## 0.3.0-rc.1 - 2026-12-16

- Added a Linux Compose stack with TLS, two app processes, Prometheus
  alert rules and a container smoke test using a local certificate authority.

- Added durable queue workers, admission limits, private Prometheus metrics
  and a repeatable offline concurrency exercise.

- Added tenant-specific Odoo 19 read operations and explicit post-approval
  Feishu delivery. Both adapters are disabled unless configured.

- Added local latent semantic vectors, hybrid ranking and comparative evaluation.

## 0.2.0 - 2026-12-16

### Added

- Added durable dispatch leases, an idempotent receiver, interrupted-run
  reconciliation and a dry-run-first retention command.

- Added local account provisioning, tenant databases and reviewer attribution.

- Added a separate document holdout evaluation with ranked evidence.

## 0.1.0 - 2026-12-16

### Added

- Added Windows and Ubuntu CI, package audits and trace privacy checks.

- Expanded offline scenarios and exposed retrieval, delivery and approval metrics in JSON and Markdown.

- Added the local Chinese review workbench with origin checks and CSRF protection.

- Added ticket-scoped order and account lookups and reviewed mock escalations.

- Ranked 24 Markdown articles with bilingual BM25 and added independent retrieval checks.

- Added SQLite checkpoints, resumable reviews, duplicate-call protection and a transactional outbox.

- Added a capped DeepSeek integration check and per-turn usage metadata.

## 0.1.0rc1 - 2026-12-16

### Fixed

- Require HTTPS for remote LLM endpoints and reject invalid ports, embedded
  credentials, query strings, and fragments without exposing the URL in errors.
- Close internally created SDK clients on context exit, including exceptional
  exits. Repeated closes are safe and injected clients remain open.

### Added

- Offline regression report for task success, tool selection and approval violations.
- LangGraph ticket workflow with source checks, review interrupts, and a simulated outbox.
- Bilingual passage retrieval and a read-only status server with MCP discovery.
- Bounded function calling with argument validation and tool observations.
- Synchronous OpenAI-compatible chat client with DeepSeek defaults, structured
  responses, optional token usage, and sanitized provider errors.
- Environment configuration, a live customer support example, and offline SDK tests.
- Python package with a minimal `python -m flowpilot` installation check.
- Conda setup, editable installation, pytest smoke tests, and Ruff checks.
- Example configuration, Git ignore rules, project guide, and roadmap.
