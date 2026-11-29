import os
from contextlib import asynccontextmanager
from uuid import uuid4
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .auth import AuthConfig, Authenticator, READ, WRITE
from .db import Base, Candidate, Vacancy, Application, make_store
from .schemas import Profile, Job, ApplicationRequest
from .matching import match
from .documents import prepare, export
from .providers import PROVIDERS


def create_app(database_url=None, token=None, *, authenticator=None):
    auth = authenticator or Authenticator(AuthConfig.from_env(token))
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
        return [vars(provider) for provider in PROVIDERS.values()]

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
        job_id = str(uuid4())
        try:
            with session() as s:
                s.add(Vacancy(id=job_id, owner=uid, source=job.source, external_id=job.external_id,
                              data=job.model_dump(mode='json')))
        except IntegrityError:
            raise HTTPException(409, 'Job already imported')
        return {'id': job_id, **job.model_dump(mode='json')}

    @app.get('/v1/jobs')
    def jobs(q: str = '', uid: str = Depends(owner)):
        with session() as s:
            p = s.get(Candidate, uid)
            profile = Profile.model_validate(p.data) if p else None
            result = []
            for row in s.scalars(select(Vacancy).where(Vacancy.owner == uid)):
                job = Job.model_validate(row.data)
                if q.casefold() not in f'{job.title} {job.company} {job.description}'.casefold():
                    continue
                result.append({'id': row.id, **row.data, 'match': match(profile, job) if profile else None})
            return sorted(result, key=lambda r: (r['match'] or {}).get('score', 0), reverse=True)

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
