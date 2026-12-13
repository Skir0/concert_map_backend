"""User registration/authentication service tests, without PostgreSQL."""

from unittest.mock import AsyncMock

import jwt
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.user import User
from app.schemas.auth import RegisterRequest
from app.services import auth


@pytest.mark.asyncio
@pytest.mark.parametrize("duplicate", [False, True])
async def test_register_user_hashes_password_and_handles_duplicate(duplicate, caplog):
    data = RegisterRequest(name=" User ", age=25, city=" Minsk ",
                           email="USER@example.com", password="test-password")
    db = AsyncMock(spec=AsyncSession)
    db.scalar.return_value = None if duplicate else User(id=1)

    result = await auth.register_user(db, data)

    assert result is db.scalar.return_value
    values = db.scalar.call_args_list[0].args[0].compile().params
    assert values["email"] == "user@example.com"
    assert values["name"] == "User"
    assert values["city"] == "Minsk"
    assert "password" not in values
    assert auth.password_hasher.verify(data.password, values["password_hash"])
    db.commit.assert_awaited_once()
    assert data.password not in caplog.text
    assert data.email not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("exists,has_hash,password,accepted", [
    (True, True, "correct-password", True),
    (True, True, "wrong-password", False),
    (True, True, "", False),
    (False, False, "correct-password", False),
    (True, False, "correct-password", False),
])
async def test_authenticate_user(exists, has_hash, password, accepted, caplog):
    stored_hash = auth.password_hasher.hash("correct-password") if has_hash else None
    user = User(id=1, password_hash=stored_hash) if exists else None
    db = AsyncMock(spec=AsyncSession)
    db.scalar.return_value = user

    result = await auth.authenticate_user(db, "student@example.org", password)

    assert result is (user if accepted else None)
    db.commit.assert_not_awaited()
    assert "student@example.org" not in caplog.text
    assert "correct-password" not in caplog.text
    assert "wrong-password" not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("email", sorted(auth.DEMO_ACCOUNT_EMAILS) + ["ADMIN@example.com "])
@pytest.mark.parametrize("test_environment", [False, True])
async def test_demo_accounts_sign_in_only_in_test_environment(
    email, test_environment, monkeypatch, caplog,
):
    """SEC-01: a demo account never signs in outside test environments, even
    if a password was set for it in the database."""
    monkeypatch.setattr(settings, "seed_test_users", test_environment)
    user = User(id=2, password_hash=auth.password_hasher.hash("admin1234"))
    db = AsyncMock(spec=AsyncSession)
    db.scalar.return_value = user

    result = await auth.authenticate_user(db, email, "admin1234")

    assert result is (user if test_environment else None)
    assert "admin1234" not in caplog.text


@pytest.mark.parametrize("user_id", [1, 2147483647])
def test_access_token_contains_user_and_expiration(user_id):
    token = auth.create_access_token(user_id)
    claims = jwt.decode(token, settings.jwt_secret_key.get_secret_value(),
                        algorithms=[auth.JWT_ALGORITHM])
    assert claims["sub"] == str(user_id)
    assert claims["exp"] - claims["iat"] == settings.access_token_expire_minutes * 60
