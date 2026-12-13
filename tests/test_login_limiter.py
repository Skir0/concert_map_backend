import pytest
from fastapi import HTTPException

from app.services import login_limiter as limiter_module
from app.services.auth import COOKIE_NAME
from app.services.email_verification import serializer
from app.services.login_limiter import LoginLimiter


def test_limiter_blocks_after_max_failures_and_expires(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(limiter_module, "monotonic", lambda: now[0])
    limiter = LoginLimiter(max_failures=3, window_seconds=60)

    for _ in range(3):
        limiter.check("a@example.com")
        limiter.record_failure("a@example.com")
    with pytest.raises(HTTPException) as error:
        limiter.check("a@example.com")
    assert error.value.status_code == 429
    assert int(error.value.headers["Retry-After"]) > 0
    limiter.check("b@example.com")  # other emails are not affected

    now[0] += 61
    limiter.check("a@example.com")


def test_success_clears_failures_and_memory_is_bounded():
    limiter = LoginLimiter(max_failures=2, window_seconds=60, max_tracked=2)
    limiter.record_failure("a@example.com")
    limiter.record_success("a@example.com")
    limiter.record_failure("a@example.com")
    limiter.check("a@example.com")

    for email in ("b@example.com", "c@example.com", "d@example.com"):
        limiter.record_failure(email)
    assert len(limiter._failures) == 2


@pytest.mark.asyncio
async def test_login_returns_429_after_five_wrong_passwords(database_client):
    client, _ = database_client
    registration = {
        "name": "Студент", "age": 20, "city": "Минск",
        "email": "limited@example.com", "password": "correct-password",
    }
    assert (await client.post("/api/auth/register", json=registration)).status_code == 201
    assert (await client.get("/api/auth/verify-email", params={"token": serializer.dumps(1)})).status_code == 200

    for _ in range(5):
        response = await client.post("/api/auth/login", json={
            "email": registration["email"], "password": "wrong-password",
        })
        assert response.status_code == 401

    # Blocked even with the correct password, so guessing cannot continue.
    response = await client.post("/api/auth/login", json={
        "email": registration["email"], "password": registration["password"],
    })
    assert response.status_code == 429
    assert "Retry-After" in response.headers
    assert COOKIE_NAME not in client.cookies

    # Unknown emails are limited the same way and do not reveal registration.
    for _ in range(5):
        response = await client.post("/api/auth/login", json={
            "email": "nobody@example.com", "password": "wrong-password",
        })
        assert response.status_code == 401
    response = await client.post("/api/auth/login", json={
        "email": "nobody@example.com", "password": "wrong-password",
    })
    assert response.status_code == 429
