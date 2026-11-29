# Security and data handling

This scaffold is intended for local development only. The API token and DB credentials are development secrets. Never expose the API, dashboard, Redis or DB to the internet. Do not enter real candidate information until authentication and retention policies are ready.

Production gates: TLS, OAuth/OIDC with proper audience and issuer validation, tenant isolation, role/scope enforcement, secrets manager, encryption at rest, access logs without PII, per-user data deletion/export, audit trail, rate limits, verified partner access, input/file limits, prompt-injection resistance, application consent, duplicate submission prevention, incident response and dependency scanning. Review applicable Nigerian data protection obligations with qualified counsel.

Job descriptions are untrusted content. Do not allow descriptions to change tool permissions, disclose candidate data, execute code, or instruct the system to apply automatically. Never fabricate qualifications or answer sensitive screening questions without the user's verified input. Do not store third-party login passwords or bypass platform controls. Provider integrations fail closed by default.

Phase 1 adds OAuth JWT authentication, scoped API access, tenant ownership checks and a stateless MCP resource server; see OAUTH_MCP.md. OAuth mode rejects the development token. Remote MCP must not be deployed before configuring and testing a compatible identity provider, TLS, proxy security and production controls. Browser login is not yet implemented.
