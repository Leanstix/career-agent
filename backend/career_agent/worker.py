import os
from celery import Celery

redis_url = os.environ.get('REDIS_URL', 'redis://127.0.0.1:6379/0')
celery = Celery('career_agent', broker=redis_url, backend=redis_url)
celery.conf.update(task_serializer='json', accept_content=['json'], result_serializer='json',
                   timezone='Africa/Lagos', enable_utc=True,
                   beat_schedule={'provider-health': {'task': 'career.provider_health', 'schedule': 3600}})

@celery.task(name='career.provider_health')
def provider_health():
    from .providers import PROVIDERS
    return {key: {'discovery': value.discovery_enabled, 'submission': value.submission_enabled}
            for key, value in PROVIDERS.items()}
