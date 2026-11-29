# Implementation milestones

## M0 — Bootstrap
- [x] Git repository and monorepo structure
- [x] API and DB model scaffold
- [x] Local MCP tool facade
- [x] Eligibility matching, duplicate prevention and drafts
- [x] Template résumé and cover letter, PDF/DOCX export
- [x] Docker Compose and CI configuration
- [x] Read-only dashboard, worker and provider status schedule
- [x] Backend SQLite tests
- [ ] Full-stack runtime/CI verification and lockfiles

## M1 — Account and MCP security
- [x] Remote Streamable HTTP MCP resource-server implementation, token verification and metadata
- [ ] Provision compatible OAuth authorization server, verify consent and complete live handshake
- [x] Tenant identities, ownership enforcement, local SQLite isolation tests
- [ ] Alembic migrations and PostgreSQL isolation tests
- [ ] Dashboard authentication, CSRF protection, profile management and deletion/export
- [ ] Connect supported ChatGPT account; test tools and consent flow

## M2 — Discovery and candidate data
- [ ] Jobberman and Glassdoor/Indeed permission and partner API investigation
- [x] Opt-in Greenhouse employer feed adapter, per-user ingestion, freshness TTL, same-board deduplication, provenance, MCP discovery tools
- [ ] Jobberman/Glassdoor adapters after authorisation; cross-source deduplication, distributed rate limiting and scheduled discovery
- [ ] Resume upload with file validation and parsing, evidence confirmation
- [x] Conservative unknown eligibility/experience handling, deterministic ranking and search filters
- [ ] Verified location/salary extraction, salary normalization and semantic search (pgvector)
- [ ] Ranking evaluation dataset and explainability

## M3 — AI documents and workflow
- [ ] Provider-agnostic LLM client, structured output, evidence verification and prompt injection defenses
- [ ] High-quality ATS templates, screening answers with human escalation
- [ ] Approval, versioned snapshots, application state machine and audit events
- [ ] Daily application limits, exclusions, consent and global pause

## M4 — Authorised submissions and tracking
- [ ] Enable only integrations with documented permission and tested contracts
- [ ] Idempotency, rate limits, retries, receipt reconciliation and manual review
- [ ] Recurring per-user jobs and notification preferences
- [ ] Optional email response tracking with least-privilege OAuth

## M5 — Commercial readiness
- [ ] Dashboard onboarding, tracking and analytics
- [ ] Paystack billing and quotas, inference cost controls
- [ ] Privacy review, retention/deletion, monitoring, backups and incident response
- [ ] PostgreSQL integration, MCP protocol, end-to-end browser and security tests
- [ ] Public deployment and ChatGPT distribution review
