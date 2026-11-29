"""Read-only employer-approved Greenhouse Job Board API adapter.

Never infer work authorization, salary units or requirements from prose.
The configured allowlist is the operator's explicit permission boundary.
"""
import html
import json
import re
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser
from typing import Annotated

import httpx
from pydantic import BaseModel, Field, ValidationError

from ..schemas import Job

BASE = 'https://boards-api.greenhouse.io'
MAX_BYTES = 8 * 1024 * 1024
MAX_JOBS = 500
MAX_AGE = timedelta(hours=24)
BOARD_PATTERN = r'^[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}$'
BoardToken = Annotated[str, Field(pattern=BOARD_PATTERN)]


class FeedError(Exception):
    """An upstream failure or invalid response; never return partial data."""


class BoardRequest(BaseModel):
    board: BoardToken


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden += 1
        elif tag in ('p', 'br', 'li', 'div', 'h1', 'h2', 'h3'):
            self.parts.append(' ')

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.hidden:
            self.hidden -= 1
        elif tag in ('p', 'li', 'div', 'h1', 'h2', 'h3'):
            self.parts.append(' ')

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def plain_text(value):
    parser = _Text()
    parser.feed(html.unescape(value))
    parser.close()
    return ' '.join(''.join(parser.parts).split())


def configured_boards(value):
    """JSON object: approved board token -> employer display name."""
    if not value:
        return {}
    try:
        data = json.loads(value)
        if not isinstance(data, dict) or len(data) > 50:
            raise ValueError('Expected at most 50 boards')
        for board, company in data.items():
            if not re.fullmatch(BOARD_PATTERN, board) or not isinstance(company, str) or not company.strip() or len(company) > 200:
                raise ValueError('Invalid board configuration')
        return {k: v.strip() for k, v in data.items()}
    except (ValueError, TypeError) as exc:
        raise RuntimeError('Invalid CAREER_GREENHOUSE_BOARDS JSON') from exc


def fresh(provenance, now=None):
    try:
        observed = datetime.fromisoformat(provenance['observed_at'])
        now = now or datetime.now(timezone.utc)
        return timedelta(0) <= now - observed <= MAX_AGE
    except (KeyError, ValueError, TypeError, AttributeError):
        return False


def fetch_board(board, company, *, transport=None):
    if not re.fullmatch(BOARD_PATTERN, board):
        raise FeedError('Invalid board token')
    url = f'{BASE}/v1/boards/{board}/jobs'
    try:
        with httpx.Client(transport=transport, timeout=httpx.Timeout(10.0),
                          follow_redirects=False, trust_env=False) as client:
            with client.stream('GET', url, params={'content': 'true'},
                               headers={'Accept': 'application/json'}) as response:
                if response.status_code != 200:
                    raise FeedError('Employer feed unavailable')
                body = bytearray()
                for chunk in response.iter_bytes():
                    if len(body) + len(chunk) > MAX_BYTES:
                        raise FeedError('Employer feed too large')
                    body.extend(chunk)
        payload = json.loads(body)
        jobs = payload['jobs']
        if not isinstance(jobs, list) or len(jobs) > MAX_JOBS:
            raise FeedError('Invalid or oversized jobs list')
        observed = datetime.now(timezone.utc).isoformat()
        seen, result = set(), []
        for row in jobs:
            if type(row['id']) is not int or row['id'] <= 0:
                raise FeedError('Invalid job ID')
            jid = str(row['id'])
            if jid in seen:
                raise FeedError('Duplicate job ID in feed')
            seen.add(jid)
            if not isinstance(row['content'], str):
                raise FeedError('Invalid description')
            location = row.get('location') or {}
            job = Job(source='greenhouse', external_id=f'{board}:{jid}', title=row['title'],
                      company=company, url=row['absolute_url'],
                      description=plain_text(row['content'])[:30000],
                      location=location.get('name'), eligible_countries=None,
                      arrangement='unknown', min_years=None)
            if job.url.scheme != 'https' or job.url.username or job.url.password:
                raise FeedError('Invalid application URL')
            result.append({**job.model_dump(mode='json'), 'provenance': {
                'kind': 'employer_feed', 'board': board, 'observed_at': observed,
                'source_url': url, 'source_updated_at': row.get('updated_at') if isinstance(row.get('updated_at'), str) else None,
            }})
        return result
    except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError, ValidationError) as exc:
        raise FeedError('Employer feed unavailable or invalid') from exc
