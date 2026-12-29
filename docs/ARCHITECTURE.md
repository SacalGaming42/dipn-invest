# Architecture

DIPN Invest is a React single-page app backed by one FastAPI service. The service also runs the background jobs. MariaDB holds persistent data; Redis handles caching, rate limiting and notification events.

```mermaid
flowchart LR
    UI[React SPA] -->|REST, SSE| API[FastAPI service]
    API --> DB[(MariaDB)]
    API --> R[(Redis)]
    JOBS[Background jobs] --> DB
    JOBS --> R
    BVB[bvb.ro] --> JOBS
    YF[Yahoo Finance] --> JOBS
    RSS[News feeds] --> JOBS
    R -->|pub/sub| W[Notification worker]
    W --> DB
    W --> MAIL[Email, FCM push]
    API --> EXT[Gemini, Stripe, Google OAuth, GoldRing mock]
```

The jobs and the notification worker are drawn separately but run as asyncio tasks in the API process, started in [`main.py`](../backend/app/main.py). The worker can run on its own with `python -m notifications.worker` and `NOTIFICATIONS_WORKER_INPROCESS=false`.

## Backend

| Layer | Location | Role |
|---|---|---|
| Routes | `app/api/` | HTTP handling, authorization and most database queries |
| Services | `app/services/` | Integrations, calculations, background jobs |
| Models | `app/models/` | SQLAlchemy tables |
| Schemas | `app/schemas/` | Request and response validation |
| Core | `app/core/` | Settings, tokens, encryption, rate limits, logging, tracing |

Any module in `app/api/` that defines a `router` is registered automatically under `/api/v1`. This kept three people from editing the same route list.

The original design ([docx](DIPN_Invest_Architecture.docx), [pptx](DIPN_Invest_Architecture.pptx)) called for a repository layer between routes and the database. It was never built, and routes use the async session directly.

## Market data

| Source | When | Stored in |
|---|---|---|
| Bundled BVB snapshot and synthetic history | Seed script | `daily_quotes` |
| bvb.ro share table | Every 30 minutes during trading hours | Redis, 2-hour expiry |
| Yahoo Finance daily candles | Every weekday after close | `daily_quotes` |

A quote is read from `daily_quotes`, then overlaid with the Redis snapshot if one is fresh. Each row records its source, and the UI labels synthetic data. Setting `DEMO_MODE=true` turns off both external sources.

## Orders

1. The request is validated and saved as `pending`.
2. **Paper orders** fill immediately at the limit price or the latest quote. Stop-limit orders stay pending, and a job checks them every 30 seconds.
3. **Live orders** require approved KYC and go through `goldring_client`, which uses a mock unless `GOLDRING_MOCK_MODE=false`. Every call is written to an audit table. Live stop-limit orders are rejected, because the broker payload has no stop price.

An idempotency key, unique per user, stops a retried request from placing a second order.

## Authentication

- Access tokens last 30 minutes and are kept only in browser memory. Refresh tokens last 7 days and rotate on each use.
- The server stores refresh tokens as hashes. Reusing a revoked one ends all of the user's sessions.
- With two-factor login enabled, the password step returns a temporary token that is only valid for the TOTP step.
- Login, registration, password reset and similar endpoints are rate limited.

## KYC

After a user uploads their documents, a background task runs OCR on the ID and looks for the national ID number (CNP), then compares the ID portrait with the selfie. The result is `approved`, `rejected` or `needs_review`. Unclear cases go to an administrator. The CNP is encrypted in the database.

## Frontend

- Zustand holds the session and the paper/live mode. Other state stays in components.
- One Axios client attaches the access token. When it expires, concurrent requests share a single refresh call.
- Charts use TradingView's `lightweight-charts`.
- All UI text is in `src/i18n/locales/` (about 1,400 keys per language).

## CI

[GitHub Actions](../.github/workflows/ci.yml) runs on pushes and pull requests:

- **Frontend:** ESLint, type check, production build.
- **Backend:** all migrations against MariaDB, an import check, and the test suite.
