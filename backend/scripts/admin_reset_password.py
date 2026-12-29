"""Admin one-shot password reset.

Usage (interactive, recommended — password prompted, never logged):
    python -m scripts.admin_reset_password --email user@example.com

Usage (non-interactive, e.g. CI/CD):
    python -m scripts.admin_reset_password --email user@example.com --password "newpass" --yes

Effects:
  1. Hash the new password with the same bcrypt function the app uses
  2. UPDATE users SET password_hash=... WHERE email=...
  3. Revoke all refresh tokens for that user (old sessions can't continue)
  4. Mark email_verified=True (admin reset implies the email is theirs)

Designed to run against any DATABASE_URL — local, staging, prod via Railway
shell or `railway run`. Always asks for explicit "y" confirmation unless
--yes is passed. Never prints the new password.
"""
import argparse
import asyncio
import getpass
import sys
from pathlib import Path

# Allow running from backend/ directly
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.core.config import settings
from app.core.security import hash_password
from app.models.refresh_tokens import RefreshToken
from app.models.users import User


async def reset(email: str, new_password: str) -> int:
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    async with session_maker() as session:
        result = await session.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if not user:
            print(f"ERROR: no user with email '{email}'")
            return 1

        user.password_hash = hash_password(new_password)
        if not user.email_verified:
            user.email_verified = True
            user.email_verified_at = datetime.now(timezone.utc)
            print(f"  also: marked email_verified=True for user {user.id}")

        revoked = await session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user.id, RefreshToken.is_revoked.is_(False))
            .values(is_revoked=True)
        )
        await session.commit()

        print(f"OK: password reset for user_id={user.id} email='{user.email}'")
        print(f"OK: revoked {revoked.rowcount} active refresh token(s)")

    await engine.dispose()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Admin one-shot password reset.")
    parser.add_argument("--email", required=True, help="Email of the user to reset")
    parser.add_argument("--password", help="New password (omit to be prompted; leaks via shell history — prefer --password-stdin)")
    parser.add_argument("--password-stdin", action="store_true",
                        help="Read the new password from the first line of stdin")
    parser.add_argument("--yes", action="store_true", help="Skip confirmation prompt")
    args = parser.parse_args()

    if args.password:
        # NB: a password passed via argv lands in shell history and `ps`
        # output. Prefer the interactive prompt, or pipe via stdin:
        #   echo "$NEWPASS" | python -m scripts.admin_reset_password --email ... --password-stdin --yes
        new_password = args.password
    elif args.password_stdin:
        new_password = sys.stdin.readline().rstrip("\n")
    else:
        new_password = getpass.getpass("New password: ")
        confirm = getpass.getpass("Confirm new password: ")
        if new_password != confirm:
            print("ERROR: passwords do not match")
            return 1

    if len(new_password) < 8:
        print("ERROR: password must be at least 8 characters")
        return 1

    if not args.yes:
        print(f"\nAbout to reset password for: {args.email}")
        print(f"Database: {settings.DATABASE_URL.split('@')[-1] if '@' in settings.DATABASE_URL else '(local)'}")
        print("This will also revoke all active sessions for that user.")
        confirm = input("Proceed? [y/N]: ").strip().lower()
        if confirm != "y":
            print("Cancelled.")
            return 0

    return asyncio.run(reset(args.email, new_password))


if __name__ == "__main__":
    sys.exit(main())
