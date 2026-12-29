import asyncio
import importlib
import logging
import pkgutil
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

import redis.asyncio as aioredis

# Centralized logging setup — installs the handler, format, request-id filter,
# and log levels before any other module imports `logging` and snapshots the
# config. Must run before the app.api / app.services imports below.
from app.core.logging import RequestContextMiddleware, setup_logging
setup_logging()

from app.api.price_alerts import run_alert_poller
from app.core.config import settings
from app.core.limiter import limiter, rate_limit_exceeded_handler
from app.core.database import AsyncSessionLocal
from app.core.telemetry import configure_otel
from app.services.audit_logger import run_audit_archive_loop
from app.services.bvb_eod_yfinance import run_bvb_eod_loop
from app.services.bvb_intraday_persist import run_bvb_intraday_loop
from app.services.company_refresh import daily_refresh_loop as company_daily_refresh_loop
from app.services.gdpr_anonymizer import run_daily_loop
from app.services.news_feed import run_news_fetcher
from app.services.stop_limit_poller import run_stop_limit_poller
from app.services.stripe_reconcile import run_stripe_reconcile_loop

logger = logging.getLogger(__name__)


async def _run_worker_with_logging() -> None:
    # Import lazily so the worker module is only loaded when in-process mode is
    # enabled — keeps the cold-start cheap and avoids logging.basicConfig
    # interference for users running with INPROCESS=False.
    from notifications.worker import main as worker_main
    try:
        await worker_main()
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Notifications worker crashed — events will stop being delivered")


async def _run_alert_poller_with_logging() -> None:
    redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        await run_alert_poller(AsyncSessionLocal, redis)
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Alert poller crashed — price alerts will not fire")
    finally:
        await redis.aclose()


@asynccontextmanager
async def lifespan(app: FastAPI):
    background_tasks: list[asyncio.Task] = [
        asyncio.create_task(run_audit_archive_loop(), name="audit_archive_loop"),
        asyncio.create_task(run_daily_loop(), name="gdpr_daily_loop"),
        asyncio.create_task(_run_alert_poller_with_logging(), name="alert_poller"),
        asyncio.create_task(run_stop_limit_poller(), name="stop_limit_poller"),
        asyncio.create_task(run_news_fetcher(), name="news_fetcher"),
        asyncio.create_task(run_stripe_reconcile_loop(), name="stripe_reconcile"),
        asyncio.create_task(company_daily_refresh_loop(), name="company_daily_refresh"),
        asyncio.create_task(run_bvb_intraday_loop(), name="bvb_intraday_loop"),
        asyncio.create_task(run_bvb_eod_loop(), name="bvb_eod_loop"),
    ]
    if settings.NOTIFICATIONS_WORKER_INPROCESS:
        background_tasks.append(
            asyncio.create_task(_run_worker_with_logging(), name="notifications_worker")
        )

    yield

    for task in background_tasks:
        task.cancel()
    for task in background_tasks:
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="DIPN Invest API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs" if settings.DEBUG else None,
    redoc_url="/api/redoc" if settings.DEBUG else None,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds HSTS + content-type sniffing protection on every response.
    Closes Burp finding 'Strict transport security not enforced' on the API."""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains",
        )
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response


app.add_middleware(SecurityHeadersMiddleware)
# Request-context middleware sits *outermost* (added last → runs first) so the
# request_id is set before any other middleware runs and the access log line
# captures the final status, including failures inside other middlewares.
app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _autodiscover_routers() -> None:
    api_path = Path(__file__).parent / "api"
    package = "app.api"
    for module_info in pkgutil.iter_modules([str(api_path)]):
        module = importlib.import_module(f"{package}.{module_info.name}")
        if hasattr(module, "router"):
            app.include_router(module.router, prefix="/api/v1")


_autodiscover_routers()
configure_otel(app)
