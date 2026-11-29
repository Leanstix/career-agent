import pytest
from fastapi.testclient import TestClient
from career_agent.auth import Authenticator, AuthConfig
from career_agent.remote_mcp import create_remote_app
from test_auth import CONFIG, KEY, RESOURCE, token, headers
from test_flow import PROFILE, JOB


@pytest.fixture
def client(tmp_path):
    auth = Authenticator(CONFIG, key_resolver=lambda _: KEY.public_key())
    with TestClient(create_remote_app(f'sqlite:///{tmp_path / "remote.db"}', authenticator=auth),
                    base_url='https://career.example.com') as c:
        yield c


def rpc(client, method, args, value=None):
    request_headers = {'Accept': 'application/json, text/event-stream',
                       'MCP-Protocol-Version': '2025-06-18'}
    if value:
        request_headers.update(headers(value))
    return client.post('/mcp', headers=request_headers,
                       json={'jsonrpc':'2.0','id':1,'method':method,'params':args})


def call(client, name, args, value):
    response = rpc(client, 'tools/call', {'name':name,'arguments':args}, value)
    assert response.status_code == 200, response.text
    result = response.json()['result']
    assert not result.get('isError'), result
    return result


def test_discovery_and_auth(client):
    metadata = client.get('/.well-known/oauth-protected-resource/mcp')
    assert metadata.status_code == 200
    assert metadata.json()['resource'] == RESOURCE
    assert CONFIG.issuer in metadata.json()['authorization_servers'] or CONFIG.issuer + '/' in metadata.json()['authorization_servers']
    unauthorized = rpc(client, 'tools/list', {})
    assert unauthorized.status_code == 401
    assert 'resource_metadata' in unauthorized.headers['www-authenticate']
    assert rpc(client, 'tools/list', {}, 't'*40).status_code == 401
    assert rpc(client, 'tools/list', {}, token(scope='career:read')).status_code == 403
    response = rpc(client, 'initialize', {'protocolVersion':'2025-06-18','capabilities':{},
                                           'clientInfo':{'name':'test','version':'1'}}, token())
    assert response.status_code == 200 and 'result' in response.json()
    tools = rpc(client, 'tools/list', {}, token()).json()['result']['tools']
    assert len(tools) == 8
    assert {'list_discovery_boards', 'sync_employer_board'} <= {tool['name'] for tool in tools}


def test_mcp_isolation(client):
    alice, bob = token('alice'), token('bob')
    call(client, 'save_candidate_profile', {'profile':PROFILE}, alice)
    call(client, 'save_candidate_profile', {'profile':{**PROFILE,'name':'Bob'}}, bob)
    call(client, 'import_job', {'job':JOB}, alice)
    assert JOB['title'] in str(call(client, 'search_jobs', {}, alice))
    assert JOB['title'] not in str(call(client, 'search_jobs', {}, bob))


def test_local_mode_rejected():
    with pytest.raises(RuntimeError, match='oauth'):
        create_remote_app(authenticator=Authenticator(AuthConfig('local','t'*40)))
