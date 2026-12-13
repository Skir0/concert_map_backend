"""Regression tests for fixed OWASP findings (docs/security/owasp-review.md)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import httpx
import jwt
import pytest

from app.api import timepad_events
from app.core.config import settings
from app.main import app
from app.models import User
from app.services.auth import COOKIE_NAME, JWT_ALGORITHM, JWT_ISSUER, create_access_token

from tests.security.test_access_matrix import ADMIN, STUDENT_A, as_user, matrix  # noqa: F401


def token_with(**claims) -> str:
    payload = {"sub": "1", "exp": datetime.now(timezone.utc) + timedelta(minutes=5), **claims}
    return jwt.encode(payload, settings.jwt_secret_key.get_secret_value(), algorithm=JWT_ALGORITHM)


@pytest.mark.asyncio
async def test_logout_revokes_issued_tokens(matrix):
    """SEC-06: a copied token stops working after sign-out."""
    client, sessions, ids = matrix
    stolen_copy = as_user(ids, STUDENT_A)
    assert (await client.get("/api/auth/me", headers=stolen_copy)).status_code == 200

    response = await client.post("/api/auth/logout", headers=stolen_copy)
    assert response.status_code == 204
    assert "Max-Age=0" in response.headers["set-cookie"]

    assert (await client.get("/api/auth/me", headers=stolen_copy)).status_code == 401
    async with sessions() as session:
        assert (await session.get(User, ids[STUDENT_A])).auth_version == 1
    # Anonymous sign-out stays harmless.
    client.cookies.clear()
    assert (await client.post("/api/auth/logout")).status_code == 204


@pytest.mark.asyncio
@pytest.mark.parametrize("claims", [
    {},                               # no iss
    {"iss": "another-service"},       # foreign issuer
])
async def test_token_without_our_issuer_is_rejected(matrix, claims):
    """SEC-14: the server accepts only tokens issued by itself."""
    client, _, ids = matrix
    token = token_with(sub=str(ids[STUDENT_A]), auth_version=0, **claims)
    response = await client.get("/api/auth/me", headers={"Cookie": f"{COOKIE_NAME}={token}"})
    assert response.status_code == 401
    valid = token_with(sub=str(ids[STUDENT_A]), auth_version=0, iss=JWT_ISSUER)
    assert (await client.get("/api/auth/me", headers={"Cookie": f"{COOKIE_NAME}={valid}"})).status_code == 200


def test_access_token_contains_issuer():
    payload = jwt.decode(
        create_access_token(1), settings.jwt_secret_key.get_secret_value(),
        algorithms=[JWT_ALGORITHM], issuer=JWT_ISSUER,
    )
    assert payload["iss"] == JWT_ISSUER


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json", "/support-test"])
async def test_api_docs_are_closed_by_default(path):
    """SEC-08 (API9): no API documentation or test pages on the release stand."""
    assert settings.enable_api_docs is False
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
        assert (await client.get(path)).status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("upstream_status", [401, 403, 429, 500])
async def test_timepad_errors_are_not_passed_through(monkeypatch, upstream_status):
    """SEC-11 (API10): the client gets 502, not the status code of Timepad."""
    async def fail(*args, **kwargs):
        request = httpx.Request("GET", "https://api.timepad.ru/v1/events")
        raise httpx.HTTPStatusError(
            "upstream error", request=request,
            response=httpx.Response(upstream_status, request=request),
        )

    monkeypatch.setattr(timepad_events.timepad_service, "get_events", fail)
    monkeypatch.setattr(timepad_events.timepad_service, "get_event", fail)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
        for path in ("/api/timepad/events/", "/api/timepad/events/1"):
            response = await client.get(path)
            assert response.status_code == 502
            assert response.json() == {"detail": "Timepad API returned an error"}


@pytest.mark.asyncio
async def test_access_denial_is_logged_without_secrets(matrix, caplog):
    """SEC-15 (A09): 403 is logged with the user id; tokens are never logged."""
    client, _, ids = matrix
    headers = as_user(ids, STUDENT_A)
    with caplog.at_level(logging.INFO):
        assert (await client.get("/api/admin/users", headers=headers)).status_code == 403
        assert (await client.post("/api/auth/login", json={
            "email": "student-a@example.com", "password": "wrong-password",
        })).status_code == 401
    text = caplog.text
    assert f"Access denied: user_id={ids[STUDENT_A]} lacks role admin" in text
    assert "Authentication rejected" in text
    token = headers["Cookie"].split("=", 1)[1]
    assert token not in text and "eyJ" not in text
    assert "wrong-password" not in text
