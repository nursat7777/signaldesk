"""Local password authentication; no credentials are returned or logged."""
import hashlib
import hmac
import secrets
import time
from collections import OrderedDict
from threading import BoundedSemaphore, Lock
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import Field, StrictStr, field_validator
from .auth import COOKIE
from .core import ApiError, public_user, token_hash
from .schemas import Input, Name

ITERATIONS = 600_000
HASH_SLOTS = BoundedSemaphore(2)


def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return f'pbkdf2_sha256${ITERATIONS}${salt}${digest}'


def verify_password(password, encoded):
    try:
        algorithm, rounds, salt, digest = encoded.split('$')
        if algorithm != 'pbkdf2_sha256' or int(rounds) != ITERATIONS:
            return False
        actual = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(rounds)).hex()
        return hmac.compare_digest(actual, digest)
    except (ValueError, TypeError):
        return False


DUMMY_HASH = hash_password(secrets.token_urlsafe(32))


class Credentials(Input):
    email: StrictStr = Field(min_length=3, max_length=320)
    password: StrictStr = Field(min_length=15, max_length=128)

    @field_validator('email')
    @classmethod
    def valid_email(cls, value):
        import re
        value = value.strip().lower()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
            raise ValueError('invalid email')
        return value


class Registration(Credentials):
    name: Name


class Attempts:
    """Bounded single-process fixed-window limits; never retain raw email/IP."""
    def __init__(self):
        self.lock, self.buckets = Lock(), OrderedDict()

    def check(self, key, maximum):
        key = token_hash(key)
        moment = time.monotonic()
        with self.lock:
            for old, (started, _) in list(self.buckets.items()):
                if moment - started >= 900:
                    del self.buckets[old]
            started, count = self.buckets.get(key, (moment, 0))
            if count >= maximum:
                raise ApiError(429, 'tooManyAttempts')
            if key not in self.buckets and len(self.buckets) >= 10000:
                # Fail closed instead of evicting active limits under flooding.
                raise ApiError(429, 'tooManyAttempts')
            self.buckets[key] = (started, count + 1)


def router():
    api = APIRouter()
    limits = Attempts()

    def guard(request, email, action):
        settings = request.app.state.settings
        if request.headers.get('origin') not in settings.allowed_origins:
            raise ApiError(403, 'csrf')
        address = request.client.host if request.client else 'unknown'
        limits.check(action+':ip:'+address, 10 if action == 'register' else 30)
        limits.check(action+':email:'+email, 10)
        if not HASH_SLOTS.acquire(blocking=False):
            raise ApiError(429, 'tooManyAttempts')

    def session_response(request, user, status=200):
        repo, settings = request.app.state.repo, request.app.state.settings
        repo.session_delete(token_hash(request.cookies.get(COOKIE, '')))
        token, csrf = repo.create_session(user['id'], settings.session_seconds)
        response = JSONResponse(public_user(user), status_code=status, headers={'X-CSRF-Token': csrf, 'Cache-Control': 'no-store'})
        response.set_cookie(COOKIE, token, max_age=settings.session_seconds, httponly=True,
                            secure=settings.secure_cookies, samesite='lax')
        return response

    @api.post('/api/auth/register', status_code=201, operation_id='registerPassword')
    def register(data: Registration, request: Request):
        guard(request, data.email, 'register')
        try:
            encoded = hash_password(data.password)
            repo = request.app.state.repo
            with repo.lock:
                # Unverified signup can never attach a password to an existing identity.
                if any(u['email'] == data.email for u in repo.all('users')):
                    raise ApiError(409, 'accountUnavailable')
                cid, uid = secrets.token_urlsafe(16), secrets.token_urlsafe(16)
                repo.insert('clients', dict(id=cid, name=data.name.strip()[:180]+' workspace', currency='KZT', archived=False))
                user = repo.insert('users', dict(id=uid, email=data.email, name=data.name.strip(), role='marketer',
                                                enabled=True, clientId=None, clientIds=[cid], googleSub=None))
                repo.password_set(uid, encoded)
                return session_response(request, user, 201)
        finally:
            HASH_SLOTS.release()

    @api.post('/api/auth/login', operation_id='loginPassword')
    def login(data: Credentials, request: Request):
        guard(request, data.email, 'login')
        try:
            repo = request.app.state.repo
            with repo.lock:
                user = next((u for u in repo.all('users') if u['email'] == data.email), None)
                encoded = repo.password_get(user['id']) if user else None
            valid = verify_password(data.password, encoded or DUMMY_HASH)
            with repo.lock:
                current = repo.get('users', user['id']) if user else None
                if not valid or not encoded or not current or not current['enabled']:
                    raise ApiError(401, 'invalidCredentials')
                return session_response(request, current)
        finally:
            HASH_SLOTS.release()

    return api
