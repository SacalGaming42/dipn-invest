import os
import tempfile
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from unittest.mock import AsyncMock, patch

# Import all models before anything else so Base.metadata is populated
import app.models.users  # noqa: F401
import app.models.refresh_tokens  # noqa: F401
import app.models.kyc_profile  # noqa: F401
import app.models.kyc_documents  # noqa: F401
import app.models.audit_events  # noqa: F401
import app.models.goldring_audit_log  # noqa: F401

from app.core.database import Base, get_db

# Redirect slowapi storage to memory so tests don't need a running Redis.
# Must happen before any test imports app.main (which wires up SlowAPIMiddleware).
from limits.storage import MemoryStorage
from limits.strategies import FixedWindowRateLimiter
from app.core.limiter import limiter as _slowapi_limiter
_test_storage = MemoryStorage()
_slowapi_limiter._storage = _test_storage
_slowapi_limiter._limiter = FixedWindowRateLimiter(_test_storage)


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """Clear in-memory rate-limit counters before each test so they don't accumulate."""
    _test_storage.reset()
    yield

# File-based SQLite — shared across all connections and event loops
_db_fd, _db_path = tempfile.mkstemp(suffix=".test.db")
os.close(_db_fd)
TEST_DB_URL = f"sqlite+aiosqlite:///{_db_path}"

engine = create_async_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
TestSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def override_get_db():
    async with TestSessionLocal() as session:
        yield session


@pytest.fixture(scope="session", autouse=True)
def setup_db():
    import asyncio

    async def _create():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_create())
    yield

    async def _drop():
        await engine.dispose()

    asyncio.run(_drop())
    try:
        os.unlink(_db_path)
    except OSError:
        pass


@pytest_asyncio.fixture
async def db():
    async with TestSessionLocal() as session:
        yield session


@pytest.fixture
def session_factory():
    """Expose the test sessionmaker so background-task code under test can
    open its own session on the same SQLite engine as the rest of the suite.
    """
    return TestSessionLocal


import fakeredis.aioredis as _fakeredis_aio
from app.api.deps import get_redis as _get_redis_dep

_fake_redis = _fakeredis_aio.FakeRedis(decode_responses=True)


async def override_get_redis():
    yield _fake_redis


@pytest.fixture
def fake_redis():
    """The fakeredis instance the app sees via get_redis. NB: inject as a
    fixture — importing tests.conftest from a test module re-executes this
    file under a second module name and corrupts the shared rate-limit store.
    """
    return _fake_redis


@pytest_asyncio.fixture
async def client():
    with patch("app.services.email.send_email", new_callable=AsyncMock):
        from app.main import app
        app.dependency_overrides[get_db] = override_get_db
        # Default fakeredis for everything redis-backed (rate-limit-free paths,
        # password-reset tokens, quote cache). Individual test files can still
        # install their own instance — per-test overrides win.
        app.dependency_overrides[_get_redis_dep] = override_get_redis
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac
        app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def seed_companies():
    """Seed the 15 BET blue-chip Company rows (the same canonical data that
    `scripts/seed_market.py` loads in prod) so company-profile endpoints have
    something to return.

    Function-scoped with explicit teardown: the test DB is a single shared
    file that is never truncated between tests, so we DELETE the rows we
    inserted on the way out. This keeps the companies table empty for tests
    that count it (e.g. test_company_stats.test_refresh_all_stats_persists,
    which asserts it touched exactly its own 2 rows).
    """
    from sqlalchemy import delete, select
    from app.models.company import Company
    from app.services.company_seed_data import BET_BLUE_CHIPS

    tickers = [c["ticker"] for c in BET_BLUE_CHIPS]
    async with TestSessionLocal() as session:
        existing = set(
            (await session.execute(select(Company.ticker).where(Company.ticker.in_(tickers))))
            .scalars()
            .all()
        )
        inserted = [c["ticker"] for c in BET_BLUE_CHIPS if c["ticker"] not in existing]
        for chip in BET_BLUE_CHIPS:
            if chip["ticker"] not in existing:
                session.add(Company(**chip))
        await session.commit()

    yield

    # Only remove what we inserted, so we never delete rows another fixture owns.
    if inserted:
        async with TestSessionLocal() as session:
            await session.execute(delete(Company).where(Company.ticker.in_(inserted)))
            await session.commit()
