import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from career_agent.api import create_app
from career_agent.auth import Authenticator
from career_agent.matching import match
from career_agent.providers.greenhouse import FeedError, configured_boards, fetch_board, fresh
from career_agent.schemas import Job, Profile
from test_auth import CONFIG, KEY, token, headers
from test_flow import PROFILE, JOB, TOKEN

BOARD = 'example-employer'
ROW = {'id': 123, 'title': 'Backend Engineer', 'absolute_url': 'https://example.com/jobs/123',
       'content': '&lt;p&gt;Python and SQL&lt;/p&gt;&lt;script&gt;evil()&lt;/script&gt;',
       'location': {'name': 'Remote (location restrictions unspecified)'},
       'updated_at': '2026-10-01T10:00:00Z'}


@pytest.fixture
def feed(monkeypatch):
    monkeypatch.setenv('CAREER_GREENHOUSE_BOARDS', json.dumps({BOARD:'Example Employer'}))
    state = {'response': {'jobs':[ROW]}, 'status':200, 'calls':0}

    def handler(request):
        state['calls'] += 1
        assert request.method == 'GET'
        assert request.url.host == 'boards-api.greenhouse.io'
        assert request.url.path == f'/v1/boards/{BOARD}/jobs'
        assert request.url.params['content'] == 'true'
        assert 'authorization' not in request.headers
        return httpx.Response(state['status'], json=state['response'])
    return state, httpx.MockTransport(handler)


@pytest.fixture
def client(tmp_path, feed):
    with TestClient(create_app(f'sqlite:///{tmp_path / "discovery.db"}', TOKEN,
                    greenhouse_transport=feed[1]), headers={'Authorization':f'Bearer {TOKEN}'}) as c:
        yield c


def sync(client, **kwargs):
    return client.post('/v1/discovery/greenhouse/sync', json={'board':BOARD}, **kwargs)


def test_disabled_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv('CAREER_GREENHOUSE_BOARDS', raising=False)
    with TestClient(create_app(f'sqlite:///{tmp_path / "disabled.db"}', TOKEN),
                    headers={'Authorization':f'Bearer {TOKEN}'}) as c:
        assert c.get('/v1/discovery/boards').json() == []
        assert sync(c).status_code == 404
        assert not next(p for p in c.get('/v1/providers').json() if p['name']=='greenhouse')['discovery_enabled']


def test_normalization_and_provenance(client):
    assert client.put('/v1/profile', json=PROFILE).status_code == 200
    assert client.get('/v1/discovery/boards').json() == [{'board':BOARD,'company':'Example Employer'}]
    assert sync(client).json()['created'] == 1
    job = client.get('/v1/jobs').json()[0]
    assert job['source'] == 'greenhouse'
    assert job['external_id'] == BOARD + ':123'
    assert job['description'] == 'Python and SQL'
    assert job['arrangement'] == 'unknown'
    assert job['eligible_countries'] is None and job['min_years'] is None
    assert job['currency'] is None
    assert job['match']['status'] == 'review' and job['match']['score'] == 0
    assert job['match']['mentioned_candidate_skills'] == ['python','sql']
    assert job['freshness'] == 'recently_observed'
    assert job['provenance']['source_updated_at'] == ROW['updated_at']


def test_refresh_and_draft_snapshot(client, feed):
    client.put('/v1/profile', json=PROFILE)
    sync(client)
    original = client.get('/v1/jobs').json()[0]
    draft = client.post('/v1/applications', json={'job_id':original['id']})
    assert draft.status_code == 201
    feed[0]['response'] = {'jobs':[{**ROW,'title':'Updated Engineer'}]}
    assert sync(client).json()['refreshed'] == 1
    updated = client.get('/v1/jobs').json()
    assert len(updated) == 1 and updated[0]['id'] == original['id']
    assert updated[0]['title'] == 'Updated Engineer'
    assert client.get('/v1/applications').json()[0]['snapshot']['job_title'] == ROW['title']


def test_allowlist_and_forged_source(client, feed):
    assert client.post('/v1/discovery/greenhouse/sync',json={'board':'other'}).status_code == 404
    assert client.post('/v1/discovery/greenhouse/sync',json={'board':'../bad'}).status_code == 422
    assert client.post('/v1/discovery/greenhouse/sync',json={'board':'https://localhost'}).status_code == 422
    assert feed[0]['calls'] == 0
    assert client.post('/v1/jobs',json={**JOB,'source':'greenhouse','provenance':{'observed_at':'2099-01-01'}}).status_code == 422


@pytest.mark.parametrize('bad', [
    {'jobs':[ROW, ROW]}, {'jobs':[ROW, {'id':1}]}, {'jobs':None},
    {'jobs':[{**ROW,'absolute_url':'http://example.com'}]},
    {'jobs':[{**ROW,'id':True}]}, {'jobs':[{**ROW,'content':'<script>only script</script>'}]},
])
def test_failed_feed_is_atomic(client, feed, bad):
    feed[0]['response'] = bad
    assert sync(client).status_code == 502
    assert client.get('/v1/jobs').json() == []


def test_upstream_failure_preserves_existing(client, feed):
    assert sync(client).status_code == 200
    original = client.get('/v1/jobs').json()
    feed[0]['status'] = 429
    assert sync(client).status_code == 502
    assert client.get('/v1/jobs').json() == original


def test_redirect_refused(client, feed):
    feed[0]['status'] = 302
    assert sync(client).status_code == 502
    assert feed[0]['calls'] == 1


def test_stale_hidden_and_cannot_draft(client, monkeypatch):
    client.put('/v1/profile', json=PROFILE)
    sync(client)
    jid = client.get('/v1/jobs').json()[0]['id']
    monkeypatch.setattr('career_agent.api.fresh', lambda _: False)
    assert client.get('/v1/jobs').json() == []
    assert client.get('/v1/jobs?include_stale=true').json()[0]['freshness'] == 'stale'
    assert client.post('/v1/applications',json={'job_id':jid}).status_code == 409


def test_filters_and_pagination(client):
    client.put('/v1/profile',json=PROFILE)
    sync(client)
    client.post('/v1/jobs',json=JOB)
    assert len(client.get('/v1/jobs').json()) == 2
    assert client.get('/v1/jobs').json()[0]['match']['status'] == 'eligible'
    assert len(client.get('/v1/jobs?q=engineer+python&source=greenhouse&status=review').json()) == 1
    assert client.get('/v1/jobs?limit=1&offset=1').json()[0]['source'] == 'greenhouse'
    assert client.get('/v1/jobs?limit=201').status_code == 422


def test_oauth_discovery_isolation(tmp_path, feed):
    auth = Authenticator(CONFIG, key_resolver=lambda _: KEY.public_key())
    with TestClient(create_app(f'sqlite:///{tmp_path / "oauth-discovery.db"}',
                    authenticator=auth, greenhouse_transport=feed[1])) as c:
        a, b = headers(token('alice')), headers(token('bob'))
        assert sync(c,headers=headers(token('bob',scope='career:read'))).status_code == 403
        assert sync(c,headers=a).status_code == 200
        assert c.get('/v1/jobs',headers=b).json() == []
        assert sync(c,headers=b).status_code == 200
        assert c.get('/v1/jobs',headers=a).json()[0]['id'] != c.get('/v1/jobs',headers=b).json()[0]['id']


def test_freshness_boundaries():
    now = datetime.now(timezone.utc)
    assert fresh({'observed_at':now.isoformat()}, now)
    assert fresh({'observed_at':(now-timedelta(hours=24)).isoformat()}, now)
    assert not fresh({'observed_at':(now-timedelta(hours=24,seconds=1)).isoformat()}, now)
    assert not fresh({'observed_at':(now+timedelta(seconds=1)).isoformat()}, now)
    assert not fresh(None,now)
    assert not fresh({'observed_at':'2026-10-01'},now)


@pytest.mark.parametrize('value', ['[]','{"../bad":"X"}','{"ok":""}','{"ok":3}','not-json'])
def test_bad_configuration(value):
    with pytest.raises(RuntimeError):
        configured_boards(value)


def test_unknown_experience_not_scored_as_confirmed():
    result = match(Profile(**PROFILE),Job(**{**JOB,'min_years':None}))
    assert result['status'] == 'review'
    assert result['score'] == 70
    assert 'Minimum experience unspecified' in result['reasons']


def test_oversize_feed(monkeypatch):
    monkeypatch.setattr('career_agent.providers.greenhouse.MAX_BYTES', 20)
    transport = httpx.MockTransport(lambda r:httpx.Response(200,json={'jobs':[ROW]}))
    with pytest.raises(FeedError):
        fetch_board(BOARD,'Example Employer',transport=transport)
