# Deployment

The team ran the API, MariaDB and Redis on Railway and the frontend as a static site on Render. Any host that can run a Docker image and serve static files will work.

## API

Build from `backend/` using its [Dockerfile](../backend/Dockerfile). The container applies migrations and then starts the server on `$PORT` (default 8000). The health check is `GET /api/v1/health`.

Run **one replica**. Migrations run at startup and background jobs run in the API process, so a second replica would duplicate both.

### Required settings

| Variable | Value |
|---|---|
| `APP_ENV` | `production` |
| `DATABASE_URL` | `mysql+aiomysql://user:password@host:3306/dbname` |
| `REDIS_URL` | `redis://host:6379/0` |
| `APP_SECRET_KEY`, `JWT_SECRET_KEY` | A different random value for each: `openssl rand -hex 32` |
| `KYC_ENCRYPTION_KEY`, `GOLDRING_ENCRYPTION_KEY` | A different Fernet key for each (command below) |
| `FRONTEND_URL` | Public frontend URL, without a trailing slash |
| `CORS_ORIGINS` | The same URL. Separate several with commas; `*` is rejected |
| `TRUSTED_PROXY_COUNT` | Number of reverse proxies in front of the API (default 1) |

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep the encryption keys safe. If one is lost, the data it encrypted cannot be read.

### Optional settings

| Feature | Variables | Without them |
|---|---|---|
| Email | `RESEND_API_KEY` and `RESEND_FROM`, or `SMTP_*` | No email is sent. Set `REQUIRE_EMAIL_VERIFICATION=false`, or new users cannot log in |
| AI assistant | `GEMINI_API_KEY` | Chat is unavailable |
| Google sign-in | `GOOGLE_OAUTH_*` | Google sign-in is unavailable |
| Billing | `STRIPE_*` | Checkout is simulated |
| Push | `FIREBASE_*` | Push is skipped |
| Audit archive | `R2_*` | Audit events stay in the database |
| Tracing | `OTEL_*` | Off |

Uploaded KYC documents are written to `UPLOAD_DIR` (default `./uploads`). Point it at a persistent volume, or they are lost on every deploy.

### First run

In the API container:

```bash
python -m scripts.seed_market
python -m scripts.seed_education
python -m scripts.promote_admin --email you@example.com
```

## Frontend

Build from `frontend/` with `npm install && npm run build` and serve `dist/`.

- Set `VITE_API_BASE_URL` to `https://<api-host>/api/v1` **before building**. It is compiled into the bundle.
- Send unknown paths to `/index.html`. `vercel.json` and `public/_redirects` already do this on Vercel and Netlify. On Render, add the rewrite rule in the dashboard.
