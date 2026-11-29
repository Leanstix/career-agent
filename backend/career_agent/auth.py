"""OAuth resource-server authentication; never issue or accept ID tokens."""
import hashlib
import json
import os
import secrets
from dataclasses import dataclass
from urllib.parse import urlsplit

import jwt
from fastapi import HTTPException

READ = 'career:read'
WRITE = 'career:write'


@dataclass(frozen=True)
class Principal:
    owner: str
    scopes: frozenset[str]
    client_id: str
    expires_at: int | None = None


@dataclass(frozen=True)
class AuthConfig:
    mode: str = 'local'
    local_token: str = ''
    issuer: str = ''
    jwks_url: str = ''
    resource: str = ''

    @classmethod
    def from_env(cls, token=None):
        return cls(mode=os.getenv('CAREER_AUTH_MODE', 'local'),
                   local_token=token if token is not None else os.getenv('CAREER_AGENT_TOKEN', ''),
                   issuer=os.getenv('CAREER_OAUTH_ISSUER', ''),
                   jwks_url=os.getenv('CAREER_OAUTH_JWKS_URL', ''),
                   resource=os.getenv('CAREER_MCP_RESOURCE_URL', ''))

    def validate(self):
        if self.mode == 'local':
            if len(self.local_token) < 32:
                raise RuntimeError('Set CAREER_AGENT_TOKEN to a random secret of at least 32 characters')
            return
        if self.mode != 'oauth':
            raise RuntimeError('Unknown CAREER_AUTH_MODE')
        for value in (self.issuer, self.jwks_url, self.resource):
            url = urlsplit(value)
            if url.scheme != 'https' or not url.hostname or url.username or url.password or url.query or url.fragment:
                raise RuntimeError('OAuth URLs must be absolute HTTPS URLs without credentials, query or fragment')
        if urlsplit(self.resource).path != '/mcp':
            raise RuntimeError('CAREER_MCP_RESOURCE_URL must end in /mcp')


class Authenticator:
    def __init__(self, config, key_resolver=None):
        self.config = config
        self.key_resolver = key_resolver
        self.jwks = None

    def verify(self, token):
        if not token or len(token) > 16384:
            return None
        if self.config.mode == 'local':
            if len(self.config.local_token) >= 32 and secrets.compare_digest(token.encode(), self.config.local_token.encode()):
                return Principal('local-dev-user', frozenset({READ, WRITE}), 'local')
            return None
        if self.config.mode != 'oauth':
            return None
        try:
            header = jwt.get_unverified_header(token)
            if header.get('alg') != 'RS256' or header.get('typ', '').lower() not in ('at+jwt', 'application/at+jwt'):
                return None
            if not isinstance(header.get('kid'), str) or not header['kid']:
                return None
            if self.key_resolver:
                key = self.key_resolver(token)
            else:
                if self.jwks is None:
                    self.jwks = jwt.PyJWKClient(self.config.jwks_url, timeout=5, lifespan=300)
                key = self.jwks.get_signing_key_from_jwt(token).key
            claims = jwt.decode(token, key, algorithms=['RS256'], audience=self.config.resource,
                                issuer=self.config.issuer, options={'require': ['exp', 'iat', 'iss', 'sub', 'aud', 'client_id', 'scope', 'jti']})
            sub, client_id, scope = (claims.get(k) for k in ('sub', 'client_id', 'scope'))
            if not all(isinstance(v, str) and v.strip() for v in (sub, client_id, scope)):
                return None
            # Subject and issuer, not client ID/email, determine the tenant.
            owner = hashlib.sha256(json.dumps([self.config.issuer, sub], separators=(',', ':')).encode()).hexdigest()
            return Principal(owner, frozenset(scope.split()), client_id, int(claims['exp']))
        except (jwt.PyJWTError, OSError, ValueError, TypeError, AttributeError):
            return None

    def require(self, token, scope):
        principal = self.verify(token)
        if principal is None:
            raise HTTPException(401, 'Invalid bearer token', headers={'WWW-Authenticate': 'Bearer'})
        if scope not in principal.scopes:
            raise HTTPException(403, 'Insufficient scope', headers={'WWW-Authenticate': f'Bearer error="insufficient_scope", scope="{scope}"'})
        return principal
