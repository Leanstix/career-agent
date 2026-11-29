"""Opt-in OAuth-protected Streamable HTTP MCP resource server."""
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

import anyio
import httpx
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import AnyHttpUrl

from .api import create_app
from .auth import AuthConfig, Authenticator, READ, WRITE
from .schemas import Profile, Job


class Verifier:
    def __init__(self, authenticator):
        self.auth = authenticator

    async def verify_token(self, token: str) -> AccessToken | None:
        principal = await anyio.to_thread.run_sync(self.auth.verify, token)
        if principal is None:
            return None
        return AccessToken(token=token, client_id=principal.client_id,
                           scopes=sorted(principal.scopes), expires_at=principal.expires_at,
                           resource=self.auth.config.resource)


def create_remote_app(database_url=None, *, authenticator=None):
    auth = authenticator or Authenticator(AuthConfig.from_env())
    if auth.config.mode != 'oauth':
        raise RuntimeError('Remote MCP requires CAREER_AUTH_MODE=oauth')
    auth.config.validate()
    api = create_app(database_url, authenticator=auth)
    url = urlsplit(auth.config.resource)
    mcp = FastMCP(
        'Career Agent',
        stateless_http=True,
        json_response=True,
        token_verifier=Verifier(auth),
        auth=AuthSettings(issuer_url=AnyHttpUrl(auth.config.issuer),
                          resource_server_url=AnyHttpUrl(auth.config.resource),
                          required_scopes=[READ, WRITE]),
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[url.netloc],
            allowed_origins=[f'{url.scheme}://{url.netloc}'],
        ),
    )

    async def request(method, path, **kwargs):
        access = get_access_token()
        if access is None:
            raise RuntimeError('Authenticated MCP request required')
        # In-process dispatch to the same resource server, not token forwarding
        # to a third-party service. API repeats authentication and authorization.
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api),
                                     base_url='http://career-internal',
                                     headers={'Authorization': f'Bearer {access.token}'}) as client:
            response = await client.request(method, path, **kwargs)
            if not response.is_success:
                raise RuntimeError(f'Career API request failed ({response.status_code})')
            return response.json()

    @mcp.tool()
    async def provider_status() -> list[dict]:
        """Report configured provider capabilities, not live vacancies."""
        return await request('GET', '/v1/providers')

    @mcp.tool()
    async def save_candidate_profile(profile: Profile) -> dict:
        """Save the authenticated user's confirmed facts and preferences."""
        return await request('PUT', '/v1/profile', json=profile.model_dump(mode='json'))

    @mcp.tool()
    async def import_job(job: Job) -> dict:
        """Import a vacancy supplied by the user or an authorised source."""
        return await request('POST', '/v1/jobs', json=job.model_dump(mode='json'))

    @mcp.tool()
    async def search_jobs(query: str = '', source: str | None = None, status: str | None = None, limit: int = 50, offset: int = 0) -> list[dict]:
        """Search the authenticated user's stored vacancies, including synced feeds."""
        params = {'q': query, 'limit': limit, 'offset': offset}
        if source is not None:
            params['source'] = source
        if status is not None:
            params['status'] = status
        return await request('GET', '/v1/jobs', params=params)

    @mcp.tool()
    async def list_discovery_boards() -> list[dict]:
        """List employer boards explicitly approved by the operator."""
        return await request('GET', '/v1/discovery/boards')

    @mcp.tool()
    async def sync_employer_board(board: str) -> dict:
        """Read and store listings from an approved employer board; never submit applications."""
        return await request('POST', '/v1/discovery/greenhouse/sync', json={'board': board})

    @mcp.tool()
    async def prepare_application(job_id: str) -> dict:
        """Create a draft, not an external submission."""
        return await request('POST', '/v1/applications', json={'job_id': job_id})

    @mcp.tool()
    async def application_history() -> list[dict]:
        """List only the authenticated user's application records."""
        return await request('GET', '/v1/applications')

    app = mcp.streamable_http_app()
    sdk_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(application):
        async with api.router.lifespan_context(api):
            async with sdk_lifespan(application) as state:
                yield state

    app.router.lifespan_context = lifespan
    return app
