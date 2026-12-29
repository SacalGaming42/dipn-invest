"""Promote a user to admin role.

Usage:
    python -m scripts.promote_admin --email user@example.com

Effects:
  UPDATE users SET role='admin' WHERE email=...

Designed for one-shot use on Railway/Render shell after initial deploy
to grant admin access (e.g. to the project owner). Idempotent: re-running
on an already-admin user is a no-op.
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.models  # noqa: F401 — register all ORM classes
from app.core.config import settings
from app.models.users import User


async def promote(email: str) -> int:
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    async with session_maker() as session:
        result = await session.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if not user:
            print(f"ERROR: no user with email '{email}'")
            return 1

        if user.role == "admin":
            print(f"User {email} (id={user.id}) is already admin — no change.")
            return 0

        previous = user.role
        user.role = "admin"
        await session.commit()
        print(f"User {email} (id={user.id}) promoted: {previous} -> admin")

    await engine.dispose()
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Promote a user to admin role.")
    parser.add_argument("--email", required=True, help="Email of the user to promote")
    parser.add_argument("--yes", action="store_true", help="Skip confirmation prompt")
    args = parser.parse_args()

    if not args.yes:
        # Privilege escalation against whatever DATABASE_URL points at —
        # show the target so a mixed-up shell doesn't promote on prod.
        db_label = settings.DATABASE_URL.split("@")[-1] if "@" in settings.DATABASE_URL else "(local)"
        print(f"About to promote '{args.email}' to admin on database: {db_label}")
        if input("Proceed? [y/N]: ").strip().lower() != "y":
            print("Cancelled.")
            sys.exit(0)

    exit_code = asyncio.run(promote(args.email))
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
