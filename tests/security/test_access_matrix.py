"""Access tests for docs/security/access-matrix.md (OWASP A01, API1, API2, API5).

Every "нет" cell of the matrix has a test here:

* anonymous request to a protected operation      -> 401
* operation not allowed for the role               -> 403
* object of another user (student B vs student A) -> 403, object unchanged

Response rule (access-matrix.md): no login 401, wrong role 403, foreign object 403.
Run: TEST_DATABASE_URL=postgresql+asyncpg://… pytest tests/security
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect

from app.main import app
from app.models import Event, News, User
from app.models.application import Application
from app.models.event_submission import EventSubmission
from app.models.rbac import Permission, Role, event_admin_events
from app.services.auth import COOKIE_NAME, create_access_token, password_hasher


# Test users: two of the same role (students A and B), one per other role.
STUDENT_A, STUDENT_B, EVENT_ADMIN, ADMIN = "student_a", "student_b", "event_admin", "admin"
ASSIGNED_EVENT, FOREIGN_EVENT = 1, 2  # events created by tests/conftest.py


@pytest_asyncio.fixture
async def matrix(database_client):
    client, sessions = database_client
    async with sessions.begin() as session:
        user_role, event_admin_role, admin_role = Role(name="user"), Role(name="event-admin"), Role(name="admin")
        admin_role.permissions = [Permission(code="users:read")]
        session.add_all([user_role, event_admin_role, admin_role])
        await session.flush()
        password_hash = password_hasher.hash("matrix-password")
        users = {
            STUDENT_A: User(name="Student A", email="student-a@example.com", roles=[user_role]),
            STUDENT_B: User(name="Student B", email="student-b@example.com", roles=[user_role]),
            EVENT_ADMIN: User(name="Event Admin", email="event-admin@example.com",
                              roles=[user_role, event_admin_role]),
            ADMIN: User(name="Admin", email="admin@example.com", roles=[admin_role]),
        }
        for user in users.values():
            user.password_hash, user.virify = password_hash, True
        session.add_all(users.values())
        await session.flush()
        await session.execute(event_admin_events.insert().values(
            user_id=users[EVENT_ADMIN].id, event_id=ASSIGNED_EVENT,
        ))
        ids = {key: user.id for key, user in users.items()}
    client.cookies.clear()
    return client, sessions, ids


def as_user(ids: dict[str, int], role: str) -> dict[str, str]:
    return {"Cookie": f"{COOKIE_NAME}={create_access_token(ids[role])}"}


async def call(client, method: str, path: str, headers: dict | None = None, body=None):
    kwargs = {"headers": headers or {}}
    if body is not None:
        kwargs["json"] = body
    return await client.request(method, path, **kwargs)


def op_id(op) -> str:
    return f"{op[0]} {op[1]}"


# --- operations from the matrix ------------------------------------------------

# Operations of the administrator: /api/users (users:read), /api/admin/*, /api/sync/*,
# /api/support/admin/*. A valid-looking body is sent so that 403 cannot be
# confused with a validation error.
ADMIN_ONLY = [
    ("GET", "/api/users", None),
    ("GET", "/api/users/1", None),
    ("DELETE", "/api/users/1", None),
    ("GET", "/api/admin/news", None),
    ("POST", "/api/admin/news", {"title": "Global", "is_global": True}),
    ("GET", "/api/admin/news/1", None),
    ("PATCH", "/api/admin/news/1", {"title": "Changed"}),
    ("DELETE", "/api/admin/news/1", None),
    ("GET", "/api/admin/event-submissions", None),
    ("GET", "/api/admin/event-submissions/1", None),
    ("PATCH", "/api/admin/event-submissions/1/approve", None),
    ("PATCH", "/api/admin/event-submissions/1/reject", {"action": "reject", "rejection_reason": "x"}),
    ("GET", "/api/admin/users", None),
    ("GET", "/api/admin/users/1", None),
    ("PATCH", "/api/admin/users/1/roles", {"role": "admin"}),
    ("GET", "/api/admin/groups", None),
    ("GET", "/api/admin/groups/1", None),
    ("PATCH", "/api/admin/groups/1", {"max_people_count": 10}),
    ("PATCH", "/api/admin/applications/1", {"group_id": None}),
    ("POST", "/api/sync/timepad", None),
    ("POST", f"/api/sync/timepad/{quote('Минск')}", None),
    ("GET", "/api/sync/timepad/1", None),
    ("GET", "/api/support/admin/chats", None),
    ("GET", "/api/support/admin/chats/1", None),
    ("GET", "/api/support/admin/chats/1/messages", None),
    ("POST", "/api/support/admin/chats/1/read", {"last_read_message_id": None}),
    ("PATCH", "/api/support/admin/chats/1/status", {"status": "closed"}),
    ("PATCH", "/api/support/admin/chats/1/assignee", {"admin_id": None}),
]

# Operations of event-admin and admin; forbidden for the role user.
EVENT_ADMIN_ONLY = [
    ("GET", "/api/event-admin/events", None),
    ("POST", "/api/event-admin/events", {
        "title": "New", "place_name": "Hall", "starts_at": "2030-01-01T19:00:00Z",
    }),
    ("PATCH", f"/api/event-admin/events/{ASSIGNED_EVENT}", {"title": "Changed"}),
    ("DELETE", f"/api/event-admin/events/{ASSIGNED_EVENT}", None),
    ("GET", f"/api/event-admin/events/{ASSIGNED_EVENT}/news", None),
    ("POST", f"/api/event-admin/events/{ASSIGNED_EVENT}/news", {"title": "News"}),
    ("GET", f"/api/event-admin/events/{ASSIGNED_EVENT}/news/1", None),
    ("PATCH", f"/api/event-admin/events/{ASSIGNED_EVENT}/news/1", {"title": "Changed"}),
    ("DELETE", f"/api/event-admin/events/{ASSIGNED_EVENT}/news/1", None),
]

AVATAR_HEADERS = {"X-Requested-With": "avatar"}

# Operations available to any signed-in user (own data only).
SIGNED_IN = [
    ("GET", "/api/auth/me", None),
    ("POST", "/api/auth/change-email/request", {"current_password": "x", "new_email": "new@example.com"}),
    ("POST", "/api/auth/change-password/request", {"current_password": "x"}),
    ("GET", "/api/users/count", None),
    ("GET", "/api/users/me/events", None),
    ("GET", "/api/users/me/news", None),
    ("GET", "/api/users/me/groups", None),
    ("PATCH", "/api/users/me/name", {"name": "Name"}),
    ("PATCH", "/api/users/me/age", {"age": 30}),
    ("PATCH", "/api/users/me/city", {"city": "Минск"}),
    ("DELETE", "/api/users/me/avatar", None),
    ("POST", "/api/users/me/event-submissions", {}),
    ("GET", "/api/users/me/event-submissions", None),
    ("GET", "/api/users/me/event-submissions/1", None),
    ("GET", f"/api/events/{ASSIGNED_EVENT}/subscription", None),
    ("POST", f"/api/events/{ASSIGNED_EVENT}/subscription", None),
    ("DELETE", f"/api/events/{ASSIGNED_EVENT}/subscription", None),
    ("GET", "/api/news/global", None),
    ("POST", "/api/db/groups/", {"event_id": ASSIGNED_EVENT}),
    ("POST", "/api/db/groups/1/applications", None),
    ("POST", "/api/support/chats", {"subject": "Help"}),
    ("GET", "/api/support/chats", None),
    ("GET", "/api/support/chats/1", None),
    ("GET", "/api/support/chats/1/messages", None),
    ("POST", "/api/support/chats/1/close", {}),
    ("POST", "/api/support/chats/1/read", {"last_read_message_id": None}),
]

PROTECTED = SIGNED_IN + EVENT_ADMIN_ONLY + ADMIN_ONLY


# --- 401: no login ---------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("op", PROTECTED, ids=op_id)
async def test_anonymous_gets_401(matrix, op):
    client, _, _ = matrix
    method, path, body = op
    headers = AVATAR_HEADERS if path.endswith("/avatar") else None
    response = await call(client, method, path, headers, body)
    assert response.status_code == 401, response.text


@pytest.mark.asyncio
async def test_anonymous_avatar_upload_gets_401(matrix):
    client, _, _ = matrix
    response = await client.put(
        "/api/users/me/avatar", headers=AVATAR_HEADERS,
        files={"file": ("a.png", b"not-an-image", "image/png")},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("cookie", ["", "not-a-jwt", "eyJhbGciOiJub25lIn0.eyJzdWIiOiIxIn0."])
async def test_invalid_session_cookie_gets_401(matrix, cookie):
    """API2: empty cookie, garbage and an unsigned token with alg=none."""
    client, _, _ = matrix
    response = await client.get("/api/auth/me", headers={"Cookie": f"{COOKIE_NAME}={cookie}"})
    assert response.status_code == 401


# --- 403: operation not for the role (BFLA, API5) ----------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("role", [STUDENT_A, EVENT_ADMIN])
@pytest.mark.parametrize("op", ADMIN_ONLY, ids=op_id)
async def test_admin_operation_forbidden_for_role(matrix, op, role):
    client, _, ids = matrix
    method, path, body = op
    response = await call(client, method, path, as_user(ids, role), body)
    assert response.status_code == 403, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("op", EVENT_ADMIN_ONLY, ids=op_id)
async def test_event_admin_operation_forbidden_for_user(matrix, op):
    client, _, ids = matrix
    method, path, body = op
    response = await call(client, method, path, as_user(ids, STUDENT_A), body)
    assert response.status_code == 403, response.text


@pytest.mark.asyncio
async def test_role_cannot_be_self_assigned(matrix):
    """API3/API5: a student cannot make themselves admin, neither via the admin
    operation nor via extra fields of their own profile or registration."""
    client, sessions, ids = matrix
    student = as_user(ids, STUDENT_A)
    assert (await client.patch(f"/api/admin/users/{ids[STUDENT_A]}/roles",
                               json={"role": "admin"}, headers=student)).status_code == 403
    assert (await client.patch("/api/users/me/name", json={"name": "X", "roles": ["admin"]},
                               headers=student)).status_code == 422
    assert (await client.post("/api/auth/register", json={
        "name": "Mallory", "age": 20, "city": "Минск", "email": "mallory@example.com",
        "password": "mallory-password", "roles": ["admin"],
    })).status_code == 422
    me = (await client.get("/api/auth/me", headers=student)).json()
    assert [role["name"] for role in me["roles"]] == ["user"]


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path", [
    ("PUT", "/api/users/1"),         # only GET and DELETE exist (admin)
    ("DELETE", "/api/events/1"),     # public read-only resource
    ("PUT", "/api/events/1"),
    ("DELETE", "/api/admin/users/1"),
])
async def test_method_change_does_not_open_operation(matrix, method, path):
    """API5: changing the HTTP method on a known address gives no access."""
    client, _, ids = matrix
    response = await client.request(method, path, headers=as_user(ids, STUDENT_A))
    assert response.status_code in (403, 405)


@pytest.mark.asyncio
@pytest.mark.parametrize("role,path", [
    (ADMIN, "/api/admin/users"),
    (ADMIN, "/api/users"),
    (ADMIN, "/api/users/1"),
    (ADMIN, "/api/support/admin/chats"),
    (ADMIN, "/api/admin/groups"),
    (EVENT_ADMIN, "/api/event-admin/events"),
    (ADMIN, "/api/event-admin/events"),
    (STUDENT_A, "/api/auth/me"),
    (STUDENT_A, "/api/users/count"),
])
async def test_allowed_cells_are_open(matrix, role, path):
    """Control: the "да" cells work, so 403 above is not a universal refusal."""
    client, _, ids = matrix
    assert (await client.get(path, headers=as_user(ids, role))).status_code == 200


# --- 403: object of another user (BOLA / IDOR, API1) --------------------------------

@pytest.mark.asyncio
async def test_idor_support_chat_of_another_student(matrix):
    client, sessions, ids = matrix
    owner, other = as_user(ids, STUDENT_A), as_user(ids, STUDENT_B)
    created = await client.post("/api/support/chats", json={"subject": "Мой вопрос"}, headers=owner)
    assert created.status_code in (200, 201)
    chat_id = created.json()["id"]

    # Read
    assert (await client.get(f"/api/support/chats/{chat_id}", headers=other)).status_code == 403
    assert (await client.get(f"/api/support/chats/{chat_id}/messages", headers=other)).status_code == 403
    # Change
    assert (await client.post(f"/api/support/chats/{chat_id}/read", json={}, headers=other)).status_code == 403
    # Delete (closing is the only way to end a chat)
    assert (await client.post(f"/api/support/chats/{chat_id}/close", json={}, headers=other)).status_code == 403
    # Lists do not leak the chat
    listed = (await client.get("/api/support/chats", headers=other)).json()
    assert chat_id not in [item["id"] for item in listed["items"]]

    owner_view = await client.get(f"/api/support/chats/{chat_id}", headers=owner)
    assert owner_view.status_code == 200
    assert owner_view.json()["status"] != "closed"
    # The administrator handles every chat.
    assert (await client.get(f"/api/support/chats/{chat_id}", headers=as_user(ids, ADMIN))).status_code == 200


@pytest.mark.asyncio
async def test_idor_foreign_submission_403(matrix):
    client, sessions, ids = matrix
    async with sessions.begin() as session:
        submission = EventSubmission(
            user_id=ids[STUDENT_A], title="Концерт студента А", venue_name="Клуб",
            starts_at=datetime.now(timezone.utc) + timedelta(days=10),
        )
        session.add(submission)
        await session.flush()
        submission_id = submission.id

    path = f"/api/users/me/event-submissions/{submission_id}"
    assert (await client.get(path, headers=as_user(ids, STUDENT_B))).status_code == 403
    own_list = (await client.get("/api/users/me/event-submissions", headers=as_user(ids, STUDENT_B))).json()
    assert own_list == []
    response = await client.get(path, headers=as_user(ids, STUDENT_A))
    assert response.status_code == 200
    assert response.json()["title"] == "Концерт студента А"


@pytest.mark.asyncio
async def test_idor_event_admin_cannot_touch_foreign_event(matrix):
    client, sessions, ids = matrix
    async with sessions.begin() as session:
        foreign_news = News(event_id=FOREIGN_EVENT, title="Новость чужого события",
                            event_admin_id=ids[ADMIN], is_global=False)
        session.add(foreign_news)
        await session.flush()
        news_id = foreign_news.id
    headers = as_user(ids, EVENT_ADMIN)
    base = f"/api/event-admin/events/{FOREIGN_EVENT}"

    # Read, change and delete the event and its news.
    assert (await client.patch(base, json={"title": "Взлом"}, headers=headers)).status_code == 403
    assert (await client.delete(base, headers=headers)).status_code == 403
    assert (await client.get(f"{base}/news", headers=headers)).status_code == 403
    assert (await client.post(f"{base}/news", json={"title": "Чужая"}, headers=headers)).status_code == 403
    assert (await client.get(f"{base}/news/{news_id}", headers=headers)).status_code == 403
    assert (await client.patch(f"{base}/news/{news_id}", json={"title": "Взлом"}, headers=headers)).status_code == 403
    assert (await client.delete(f"{base}/news/{news_id}", headers=headers)).status_code == 403
    # The news of a foreign event cannot be reached through the assigned event either.
    assert (await client.get(f"/api/event-admin/events/{ASSIGNED_EVENT}/news/{news_id}",
                             headers=headers)).status_code == 404

    async with sessions() as session:
        event = await session.get(Event, FOREIGN_EVENT)
        news = await session.get(News, news_id)
        assert event is not None and event.title == "Concert 2"
        assert news is not None and news.title == "Новость чужого события"


@pytest.mark.asyncio
async def test_idor_subscription_of_another_student(matrix):
    client, sessions, ids = matrix
    owner, other = as_user(ids, STUDENT_A), as_user(ids, STUDENT_B)
    path = f"/api/events/{ASSIGNED_EVENT}/subscription"
    assert (await client.post(path, headers=owner)).status_code == 201

    assert (await client.get(path, headers=other)).json() == {"subscribed": False}
    assert (await client.delete(path, headers=other)).status_code == 204
    assert (await client.get(path, headers=owner)).json() == {"subscribed": True}
    assert (await client.get("/api/users/me/events", headers=other)).json() == []
    async with sessions() as session:
        owners = (await session.scalars(select(Application.user_id).where(
            Application.event_id == ASSIGNED_EVENT))).all()
        assert owners == [ids[STUDENT_A]]


@pytest.mark.asyncio
async def test_idor_group_invite_link_of_another_student(matrix):
    client, sessions, ids = matrix

    class FakeTelegram:
        async def create_for_event(self, event, group_id):
            from app.services.telegram_groups import TelegramGroupResult
            return TelegramGroupResult(telegram_chat_id=-100, invite_url="https://t.me/+secret")

    from app.api.groups import get_telegram_group_service
    app.dependency_overrides[get_telegram_group_service] = FakeTelegram
    try:
        created = await client.post("/api/db/groups/", json={"event_id": ASSIGNED_EVENT},
                                    headers=as_user(ids, STUDENT_A))
    finally:
        app.dependency_overrides.pop(get_telegram_group_service, None)
    assert created.status_code == 201
    groups = (await client.get(f"/api/db/groups/?event_id={ASSIGNED_EVENT}",
                               headers=as_user(ids, STUDENT_B))).json()
    assert [group["telegram_invite_url"] for group in groups] == [None]


# --- WebSocket ------------------------------------------------------------------------

@pytest.mark.parametrize("path", ["/ws/notifications", "/ws/support"])
def test_websocket_requires_login(matrix, monkeypatch, path):
    _, sessions, _ = matrix
    monkeypatch.setattr("app.api.notifications_ws.async_session", sessions)
    monkeypatch.setattr("app.api.support_ws.async_session", sessions)
    with TestClient(app) as ws_client:
        with pytest.raises(WebSocketDisconnect) as closed:
            with ws_client.websocket_connect(path):
                pass
    assert closed.value.code == 1008
