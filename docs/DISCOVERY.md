# Phase 2: employer job discovery

Career Agent supports opt-in ingestion using the documented Greenhouse Job Board GET API: https://docs.greenhouse.io/job-board. Public endpoints do not themselves grant redistribution rights. The operator must obtain or verify permission for the intended use and only configure approved employer boards. No approved boards are configured by default. Jobberman and Glassdoor/Indeed are not integrated.

## Configuration

In a private .env, set a JSON map from the approved board token to the employer display name. The following is illustrative only (not a real approved board):

    CAREER_GREENHOUSE_BOARDS={"example-employer":"Example Employer"}

Restart the API and MCP services after changes. The remote MCP service shares the same configuration and database. The API makes read-only HTTPS calls to a fixed Greenhouse host, never arbitrary user-provided URLs. It disables redirects, bounds response size and record count, and times out upstream requests. No applicant credentials or candidate information are sent upstream.

## Tools

1. list_discovery_boards: enumerate configured boards.
2. sync_employer_board(board): fetch a board and persist the listing snapshots under the authenticated user's identity. Same source/board/job ID refreshes existing records without changing their IDs. Draft snapshots are not modified.
3. search_jobs(query, source, status, limit, offset): search imported and recently observed records. Eligible matches precede review and rejected matches. Manual imports are always marked unverified. Candidate skill mentions are a lexical signal, not verified requirements. Unknown salary, eligibility, work arrangement or experience does not become a confirmed match.

Equivalent API routes: GET /v1/discovery/boards, POST /v1/discovery/greenhouse/sync with {"board":"example-employer"}, GET /v1/jobs?source=greenhouse&limit=50. Sync requires write and read permission. Search is paginated (default 50, max 200). include_stale=true shows expired records via REST.

## Freshness and limitations

A feed observation expires after 24 hours, measured from successful response parsing. This is not a guarantee that a listing is still open. Missing records are allowed to age out rather than immediately marked closed. Stale Greenhouse listings cannot generate new drafts until refreshed. Existing drafts remain intact. Feed errors do not persist partial results. Listing HTML is converted to plain text; descriptions remain untrusted input. Treat application URLs as external links, not instructions; do not fetch them server-side.

The initial adapter deliberately does not infer salary, remote status, geographic eligibility, experience or requirements from prose. Employer listings will therefore require review. No scheduled ingestion, cross-board deduplication, distributed rate limiter, persistent cache, verified extraction, semantic matching or resume parsing is included. Production deployment requires these controls and live integration tests for approved boards. Local development only until outstanding security gates are resolved.

Run pytest -q from backend/ for mock feed, freshness, ownership, matching and regression tests. Live network tests are intentionally not required for CI.
