from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Committed defaults that are only acceptable for local dev/tests. The app
# refuses to boot outside development if any of these is still in effect —
# a forgotten env var would otherwise mean forgeable JWTs and KYC/broker-key
# encryption with a key that lives in the public repo.
_INSECURE_DEFAULTS = {
    "APP_SECRET_KEY": "change-me",
    "JWT_SECRET_KEY": "change-me-jwt-secret",
    "KYC_ENCRYPTION_KEY": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
    "GOLDRING_ENCRYPTION_KEY": "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB=",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_ENV: str = "development"
    APP_SECRET_KEY: str = "change-me"
    DEBUG: bool = False

    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_NAME: str = "dipn_invest"
    DB_USER: str = "dipn"
    DB_PASSWORD: str = "change-me"
    DATABASE_URL: str = "mysql+aiomysql://dipn:change-me@localhost:3306/dipn_invest"

    REDIS_URL: str = "redis://localhost:6379/0"

    JWT_SECRET_KEY: str = "change-me-jwt-secret"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    GOLDRING_API_KEY: str = ""
    # When True (default) all GoldRing calls go through MockGoldringClient.
    # Set False in prod when a real GoldRing API key is configured.
    GOLDRING_MOCK_MODE: bool = True
    # Fernet key for encrypting per-user GoldRing API keys at rest (#204).
    # Must differ from KYC_ENCRYPTION_KEY (separate blast-radius).
    # Generate: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    GOLDRING_ENCRYPTION_KEY: str = "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB="
    GOLDRING_TIMEOUT_SECONDS: float = 5.0

    GOOGLE_OAUTH_CLIENT_ID: str = ""
    GOOGLE_OAUTH_CLIENT_SECRET: str = ""
    GOOGLE_OAUTH_REDIRECT_URI: str = "http://localhost:5173/auth/google/callback"

    BVB_DATA_URL: str = "https://data.bvb.ro"
    BVB_API_KEY: str = ""
    # Set DEMO_MODE=true on Railway/Render until a real BVB API key is obtained.
    # Returns hardcoded mock quotes so the UI is not blank in production.
    DEMO_MODE: bool = False

    GEMINI_API_KEY: str = ""

    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_MB: int = 10

    FRONTEND_URL: str = "http://localhost:5173"

    SMTP_HOST: str = ""
    SMTP_PORT: int = 1025
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@dipn-invest.ro"
    SMTP_TLS: bool = False
    SMTP_STARTTLS: bool = False

    # Resend API (https://resend.com). When RESEND_API_KEY is set, all outbound
    # email goes through Resend's HTTPS API instead of SMTP — needed on PaaS
    # like Railway that block outbound SMTP ports (25/465/587).
    # RESEND_FROM defaults to "onboarding@resend.dev" which works without
    # domain verification — replace with a verified domain for production.
    RESEND_API_KEY: str = ""
    RESEND_FROM: str = "DIPN Invest <onboarding@resend.dev>"

    # When True, the notifications worker runs as a background asyncio task
    # inside the FastAPI process (so we don't need a second Railway service).
    # Set to False if running `python -m notifications.worker` as a separate
    # process (e.g. docker-compose with a worker service), otherwise both
    # consumers will double-fire on each Redis pubsub message.
    NOTIFICATIONS_WORKER_INPROCESS: bool = True

    # Hard gate on login: block users who haven't clicked the verify-email link.
    # Defaults True for prod. Set False on demos where SMTP isn't reliable
    # (users would otherwise be locked out if their verification email never
    # arrived). Also auto-verifies new registrations when False — there's no
    # point sending a verify email the user can't be required to click.
    REQUIRE_EMAIL_VERIFICATION: bool = True

    # Rate limits for auth endpoints (slowapi format: "N/period", e.g. "5/minute").
    # Override on Railway to tune per-environment without code changes.
    AUTH_LOGIN_RATE_LIMIT: str = "5/minute"
    AUTH_MFA_RATE_LIMIT: str = "5/minute"
    AUTH_FORGOT_PASSWORD_RATE_LIMIT: str = "3/hour"
    AUTH_RESET_PASSWORD_RATE_LIMIT: str = "5/minute"
    AUTH_CHANGE_PASSWORD_RATE_LIMIT: str = "5/minute"
    AUTH_MFA_SETUP_RATE_LIMIT: str = "3/minute"
    AUTH_MFA_VERIFY_RATE_LIMIT: str = "5/minute"
    AUTH_REGISTER_RATE_LIMIT: str = "10/hour"
    AUTH_REFRESH_RATE_LIMIT: str = "30/minute"
    AUTH_RESEND_VERIFICATION_RATE_LIMIT: str = "3/hour"
    AUTH_OAUTH_RATE_LIMIT: str = "10/minute"

    # Number of reverse proxies between the client and the app (Railway = 1).
    # Used to pick the trustworthy entry in X-Forwarded-For, counting from the
    # right. 0 = ignore the header entirely (direct exposure / local dev).
    TRUSTED_PROXY_COUNT: int = 1

    # Fernet key for encrypting KYC sensitive fields (CNP) at rest.
    # Generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # Must be set in prod; tests use a hardcoded dev key so they don't need .env.
    KYC_ENCRYPTION_KEY: str = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="

    # Face match score (0..1) above which auto-review approves. Tune on real data.
    # Separate threshold for rejection — scores in-between go to "needs_review".
    KYC_FACE_MATCH_THRESHOLD: float = 0.85
    KYC_FACE_MATCH_REJECT_THRESHOLD: float = 0.40

    # Cloudflare R2 (S3-compatible) for audit event archival (#213).
    # When empty, the daily archival job logs a warning and skips the upload.
    R2_ACCOUNT_ID: str = ""
    R2_ACCESS_KEY_ID: str = ""
    R2_SECRET_ACCESS_KEY: str = ""
    R2_BUCKET_NAME: str = ""

    # Stripe billing (#205). When STRIPE_SECRET_KEY is empty the checkout
    # endpoint falls back to stub upgrade (demo mode — no real charge).
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    STRIPE_PRICE_ID_MONTHLY: str = ""
    STRIPE_PRICE_ID_YEARLY: str = ""

    # Firebase Admin SDK (#285). Set FIREBASE_CREDENTIALS_JSON to the service-account
    # JSON (single-line string) and FIREBASE_PROJECT_ID to enable FCM pushes.
    # When empty, FCM dispatch is silently skipped.
    FIREBASE_PROJECT_ID: str = ""
    FIREBASE_CREDENTIALS_JSON: str = ""

    # OpenTelemetry (#210). Set OTEL_ENABLED=true and point
    # OTEL_EXPORTER_OTLP_ENDPOINT at a collector (Grafana Agent, OTEL
    # Collector, Jaeger, …) to enable distributed tracing + metrics export.
    # Defaults off so demo/test environments need no collector running.
    OTEL_ENABLED: bool = False
    OTEL_SERVICE_NAME: str = "dipn-invest-api"
    OTEL_EXPORTER_OTLP_ENDPOINT: str = "http://localhost:4318"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",")]

    @model_validator(mode="after")
    def _reject_insecure_defaults_outside_dev(self) -> "Settings":
        if self.APP_ENV in ("development", "test"):
            return self
        still_default = [
            name for name, default in _INSECURE_DEFAULTS.items()
            if getattr(self, name) == default
        ]
        if still_default:
            raise RuntimeError(
                f"Refusing to start with APP_ENV={self.APP_ENV!r}: "
                f"{', '.join(still_default)} still set to committed default value(s). "
                "Set real secrets via environment variables."
            )
        if "*" in self.cors_origins_list:
            raise RuntimeError(
                "Refusing to start: CORS_ORIGINS contains '*' — wildcard origins "
                "are not allowed with allow_credentials=True. List explicit origins."
            )
        return self


settings = Settings()
