import time
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from career_agent.api import create_app
from career_agent.auth import AuthConfig, Authenticator
from test_flow import PROFILE, JOB

ISSUER = 'https://identity.example.com'
RESOURCE = 'https://career.example.com/mcp'
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER = rsa.generate_private_key(public_exponent=65537, key_size=2048)
CONFIG = AuthConfig('oauth', 't' * 40, ISSUER, ISSUER + '/jwks', RESOURCE)


def token(sub='alice', scope='career:read career:write', overrides=None, key=KEY, typ='at+jwt'):
    now = int(time.time())
    claims = dict(iss=ISSUER, sub=sub, aud=RESOURCE, iat=now, exp=now+600, client_id='client', scope=scope, jti='jti')
    claims.update(overrides or {})
    return jwt.encode(claims, key, algorithm='RS256', headers={'kid':'test', 'typ':typ})


def headers(value):
    return {'Authorization': f'Bearer {value}'}


@pytest.fixture
def client(tmp_path):
    auth = Authenticator(CONFIG, key_resolver=lambda _: KEY.public_key())
    with TestClient(create_app(f'sqlite:///{tmp_path / "oauth.db"}', authenticator=auth)) as c:
        yield c


@pytest.mark.parametrize('value', [token(overrides={'aud':'wrong'}), token(overrides={'iss':'https://bad.example'}), 
    token(overrides={'exp':1}), token(overrides={'nbf':int(time.time())+3600}), token(key=OTHER),
    token(typ='JWT'), token(sub=''), 't'*40, 'invalid', token(overrides={'client_id':None}),
    token(overrides={'jti':None, 'iat':None})])
def test_invalid_tokens(client,value):
    assert client.get('/v1/me', headers=headers(value)).status_code == 401


def test_scopes(client):
    read = headers(token(scope='career:read'))
    assert client.get('/v1/jobs', headers=read).status_code == 200
    assert client.put('/v1/profile', json=PROFILE, headers=read).status_code == 403
    assert client.post('/v1/jobs', json=JOB, headers=read).status_code == 403
    assert client.post('/v1/applications', json={'job_id':'x'}, headers=read).status_code == 403
    assert client.post('/v1/applications/x/submit', headers=read).status_code == 403
    assert client.get('/v1/me', headers=headers(token(scope='unrelated'))).status_code == 403
    assert client.put('/v1/profile', json=PROFILE, headers=headers(token(scope='career:write'))).status_code == 403


def test_tenant_isolation(client):
    alice, bob = headers(token('alice')), headers(token('bob'))
    assert client.put('/v1/profile', json=PROFILE, headers=alice).status_code == 200
    assert client.get('/v1/profile', headers=bob).status_code == 404
    assert client.put('/v1/profile', json={**PROFILE,'name':'Bob'}, headers=bob).status_code == 200
    assert client.get('/v1/profile', headers=alice).json()['name'] == PROFILE['name']
    aj = client.post('/v1/jobs', json=JOB, headers=alice).json()['id']
    bj = client.post('/v1/jobs', json=JOB, headers=bob).json()['id']
    assert aj != bj
    assert [j['id'] for j in client.get('/v1/jobs', headers=bob).json()] == [bj]
    assert client.post('/v1/applications', json={'job_id':aj}, headers=bob).status_code == 404
    aid = client.post('/v1/applications', json={'job_id':aj}, headers=alice).json()['id']
    assert client.get('/v1/applications', headers=bob).json() == []
    for fmt in ('pdf','docx'):
        assert client.get(f'/v1/applications/{aid}/resume/{fmt}', headers=bob).status_code == 404
    assert client.post(f'/v1/applications/{aid}/submit', headers=bob).status_code == 404
    assert client.post(f'/v1/applications/{aid}/submit', headers=alice).status_code == 409
    assert client.get('/v1/me',headers=alice).json()['owner_id'] == client.get('/v1/me',headers=headers(token('alice',overrides={'client_id':'another'}))).json()['owner_id']


@pytest.mark.parametrize('config', [AuthConfig('invalid'), AuthConfig('local','short'), AuthConfig('oauth'), AuthConfig('oauth', '', ISSUER, 'http://insecure.example/jwks', RESOURCE), AuthConfig('oauth','',ISSUER,ISSUER+'/jwks','https://career.example.com/wrong')])
def test_bad_config(config):
    with pytest.raises(RuntimeError):
        config.validate()
