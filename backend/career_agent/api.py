import os
from contextlib import asynccontextmanager
from uuid import uuid4
from fastapi import Depends, FastAPI, HTTPException, Response, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .auth import AuthConfig, Authenticator, READ, WRITE
from .db import Base, Candidate, Vacancy, Application, make_store
from .schemas import Profile, Job, ApplicationRequest
from .matching import match
from .documents import prepare, export
from .providers import PROVIDERS
from .providers.greenhouse import BoardRequest, FeedError, configured_boards, fetch_board, fresh


def create_app(database_url=None, token=None, *, authenticator=None, greenhouse_transport=None):
    auth = authenticator or Authenticator(AuthConfig.from_env(token))
    boards = configured_boards(os.getenv('CAREER_GREENHOUSE_BOARDS', ''))
    engine, session = make_store(database_url or os.environ.get('DATABASE_URL', 'sqlite:///career.db'))

    @asynccontextmanager
    async def lifespan(app):
        auth.config.validate()
        Base.metadata.create_all(engine)
        yield
        engine.dispose()

    app = FastAPI(title='Career Agent', version='0.1.0', lifespan=lifespan)
    bearer = HTTPBearer(auto_error=False)

    def owner(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        return auth.require(credentials.credentials if credentials else None, READ).owner

    def writer(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        principal = auth.require(credentials.credentials if credentials else None, WRITE)
        if READ not in principal.scopes:
            raise HTTPException(403, 'Read scope required')
        return principal.owner

    def get_profile(s, uid):
        row = s.get(Candidate, uid)
        if not row:
            raise HTTPException(404, 'Create candidate profile first')
        return Profile.model_validate(row.data)

    def get_job(s, uid, job_id):
        row = s.get(Vacancy, job_id)
        if not row or row.owner != uid:
            raise HTTPException(404, 'Job not found')
        if row.source == 'greenhouse' and not fresh(row.data.get('provenance')):
            raise HTTPException(409, 'Employer feed listing is stale; refresh the board first')
        return Job.model_validate(row.data)

    def get_application(s, uid, application_id):
        row = s.get(Application, application_id)
        if not row or row.owner != uid:
            raise HTTPException(404, 'Application not found')
        return row

    def as_application(row):
        return {'id': row.id, 'job_id': row.job_id, 'status': row.status, 'snapshot': row.snapshot}

    @app.get('/healthz')
    def health():
        return {'status': 'ok'}

    @app.get('/v1/me')
    def me(uid: str = Depends(owner)):
        return {'owner_id': uid, 'auth_mode': auth.config.mode}

    @app.get('/v1/providers')
    def providers(uid: str = Depends(owner)):
        return [vars(provider) for provider in PROVIDERS.values()] + [{'name': 'greenhouse', 'discovery_enabled': bool(boards), 'submission_enabled': False, 'reason': 'Read-only approved employer boards' if boards else 'No approved employer boards configured'}]

    @app.put('/v1/profile')
    def save_profile(profile: Profile, uid: str = Depends(writer)):
        with session() as s:
            s.merge(Candidate(id=uid, data=profile.model_dump(mode='json')))
        return profile

    @app.get('/v1/profile')
    def profile(uid: str = Depends(owner)):
        with session() as s:
            return get_profile(s, uid)

    @app.post('/v1/jobs', status_code=201)
    def import_job(job: Job, uid: str = Depends(writer)):
        if job.source == 'greenhouse':
            raise HTTPException(422, 'Use the approved employer feed sync for Greenhouse jobs')
        job_id = str(uuid4())
        try:
            with session() as s:
                s.add(Vacancy(id=job_id, owner=uid, source=job.source, external_id=job.external_id,
                              data=job.model_dump(mode='json')))
        except IntegrityError:
            raise HTTPException(409, 'Job already imported')
        return {'id': job_id, **job.model_dump(mode='json')}

    @app.get('/v1/discovery/boards')
    def approved_boards(uid: str = Depends(owner)):
        return [{'board': key, 'company': value} for key, value in sorted(boards.items())]

    @app.post('/v1/discovery/greenhouse/sync')
    def sync_board(request: BoardRequest, uid: str = Depends(writer)):
        company = boards.get(request.board)
        if company is None:
            raise HTTPException(404, 'Employer board not configured or approved')
        try:
            records = fetch_board(request.board, company, transport=greenhouse_transport)
        except FeedError:
            raise HTTPException(502, 'Employer feed unavailable or invalid')
        created = refreshed = 0
        try:
            with session() as s:
                existing = {row.external_id: row for row in s.scalars(select(Vacancy).where(
                    Vacancy.owner == uid, Vacancy.source == 'greenhouse',
                    Vacancy.external_id.startswith(request.board + ':', autoescape=True)))}
                for data in records:
                    row = existing.get(data['external_id'])
                    if row is None:
                        s.add(Vacancy(id=str(uuid4()), owner=uid, source='greenhouse',
                                      external_id=data['external_id'], data=data))
                        created += 1
                    elif data['provenance']['observed_at'] >= row.data.get('provenance', {}).get('observed_at', ''):
                        row.data = data
                        refreshed += 1
        except IntegrityError:
            raise HTTPException(409, 'Concurrent import; retry the sync')
        # Missing records are not treated as closed on a single response.
        # They stop appearing once their last successful observation expires.
        return {'board': request.board, 'created': created, 'refreshed': refreshed,
                'observed': len(records), 'freshness_hours': 24}

    @app.get('/v1/jobs')
    def jobs(q: str = Query('', max_length=200), source: str | None = None,
             status: str | None = Query(None, pattern='^(eligible|review|rejected)$'),
             include_stale: bool = False, limit: int = Query(50, ge=1, le=200),
             offset: int = Query(0, ge=0), uid: str = Depends(owner)):
        with session() as s:
            p = s.get(Candidate, uid)
            profile = Profile.model_validate(p.data) if p else None
            result = []
            stmt = select(Vacancy).where(Vacancy.owner == uid)
            if source is not None:
                stmt = stmt.where(Vacancy.source == source)
            for row in s.scalars(stmt):
                job = Job.model_validate(row.data)
                is_stale = row.source == 'greenhouse' and not fresh(row.data.get('provenance'))
                if is_stale and not include_stale:
                    continue
                haystack = f'{job.title} {job.company} {job.description} {job.location or ""}'.casefold()
                if not all(term in haystack for term in q.casefold().split()):
                    continue
                evaluation = match(profile, job) if profile else None
                if status is not None and (evaluation or {}).get('status') != status:
                    continue
                result.append({'id': row.id, **row.data, 'match': evaluation,
                               'freshness': 'stale' if is_stale else 'recently_observed' if row.source == 'greenhouse' else 'unverified'})
            order = {'eligible': 0, 'review': 1, 'rejected': 2}
            result.sort(key=lambda r: (r['freshness'] == 'stale', order.get((r['match'] or {}).get('status'), 3),
                                       -(r['match'] or {}).get('score', 0),
                                       -len((r['match'] or {}).get('mentioned_candidate_skills', [])), r['id']))
            return result[offset:offset + limit]

    @app.post('/v1/applications', status_code=201)
    def draft(request: ApplicationRequest, uid: str = Depends(writer)):
        try:
            with session() as s:
                profile = get_profile(s, uid)
                job = get_job(s, uid, request.job_id)
                evaluation = match(profile, job)
                if evaluation['status'] == 'rejected':
                    raise HTTPException(422, {'message': 'Job is ineligible', 'match': evaluation})
                row = Application(id=str(uuid4()), owner=uid, job_id=request.job_id, status='draft',
                                  snapshot={**prepare(profile, job), 'match': evaluation,
                                            'job_title': job.title, 'company': job.company,
                                            'application_url': str(job.url)})
                s.add(row)
                return as_application(row)
        except IntegrityError:
            raise HTTPException(409, 'Application already exists')

    @app.get('/v1/applications')
    def applications(uid: str = Depends(owner)):
        with session() as s:
            return [as_application(r) for r in s.scalars(select(Application).where(Application.owner == uid))]

    @app.get('/v1/applications/{application_id}/resume/{fmt}')
    def resume(application_id: str, fmt: str, uid: str = Depends(owner)):
        types = {'pdf': 'application/pdf', 'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}
        if fmt not in types:
            raise HTTPException(400, 'Unsupported document format')
        with session() as s:
            content = export(get_application(s, uid, application_id).snapshot, fmt)
        return Response(content, media_type=types[fmt], headers={'Content-Disposition': f'attachment; filename="resume.{fmt}"'})

    @app.post('/v1/applications/{application_id}/submit')
    def submit(application_id: str, uid: str = Depends(writer)):
        with session() as s:
            get_application(s, uid, application_id)
        raise HTTPException(409, 'External submission disabled: no authorised provider configured')

    return app

app = create_app()
