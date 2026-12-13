"""Create or update test users for access tests. Test environments only.

Runs only when SEED_TEST_USERS=true. The password for every test user is taken
from TEST_PASSWORD (at least 12 characters) and is never stored in the
repository. Usage, from the repository root or the backend container:

    SEED_TEST_USERS=true TEST_PASSWORD=... python -m scripts.seed_test_users

Users (docs/security/access-matrix.md):
    user@example.com         role user         — student A
    user-b@example.com       role user         — student B
    event-admin@example.com  roles user, event-admin
    admin@example.com        role admin
"""

import asyncio
import logging
import os
import sys

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db.database import async_session
from app.models.rbac import Role, user_roles
from app.models.user import User
from app.services.auth import password_hasher


logger = logging.getLogger("seed_test_users")

TEST_USERS = (
    ("user@example.com", "Test Student A", ("user",)),
    ("user-b@example.com", "Test Student B", ("user",)),
    ("event-admin@example.com", "Test Event Admin", ("user", "event-admin")),
    ("admin@example.com", "Test Admin", ("admin",)),
)


async def seed(password: str) -> None:
    password_hash = password_hasher.hash(password)
    async with async_session() as db:
        roles = {
            role.name: role.id
            for role in (await db.scalars(select(Role))).all()
        }
        for email, name, role_names in TEST_USERS:
            missing = [name for name in role_names if name not in roles]
            if missing:
                raise RuntimeError(f"Roles are missing, run migrations first: {missing}")
            user = await db.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(name=name, age=25, city="Минск", email=email)
                db.add(user)
            user.password_hash = password_hash
            user.virify = True
            await db.flush()
            for role_name in role_names:
                await db.execute(
                    insert(user_roles)
                    .values(user_id=user.id, role_id=roles[role_name])
                    .on_conflict_do_nothing()
                )
            logger.info("Test user ready: %s %s", email, ",".join(role_names))
        await db.commit()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    if os.getenv("SEED_TEST_USERS", "").lower() != "true":
        logger.info("SEED_TEST_USERS is not true; test users are not created")
        return 0
    password = os.getenv("TEST_PASSWORD", "")
    if len(password) < 12:
        logger.error("TEST_PASSWORD must be set and contain at least 12 characters")
        return 1
    asyncio.run(seed(password))
    return 0


if __name__ == "__main__":
    sys.exit(main())
