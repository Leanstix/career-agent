# Phase 1: OAuth and remote MCP

Career Agent is an OAuth resource server, not an authorization server. Use a managed or self-hosted OAuth 2.1 identity provider supporting Authorization Code with PKCE, user consent, compatible client registration, RFC 8707 resource indicators, and RFC 9068 RS256 JWT access tokens. Do not use ID tokens, opaque tokens or client-credentials grants. Configure your identity provider to issue these scopes only to authenticated human users for this resource; its subject must be stable and user-specific. No identity provider has yet been provisioned.

## Setup

Set the following variables in a private .env:

    CAREER_AUTH_MODE=oauth
    CAREER_OAUTH_ISSUER=https://identity.example.com
    CAREER_OAUTH_JWKS_URL=https://identity.example.com/jwks
    CAREER_MCP_RESOURCE_URL=https://career.example.com/mcp

These are examples, not real endpoints. The issuer must match the JWT iss claim exactly; the audience must include the exact resource URL. Configure the provider's access-token profile to include typ at+jwt, kid, sub, aud, exp, iat, iss, client_id, scope and jti. Only RS256 is supported. Scope names are career:read and career:write. Access tokens are checked against the provider's published keys; the server does not issue refresh tokens or revoke them. Use short-lived access tokens and manage sessions/revocation in the provider. JWKS is cached for up to 300 seconds.

Start the opt-in service:

    docker compose --profile remote-mcp up --build -d

The remote service binds to host loopback port 8001. Put a TLS reverse proxy in front of it, preserving the public Host header and proxying /mcp and /.well-known/oauth-protected-resource/mcp without rewriting either path. Do not expose the development dashboard or API publicly. The MCP host and Origin allowlist is derived from the configured resource URL. Configure proxy request size, rate limits and timeouts before deployment. The authorization server must publish its own discovery metadata; verify the client's registration and callback configuration.

The MCP SDK advertises both required scopes in protected resource metadata and challenges unauthenticated requests with WWW-Authenticate. A supported ChatGPT account can be configured with the public HTTPS MCP URL once the authorization server, reverse proxy and client registration are ready. Both scopes are required for this initial remote connector; the API separately enforces read and write scopes. The six tools support drafts only. Actual ChatGPT linking has not been tested.

## Isolation and limitations

The tenant key is a SHA-256 digest of the exact issuer and authenticated subject. A caller cannot supply an owner ID. Every current profile, job, draft and résumé endpoint checks ownership; access to another owner's record returns 404. Duplicate constraints remain scoped by owner. Local dev mode remains available for compatibility, and the local token is ignored in OAuth mode. Local records are NOT transferred to an OAuth user automatically. Remote MCP uses stateless HTTP and calls the same API in-process, preserving per-request identity; no external token forwarding or shared credentials.

The dashboard is deliberately unavailable in OAuth mode pending browser login/session and CSRF implementation. The database schema is unchanged; Alembic, deletion/export, production rate limits, audit logging, identity-provider setup, live OAuth flow and PostgreSQL isolation tests remain outstanding. Do not treat this milestone as production readiness.

## Verification

Run pip install -e './backend[dev]' and pytest -q from backend/. Tests cover RSA token claims/signatures, invalid scopes, cross-tenant draft/document access, local-mode compatibility, MCP metadata and handshake, and MCP tool isolation. MCP tests require the SDK to be installed and must pass before merge.
