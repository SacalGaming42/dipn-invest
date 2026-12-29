![DIPN Invest: practice investing on the Bucharest Stock Exchange](docs/assets/banner.png)

# DIPN Invest

[![CI](https://github.com/SacalGaming42/dipn-invest/actions/workflows/ci.yml/badge.svg)](https://github.com/SacalGaming42/dipn-invest/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![MariaDB](https://img.shields.io/badge/MariaDB-003545?logo=mariadb&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-C6302B?logo=redis&logoColor=white)
![React 19](https://img.shields.io/badge/React_19-20232A?logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-0B1120?logo=tailwindcss&logoColor=38BDF8)

A web platform for retail investors on the Bucharest Stock Exchange (BVB): market data, portfolio tracking, paper trading, price alerts, investor education and an AI assistant, in Romanian and English.

[Features](#features) · [Screenshots](#screenshots) · [Engineering highlights](#engineering-highlights) · [Run it locally](#run-it-locally) · [Architecture](docs/ARCHITECTURE.md) · [Team](#team)

> **Student project.** Built by a team for the CST 201 course. It is not a licensed broker, holds no client money and gives no investment advice. Orders are simulated: the broker integration runs against a mock client.

## Features

| Area | What it does |
|---|---|
| **Market data** | 163 seeded BVB tickers, line and candlestick charts, RSI / MACD / SMA / Bollinger overlays, indices, top movers, screener, company financials |
| **Portfolio** | Holdings, P&L, performance against the BET index, dividends, risk view (volatility, VaR, sector concentration) |
| **Trading** | Paper market, limit, stop-limit and fill-or-kill orders. The live path has idempotency keys and an audit log, and talks to a mocked GoldRing broker API |
| **Alerts** | Price, percent-move and volume-spike alerts, delivered in-app and by email |
| **AI assistant** | Gemini chat with portfolio context, tool calling and streamed replies |
| **Identity** | JWT with rotating refresh tokens, TOTP two-factor login, Google sign-in, session management, GDPR account deletion |
| **KYC** | ID upload, OCR check of the national ID number, face matching, manual review for unclear cases |
| **Education** | 12 lessons with quizzes, plus a glossary of BVB terms |
| **Subscriptions** | Free and Premium tiers with Stripe billing, or a stubbed checkout when no Stripe key is set |

## Screenshots

| Dashboard | Ticker detail |
|---|---|
| ![Dashboard with the BET index chart and portfolio summary](docs/screenshots/dashboard.png) | ![Ticker page with a one-year candlestick chart](docs/screenshots/ticker.png) |
| **Portfolio risk** | **Landing page, dark theme** |
| ![Portfolio risk breakdown](docs/screenshots/portfolio-risk.png) | ![Landing page in the dark theme](docs/screenshots/landing-dark.png) |

The screenshots use the bundled seed data, and the price history in it is synthetic.

## Engineering highlights

- **Refresh-token reuse detection.** Tokens rotate on every use. Replaying a revoked token revokes all of that user's sessions. ([`auth.py`](backend/app/api/auth.py))
- **Refuses to start with default secrets.** Outside development, the API will not boot if a signing or encryption key still has its committed default. ([`config.py`](backend/app/core/config.py))
- **Layered market data.** Reads combine an intraday snapshot in Redis with daily quotes in MariaDB, so a failed scrape falls back to older data instead of an empty page. ([`bvb_feed.py`](backend/app/services/bvb_feed.py))
- **Verified model downloads.** Face-matching models are pinned to a commit and checked against a SHA-256 hash before loading. ([`kyc_verification.py`](backend/app/services/kyc_verification.py))
- **Rate limits that survive a Redis outage.** The limiter falls back to in-memory counters rather than letting every request through. ([`limiter.py`](backend/app/core/limiter.py))
- **Tested.** More than 300 backend tests run on every push, next to a full migration run against MariaDB and a frontend lint and build.

How the pieces fit together: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Run it locally

You need Docker, Python 3.12+ and Node.js 22+. The databases run in Docker; the API and the frontend run on your machine.

**1. Clone and configure**

```bash
git clone https://github.com/SacalGaming42/dipn-invest.git
cd dipn-invest
cp .env.example .env            # read by Docker Compose
cp .env.example backend/.env    # read by the API
docker compose up -d
```

The defaults work as they are. No API keys are needed.

**2. Start the API** (http://localhost:8000)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate       # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
python -m scripts.seed_market
python -m scripts.seed_education
uvicorn app.main:app --reload
```

Interactive API docs: http://localhost:8000/api/docs

**3. Start the frontend** (http://localhost:5173), in a second terminal

```bash
cd frontend
npm install
npm run dev
```

Register an account and you can place paper orders straight away. Outgoing email is caught by MailHog at http://localhost:8025.

<details>
<summary>Troubleshooting</summary>

- **Port 3306 is in use.** Set `DB_PORT` in `.env`, and the same port in `DATABASE_URL` in `backend/.env`.
- **The API cannot reach MariaDB.** The first start takes about 20 seconds. Wait until `docker compose ps` shows `healthy`.
- **KYC always asks for manual review.** Install [Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html) with the Romanian language pack. Everything else works without it.

</details>

### Tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest
```

The tests use SQLite and an in-memory Redis, so Docker is not required. For the frontend, run `npm run lint` and `npm run build`.

## Project layout

```
backend/
  app/api/         Route handlers, one module per feature
  app/services/    Business logic, integrations, background jobs
  app/models/      SQLAlchemy models
  app/schemas/     Pydantic schemas
  app/core/        Config, security, rate limiting, telemetry
  alembic/         Database migrations
  content/         Lessons, glossary and market seed data
  notifications/   Email and push notification worker
  tests/
frontend/src/
  pages/           One component per route
  components/      Shared UI
  services/        API client
  store/           Zustand stores
  i18n/            Romanian and English strings
docs/              Architecture, deployment, decisions, design mockups
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Deployment and configuration](docs/DEPLOYMENT.md)
- [Data retention and privacy](docs/PRIVACY.md)
- Decision records: [audit retention](docs/adr/ADR-011-audit-retention.md), [secrets management](docs/adr/ADR-012-secrets-management.md)
- [Broker key management design](docs/design/goldring-key-mgmt.md) (Romanian)
- [Early UI mockups](docs/designs/)

## Known limitations

- Live trading has only ever run against the mock broker client.
- TOTP secrets are stored unencrypted. National ID numbers and broker keys are encrypted.
- Notifications travel over Redis pub/sub, so events sent while the worker is down are lost.
- Face-match thresholds have not been validated on real ID and selfie pairs.
- Background jobs run inside the API process, so the app is limited to one replica.
- The frontend has no automated tests.

## Team

| | Area |
|---|---|
| [@SacalGaming42](https://github.com/SacalGaming42) (Luke) | Frontend, Docker, CI and deployment |
| [@IttuTeodor](https://github.com/IttuTeodor) | Auth, KYC, orders, API core, migrations |
| [@cristian220-amy](https://github.com/cristian220-amy) | Market data, portfolio, subscriptions, notifications, education |
| [@robysec](https://github.com/robysec) | Integration testing |

The project was developed in a private team repository in May and June 2026. This is a snapshot of it, so issue numbers in code comments refer to that repository.

## License

No license is granted. The code is published for viewing only, and all rights remain with its authors.
