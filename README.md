# Career Agent

An open-source, Nigeria-first career automation platform with a Model Context Protocol (MCP) interface and standalone dashboard. Career Agent aims to help job seekers discover relevant opportunities, tailor truthful applications, and track submissions.

**Development preview (0.1.0):** this is a local, single-user bootstrap, not a production service or public ChatGPT integration. Live job-board discovery and submission are disabled pending authorised integrations.

## What works

- FastAPI candidate profile, manual job import and search, deterministic suitability scores and eligibility checks.
- Persistent SQLAlchemy models; PostgreSQL in Compose, SQLite for tests/local development.
- Draft applications with immutable-at-API-level snapshots, duplicate constraints, factual template-based résumé and cover letter generation, PDF and DOCX exports.
- Local stdio MCP tools for the above; provider capability registry; external submission always fails closed.
- Read-only Next.js dashboard; Celery/Redis worker and hourly provider capability check; GitHub Actions CI definition.

## Quick start

Requires Docker Compose v2. From the root:

```bash
git clone https://github.com/Leanstix/career-agent.git
cd career-agent
cp .env.example .env
python -c 'import secrets; print(secrets.token_urlsafe(32))'
# Paste generated secret into CAREER_AGENT_TOKEN in .env; never commit it.
docker compose up --build -d
```

Dashboard: http://localhost:3000. API docs: http://localhost:8000/docs. Both are bound to loopback on the host. The database password is development-only. Never expose this stack publicly.

Import the synthetic example and create a draft using Swagger UI's Authorize button (bearer token), or run:

```bash
set -a; . ./.env; set +a
curl -fsS -X PUT http://localhost:8000/v1/profile \
  -H "Authorization: Bearer $CAREER_AGENT_TOKEN" -H 'Content-Type: application/json' \
  -d @fixtures/profile.json
curl -fsS -X POST http://localhost:8000/v1/jobs \
  -H "Authorization: Bearer $CAREER_AGENT_TOKEN" -H 'Content-Type: application/json' \
  -d @fixtures/job.json
# Copy the returned job id into POST /v1/applications in Swagger UI.
```

## Local MCP client

With Python 3.11+:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e './backend[dev]'
set -a; . ./.env; set +a
export CAREER_AGENT_API_URL=http://127.0.0.1:8000
python -m career_agent.mcp_server
```

Configure a compatible local MCP client to launch that command with the token in its environment (not in source control). Stdio is not a remote ChatGPT connector; remote Streamable HTTP with OAuth is a required next milestone. No autonomous action or live job-board access exists yet.

## Tests

```bash
pip install -e './backend[dev]'
make test
```

Validation at bootstrap: 15 backend tests passed in SQLite, including PDF and DOCX exports. Docker, PostgreSQL, Celery, MCP transport, and Next.js build were not run in the original authoring environment. Dependency ranges are declared; resolve and commit lockfiles before production.

## Next steps

See [architecture](docs/ARCHITECTURE.md), [roadmap](docs/ROADMAP.md) and [security](docs/SECURITY.md). All live provider integrations must be authorised before activation. No scraping or automated application submission is implemented.

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). Licensed under the [MIT License](LICENSE).
