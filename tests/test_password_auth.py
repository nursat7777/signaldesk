"""Actual local authentication, isolation, hashing and migration acceptance."""
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.core import MemoryRepository, Settings
from backend.password_auth import hash_password, verify_password, Attempts
from backend.sql_repository import SQLRepository

ORIGIN = {'Origin': 'http://localhost:5173'}
PASSWORD = 'Disposable test passphrase 69!'

@pytest.fixture(params=['memory', 'sqlite'])
def local_app(request, tmp_path, monkeypatch):
    if request.param == 'sqlite':
        url = 'sqlite:///'+str(tmp_path/'auth.sqlite3')
        monkeypatch.setenv('DATABASE_URL',url)
        command.upgrade(Config('alembic.ini'), 'head')
        repo = SQLRepository(url)
    else:
        repo = MemoryRepository()
    app = create_app(Settings(bootstrap_admin_email='owner@example.test'), repo)
    with TestClient(app) as client:
        yield app, repo, client
    if hasattr(repo,'engine'):
        repo.engine.dispose()


def signup(client, email='new@example.test', **extra):
    return client.post('/api/auth/register', headers=ORIGIN,
                       json=dict(name='New User', email=email, password=PASSWORD, **extra))


def test_registration_workspace_and_session(local_app):
    _, repo, client = local_app
    response = signup(client, ' New@Example.test ')
    assert response.status_code == 201
    user = response.json()
    assert user['email'] == 'new@example.test' and user['role'] == 'marketer'
    assert set(user) == {'id','email','name','role','enabled','clientId','clientIds'}
    assert 'httponly' in response.headers['set-cookie'].lower()
    assert client.get('/api/me').json() == user
    own = client.get('/api/clients').json()
    assert len(own) == 1 and own[0]['id'] in user['clientIds']
    with repo.lock:
        encoded = repo.password_get(user['id'])
        foreign = repo.insert('clients',dict(id='foreign',name='Private',currency='USD',archived=False))
    assert PASSWORD not in encoded and verify_password(PASSWORD, encoded)
    assert client.get('/api/clients/'+foreign['id']+'/campaigns').status_code == 403
    assert client.get('/api/users').status_code == 403
    csrf = response.headers['x-csrf-token']
    headers = {**ORIGIN,'X-CSRF-Token':csrf}
    campaign = client.post('/api/clients/'+own[0]['id']+'/campaigns', headers=headers,json={'name':'My campaign','channel':'Other'})
    assert campaign.status_code == 201
    assert client.post('/api/auth/logout',headers=headers).status_code == 204
    assert client.get('/api/me').status_code == 401
    assert client.post('/api/auth/login',headers=ORIGIN,json={'email':user['email'],'password':PASSWORD}).status_code == 200


def test_existing_account_cannot_be_claimed(local_app):
    _, repo, client = local_app
    assert signup(client,'owner@example.test').status_code == 409
    with repo.lock:
        owner = next(u for u in repo.all('users') if u['email']=='owner@example.test')
        assert repo.password_get(owner['id']) is None
    assert client.post('/api/auth/login',headers=ORIGIN,json={'email':'owner@example.test','password':PASSWORD}).status_code == 401
    assert signup(client, role='admin').status_code == 422


def test_validation_origin_duplicate_and_revocation(local_app):
    _, repo, client = local_app
    assert client.post('/api/auth/register',json={'name':'x','email':'x@example.test','password':PASSWORD}).status_code == 403
    assert signup(client,'invalid').status_code == 422
    assert client.post('/api/auth/register',headers=ORIGIN,json={'name':'x','email':'x@example.test','password':'short'}).status_code == 422
    user = signup(client).json()
    assert signup(client).status_code == 409
    for email in ('new@example.test','unknown@example.test'):
        r = client.post('/api/auth/login',headers=ORIGIN,json={'email':email,'password':'Wrong password long enough'})
        assert r.status_code == 401 and r.json()['code'] == 'invalidCredentials'
    with repo.lock:
        repo.update('users',user['id'],{'enabled':False})
    assert client.post('/api/auth/login',headers=ORIGIN,json={'email':'new@example.test','password':PASSWORD}).status_code == 401


def test_password_salts_and_attempt_limits(monkeypatch):
    a,b=hash_password(PASSWORD),hash_password(PASSWORD)
    assert a != b and verify_password(PASSWORD,a) and not verify_password(PASSWORD+'x',a)
    assert not verify_password(PASSWORD,'malformed')
    clock=[0]
    monkeypatch.setattr('backend.password_auth.time.monotonic', lambda:clock[0])
    limiter=Attempts()
    for _ in range(10):limiter.check('email@example.test',10)
    with pytest.raises(Exception) as caught:limiter.check('email@example.test',10)
    assert caught.value.status==429
    assert 'email@example.test' not in limiter.buckets
    clock[0]=901
    limiter.check('email@example.test',10)
