# Architecture

```mermaid
flowchart TD
  L[Local MCP client] --> M[stdio MCP bridge]
  M --> A[FastAPI]
  W[Read-only Next.js dashboard] --> A
  A --> P[(PostgreSQL)]
  A --> D[Matching and document services]
  B[Celery Beat] --> R[(Redis)]
  R --> C[Celery worker]
  C --> S[Provider status check]
  A --> G[Provider registry: disabled]
```

MCP is an interface, not the business logic. The API owns validation and persistence. The current local bearer token represents a single development user. Database ownership fields and constraints are scaffolding, not a multi-tenant security implementation. Production requires OAuth identities, per-user scopes, isolation testing and secure remote MCP.

Job discovery currently queries only manually imported records. Unknown country, work arrangement or salary is flagged for review, not inferred. Salary compares monthly values in the same currency; no conversion is attempted. Score = 70% exact normalized skills overlap + 30% experience coverage, with hard exclusions overriding score. A draft never asserts missing skills. External submissions always return conflict. The draft snapshot cannot be modified through the public API.

## Future boundaries

Separate interfaces for authorised discovery, application submission and receipt reconciliation; asynchronous per-user orchestration; transactional idempotency and an outbox; encrypted resume object storage; evidence-linked generation and evaluation; job source attribution and freshness checks. Avoid introducing unnecessary services before validating demand.
