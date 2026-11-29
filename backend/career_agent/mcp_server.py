"""Local stdio MCP bridge; remote OAuth transport intentionally not exposed."""
import os
import httpx
from mcp.server.fastmcp import FastMCP
from .schemas import Profile, Job

mcp = FastMCP('Career Agent')

def request(method, path, **kwargs):
    token = os.environ['CAREER_AGENT_TOKEN']
    url = os.environ.get('CAREER_AGENT_API_URL', 'http://127.0.0.1:8000')
    with httpx.Client(base_url=url, headers={'Authorization': f'Bearer {token}'}, timeout=30) as client:
        response = client.request(method, path, **kwargs)
        response.raise_for_status()
        return response.json()

@mcp.tool()
def provider_status() -> list[dict]:
    """Report which external provider integrations are authorised and enabled."""
    return request('GET', '/v1/providers')

@mcp.tool()
def save_candidate_profile(profile: Profile) -> dict:
    """Save the user's confirmed professional facts and preferences only."""
    return request('PUT', '/v1/profile', json=profile.model_dump(mode='json'))

@mcp.tool()
def import_job(job: Job) -> dict:
    """Import a job supplied by the user or from an authorised source; does not scrape sites."""
    return request('POST', '/v1/jobs', json=job.model_dump(mode='json'))

@mcp.tool()
def search_jobs(query: str = '', source: str | None = None, status: str | None = None, limit: int = 50, offset: int = 0) -> list[dict]:
    """Search the user's stored vacancies, including recently synced employer feeds."""
    params = {'q': query, 'limit': limit, 'offset': offset}
    if source is not None:
        params['source'] = source
    if status is not None:
        params['status'] = status
    return request('GET', '/v1/jobs', params=params)

@mcp.tool()
def list_discovery_boards() -> list[dict]:
    """List employer boards explicitly approved by the operator."""
    return request('GET', '/v1/discovery/boards')

@mcp.tool()
def sync_employer_board(board: str) -> dict:
    """Read and store current listings from an approved board; never submit applications."""
    return request('POST', '/v1/discovery/greenhouse/sync', json={'board': board})

@mcp.tool()
def prepare_application(job_id: str) -> dict:
    """Create a draft based on verified candidate facts; does not submit anything."""
    return request('POST', '/v1/applications', json={'job_id': job_id})

@mcp.tool()
def application_history() -> list[dict]:
    """List saved local drafts and application records."""
    return request('GET', '/v1/applications')

if __name__ == '__main__':
    mcp.run(transport='stdio')
