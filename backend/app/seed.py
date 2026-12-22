"""Creates the two test logins (admin and demo fan) from the environment.

Why: signup can only create fans, so the first admin has to come from the server
side. Safe to run on every start: an existing account is updated, not duplicated.
Run with: python -m app.seed
"""

import asyncio

from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.db import make_engine, make_sessionmaker
from app.models import User
from app.security import hash_password


async def seed() -> None:
    settings = get_settings()
    accounts = [
        ("Admin", settings.admin_email, settings.admin_password, "admin"),
        ("Demo Fan", settings.demo_fan_email, settings.demo_fan_password, "fan"),
    ]
    engine = make_engine(settings.database_url)
    async with make_sessionmaker(engine)() as session:
        for name, email, password, role in accounts:
            values = {"name": name, "role": role, "password_hash": await hash_password(password)}
            statement = insert(User).values(email=email.lower(), **values)
            await session.execute(
                statement.on_conflict_do_update(index_elements=[User.email], set_=values)
            )
        await session.commit()
    await engine.dispose()
    print(f"seeded test logins: {settings.admin_email} (admin), {settings.demo_fan_email} (fan)")


if __name__ == "__main__":
    asyncio.run(seed())
