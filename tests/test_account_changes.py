import asyncio
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from fastapi_mail.errors import ConnectionErrors
from itsdangerous.timed import TimestampSigner

from app.models import User
from app.services import account_changes as changes
from app.services.auth import COOKIE_NAME, create_access_token, password_hasher


PASSWORD = "current-password"
EMAIL = "original@example.com"


@pytest_asyncio.fixture
async def account_client(database_client, monkeypatch):
    client, sessions = database_client
    send = AsyncMock()
    monkeypatch.setattr(changes, "send_email", send)
    monkeypatch.setattr(changes, "limiter", changes.RequestLimiter())
    async with sessions.begin() as db:
        db.add(User(id=1, name="User", email=EMAIL, password_hash=password_hasher.hash(PASSWORD),
                    virify=True, auth_version=0))
    client.cookies.set(COOKIE_NAME, create_access_token(1))
    return client, sessions, send


def sent_token(send):
    return send.await_args.args[2].split('#token=', 1)[1].split()[0]


@pytest.mark.asyncio
async def test_email_change_requires_confirmation_and_notifies_old_address(account_client):
    client, sessions, send = account_client
    response = await client.post('/api/auth/change-email/request', json={
        'current_password': PASSWORD, 'new_email': '  NEW@EXAMPLE.COM  ',
    })
    assert response.status_code == 202
    assert send.await_args.args[0] == 'new@example.com'
    token = sent_token(send)
    assert (await client.get('/api/auth/me')).json()['email'] == EMAIL
    assert (await client.get('/account/change-email')).status_code == 200
    assert (await client.get('/api/auth/change-email/confirm', params={'token': token})).status_code == 405
    assert (await client.get('/api/auth/me')).json()['email'] == EMAIL
    response = await client.post('/api/auth/change-email/confirm', json={'token': token})
    assert response.status_code == 200
    assert send.await_args.args[0] == EMAIL
    assert (await client.get('/api/auth/me')).status_code == 401
    assert (await client.post('/api/auth/change-email/confirm', json={'token': token})).status_code == 400
    assert (await client.post('/api/auth/login', json={'email': EMAIL, 'password': PASSWORD})).status_code == 401
    response = await client.post('/api/auth/login', json={'email': 'new@example.com', 'password': PASSWORD})
    assert response.status_code == 200
    assert response.json()['virify'] is True
    assert (await client.get('/api/auth/me')).status_code == 200
    async with sessions() as db:
        assert (await db.get(User, 1)).auth_version == 1


@pytest.mark.asyncio
async def test_password_change_invalidates_sessions_and_other_links(account_client):
    client, sessions, send = account_client
    async with sessions() as db:
        email_token = changes.create_change_token(await db.get(User, 1), 'email', 'new@example.com')
    response = await client.post('/api/auth/change-password/request', json={'current_password': PASSWORD})
    assert response.status_code == 202
    assert send.await_args.args[0] == EMAIL
    token = sent_token(send)
    assert (await client.post('/api/auth/login', json={'email': EMAIL, 'password': PASSWORD})).status_code == 200
    old_cookie = create_access_token(1)
    response = await client.post('/api/auth/change-password/confirm', json={'token': token, 'new_password': 'new-password'})
    assert response.status_code == 200
    assert (await client.get('/api/auth/me', headers={'Cookie': f'{COOKIE_NAME}={old_cookie}'})).status_code == 401
    assert (await client.post('/api/auth/change-password/confirm', json={'token': token, 'new_password': 'another'})).status_code == 400
    assert (await client.post('/api/auth/change-email/confirm', json={'token': email_token})).status_code == 400
    assert (await client.post('/api/auth/login', json={'email': EMAIL, 'password': PASSWORD})).status_code == 401
    assert (await client.post('/api/auth/login', json={'email': EMAIL, 'password': 'new-password'})).status_code == 200
    assert (await client.get('/api/auth/me')).status_code == 200
    async with sessions() as db:
        user = await db.get(User, 1)
        assert password_hasher.verify('new-password', user.password_hash)
        assert user.auth_version == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('kind', ['email', 'password'])
@pytest.mark.parametrize('bad', ['expired', 'tampered', 'wrong-purpose', 'missing-user'])
async def test_invalid_links_leave_account_unchanged(account_client, monkeypatch, kind, bad):
    client, sessions, send = account_client
    async with sessions() as db:
        user = await db.get(User, 1)
        if bad == 'missing-user':
            user.id = 99
        with monkeypatch.context() as patch:
            if bad == 'expired':
                patch.setattr(TimestampSigner, 'get_timestamp', lambda self: 1)
            token = changes.create_change_token(user, ('password' if kind == 'email' else 'email')
                                                if bad == 'wrong-purpose' else kind, 'new@example.com')
        if bad == 'tampered':
            token += 'invalid'
    body = {'token': token}
    if kind == 'password':
        body['new_password'] = 'new-password'
    assert (await client.post(f'/api/auth/change-{kind}/confirm', json=body)).status_code == 400
    send.assert_not_awaited()
    async with sessions() as db:
        user = await db.get(User, 1)
        assert user.email == EMAIL and user.auth_version == 0


@pytest.mark.asyncio
async def test_requests_require_login_and_current_password_and_are_limited(account_client):
    client, _, send = account_client
    for kind in ('email', 'password'):
        body = {'current_password': 'wrong'}
        if kind == 'email':
            body['new_email'] = 'new@example.com'
        client.cookies.clear()
        assert (await client.post(f'/api/auth/change-{kind}/request', json=body)).status_code == 401
        client.cookies.set(COOKIE_NAME, create_access_token(1))
        assert (await client.post(f'/api/auth/change-{kind}/request', json=body)).status_code == 400
    for _ in range(3):
        assert (await client.post('/api/auth/change-password/request', json={'current_password': 'wrong'})).status_code == 400
    assert (await client.post('/api/auth/change-password/request', json={'current_password': PASSWORD})).status_code == 429
    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_resend_cooldown(account_client):
    client, _, send = account_client
    body = {'current_password': PASSWORD}
    assert (await client.post('/api/auth/change-password/request', json=body)).status_code == 202
    assert (await client.post('/api/auth/change-password/request', json=body)).status_code == 429
    send.assert_awaited_once()


@pytest.mark.asyncio
async def test_occupied_email_at_request_and_confirmation(account_client):
    client, sessions, send = account_client
    async with sessions.begin() as db:
        db.add(User(id=2, name='Other', email='taken@example.com'))
    body = {'current_password': PASSWORD, 'new_email': 'taken@example.com'}
    assert (await client.post('/api/auth/change-email/request', json=body)).status_code == 409
    body['new_email'] = 'new@example.com'
    assert (await client.post('/api/auth/change-email/request', json=body)).status_code == 202
    token = sent_token(send)
    async with sessions.begin() as db:
        (await db.get(User, 2)).email = 'new@example.com'
    assert (await client.post('/api/auth/change-email/confirm', json={'token': token})).status_code == 409
    assert (await client.get('/api/auth/me')).json()['email'] == EMAIL


@pytest.mark.asyncio
@pytest.mark.parametrize('kind', ['email', 'password'])
async def test_concurrent_confirmation_only_succeeds_once(account_client, kind):
    client, sessions, _ = account_client
    async with sessions() as db:
        token = changes.create_change_token(await db.get(User, 1), kind, 'new@example.com')
    body = {'token': token}
    if kind == 'password':
        body['new_password'] = 'new-password'
    results = await asyncio.gather(*[client.post(f'/api/auth/change-{kind}/confirm', json=body) for _ in range(2)])
    assert sorted(r.status_code for r in results) == [200, 400]
    async with sessions() as db:
        assert (await db.get(User, 1)).auth_version == 1


@pytest.mark.asyncio
async def test_mail_failure_does_not_change_account(account_client):
    client, sessions, send = account_client
    send.side_effect = ConnectionErrors('smtp unavailable')
    assert (await client.post('/api/auth/change-password/request', json={'current_password': PASSWORD})).status_code == 503
    async with sessions() as db:
        user = await db.get(User, 1)
        assert user.auth_version == 0
        assert password_hasher.verify(PASSWORD, user.password_hash)


@pytest.mark.asyncio
async def test_notification_failure_does_not_undo_password_change(account_client):
    client, sessions, send = account_client
    async with sessions() as db:
        token = changes.create_change_token(await db.get(User, 1), 'password')
    send.side_effect = ConnectionErrors('smtp unavailable')
    assert (await client.post('/api/auth/change-password/confirm', json={'token': token, 'new_password': 'new'})).status_code == 200
    async with sessions() as db:
        assert password_hasher.verify('new', (await db.get(User, 1)).password_hash)


@pytest.mark.asyncio
async def test_same_password_and_same_email_rejected(account_client):
    client, sessions, _ = account_client
    assert (await client.post('/api/auth/change-email/request', json={
        'current_password': PASSWORD, 'new_email': EMAIL,
    })).status_code == 400
    async with sessions() as db:
        token = changes.create_change_token(await db.get(User, 1), 'password')
    assert (await client.post('/api/auth/change-password/confirm', json={
        'token': token, 'new_password': PASSWORD,
    })).status_code == 400
    assert (await client.get('/api/auth/me')).status_code == 200


@pytest.mark.asyncio
async def test_simple_pages_and_removed_email_patch(account_client):
    client, _, _ = account_client
    for path in ('/account', '/account/change-email', '/account/change-password'):
        response = await client.get(path)
        assert response.status_code == 200
        assert 'text/html' in response.headers['content-type']
        assert response.headers['referrer-policy'] == 'no-referrer'
        assert response.headers['cache-control'] == 'no-store'
    assert (await client.patch('/api/users/me/email', json={'email': 'new@example.com'})).status_code in (404, 405)


@pytest.mark.asyncio
async def test_concurrent_users_cannot_claim_same_email(account_client):
    client, sessions, _ = account_client
    async with sessions.begin() as db:
        second = User(id=2, name='Other', email='other@example.com', virify=True,
                      password_hash=password_hasher.hash(PASSWORD), auth_version=0)
        db.add(second)
        await db.flush()
        tokens = [changes.create_change_token(user, 'email', 'shared@example.com')
                  for user in (await db.get(User, 1), second)]
    results = await asyncio.gather(*[
        client.post('/api/auth/change-email/confirm', json={'token': token}) for token in tokens
    ])
    assert sorted(r.status_code for r in results) == [200, 409]
    async with sessions() as db:
        users = [await db.get(User, user_id) for user_id in (1, 2)]
        assert sum(u.email == 'shared@example.com' for u in users) == 1
        assert sum(u.auth_version for u in users) == 1


def test_tokens_do_not_contain_password_or_password_hash():
    user = User(id=1, email=EMAIL, password_hash=password_hasher.hash(PASSWORD), auth_version=0)
    token = changes.create_change_token(user, 'password')
    payload = changes.serializer.loads(token, salt='change-password-v1')
    assert PASSWORD not in str(payload)
    assert user.password_hash not in str(payload)
    assert payload['user_id'] == 1
