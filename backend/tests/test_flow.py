import pytest
from fastapi.testclient import TestClient
from career_agent.api import create_app
from career_agent.matching import match
from career_agent.schemas import Profile, Job

TOKEN = 't' * 40
PROFILE = dict(name='Example Candidate', headline='Python Developer', country='NG', skills=['Python', 'SQL'],
               experience_years=3, evidence=['Built a reporting API'], min_monthly_salary=500000)
JOB = dict(external_id='example-1', title='Backend Engineer', company='Example Co',
           url='https://example.com/jobs/1', description='Example listing', required_skills=['Python'],
           min_years=2, eligible_countries=['NG'], arrangement='remote', monthly_salary_min=600000,
           monthly_salary_max=900000, currency='NGN', source='jobberman')

@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(f'sqlite:///{tmp_path / "test.db"}', TOKEN),
                    headers={'Authorization': f'Bearer {TOKEN}'}) as c:
        yield c

def test_auth(client):
    assert client.get('/v1/jobs', headers={'Authorization': 'Bearer wrong'}).status_code == 401
    assert client.get('/healthz').status_code == 200

def test_flow(client):
    assert client.put('/v1/profile', json=PROFILE).status_code == 200
    job = client.post('/v1/jobs', json=JOB)
    assert job.status_code == 201
    jid = job.json()['id']
    assert client.get('/v1/jobs').json()[0]['match']['status'] == 'eligible'
    assert client.post('/v1/jobs', json=JOB).status_code == 409
    draft = client.post('/v1/applications', json={'job_id': jid})
    assert draft.status_code == 201
    aid = draft.json()['id']
    assert client.post('/v1/applications', json={'job_id': jid}).status_code == 409
    assert client.get(f'/v1/applications/{aid}/resume/pdf').content.startswith(b'%PDF')
    assert client.get(f'/v1/applications/{aid}/resume/docx').content.startswith(b'PK')
    assert client.post(f'/v1/applications/{aid}/submit').status_code == 409
    assert client.get('/v1/applications').json()[0]['status'] == 'draft'
    client.put('/v1/profile', json={**PROFILE, 'name': 'Changed Name'})
    assert client.get('/v1/applications').json()[0]['snapshot']['name'] == PROFILE['name']

@pytest.mark.parametrize('override,status', [({'eligible_countries':['US']},'rejected'),
    ({'eligible_countries':None},'review'), ({'arrangement':'onsite'},'rejected'),
    ({'arrangement':'unknown'},'review'), ({'currency':'USD'},'review'),
    ({'monthly_salary_min':100000,'monthly_salary_max':400000},'rejected'),
    ({'monthly_salary_min':400000},'review'), ({'required_skills':['Rust']},'review'),
    ({'min_years':5},'review'), ({'required_skills':[]},'review')])
def test_constraints(override, status):
    result = match(Profile(**PROFILE), Job(**{**JOB, **override}))
    assert result['status'] == status
    if status == 'rejected':
        assert result['score'] == 0

def test_invalid_salary(client):
    assert client.post('/v1/jobs', json={**JOB, 'monthly_salary_max':1}).status_code == 422

def test_rejected_application(client):
    client.put('/v1/profile', json=PROFILE)
    job = client.post('/v1/jobs', json={**JOB, 'eligible_countries':['US']}).json()
    assert client.post('/v1/applications', json={'job_id':job['id']}).status_code == 422

def test_providers_disabled(client):
    assert all(not p['discovery_enabled'] and not p['submission_enabled'] for p in client.get('/v1/providers').json())
