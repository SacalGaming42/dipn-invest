# ADR-012 — Secrets Management: Stay on Railway Env Vars (for now)

**Status:** Accepted  
**Date:** 2026-05-31  
**Author:** Luke (@SacalGaming42)  
**Closes:** #214

---

## Context

The architecture target state lists "Managed secrets (Vault or cloud KMS)". Today every secret is a **Railway environment variable**, injected into the backend process at boot and read through `app/core/config.py` (pydantic-settings).

Current secret inventory (~14, all in Railway env):

| Category | Vars |
|---|---|
| App / auth | `APP_SECRET_KEY`, `JWT_SECRET_KEY` |
| Database / cache | `DB_PASSWORD`, `DATABASE_URL`, `REDIS_URL` |
| Broker (GoldRing) | `GOLDRING_API_KEY`, `GOLDRING_ENCRYPTION_KEY` |
| OAuth | `GOOGLE_OAUTH_CLIENT_SECRET` |
| Market / AI | `BVB_API_KEY`, `GEMINI_API_KEY` |
| Email | `SMTP_PASSWORD`, `RESEND_API_KEY` |
| KYC | `KYC_ENCRYPTION_KEY` |
| Object storage | `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` |
| Billing | `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` |

Env vars work for the MVP but don't give us audited rotation, scoped per-service access, or a change history. The question (issue #214): adopt a dedicated secrets manager now, or stay on Railway env until we move off Railway?

---

## Decision

**Stay on Railway environment variables for now.** Do **not** adopt Vault / Doppler / Infisical at this stage.

Rationale:

- **No current requirement** drives a secrets manager. We are a single-environment, pre-revenue project with one backend service and a three-person dev team. There is no audited-rotation or scoped-access obligation today.
- **Railway env vars already cover the basics:** secrets are not in the repo (loaded via `config.py` from the environment), are encrypted at rest by Railway, and are injected only into our service.
- **A secrets manager adds cost for zero present payoff:** another dependency, CI wiring, a sync step on every deploy, and a new failure mode — none of which buys us anything until we have multiple environments/services or a compliance trigger.
- **The natural adoption point is the cloud migration**, not before. Migrating secrets and standing up a manager is the same kind of work as the cloud move; doing it now means doing it twice.

### Decision matrix

| Option | Cost | Pros | Cons | Verdict |
|---|---|---|---|---|
| **Railway env (stay)** | Free | Already in place; no new deps; encrypted at rest; not in repo | No audited rotation; no scoped access; no change history | **Chosen** |
| Doppler | Free ≤ 5 envs | Clean UX, CI integration, rotation, change log | Extra dep + deploy sync step; SaaS dependency | Revisit at cloud move |
| Infisical | Free OSS (self-host) | OSS, self-hostable, no vendor lock | We'd have to host + maintain it ourselves | Overkill now |
| HashiCorp Vault | Infra cost | Industry standard, dynamic secrets | Heavy to run; far beyond our scale | No |

### Revisit triggers

Reopen this decision (migrate, default to **Doppler**) when **any** of these become true:

1. We move off Railway to a general cloud (AWS/GCP/Azure) — bundle secrets into that migration.
2. We add a second deploy environment (staging/prod split) that needs different secret sets.
3. A compliance requirement (audited secret rotation / scoped access) lands — e.g. real GoldRing production execution or an ASF obligation.
4. The team grows past the point where "who can see prod secrets" needs to be scoped per person.

---

## Consequences

**Positive:**
- Zero added complexity, cost, or new dependency.
- Keeps focus on shipping features under the project deadline.
- Secrets stay out of the repo and encrypted at rest, which is sufficient for the current threat model.

**Negative / Trade-offs:**
- No audited rotation: rotating a leaked key is a manual Railway dashboard edit with no built-in log of who changed what / when.
- No scoped access: anyone with Railway project access sees all secrets.
- No change history on secret values.

These are **accepted** for the MVP stage and explicitly revisited at the triggers above.

---

## Operational notes (while on Railway)

- Secrets live only in Railway project variables — never in the repo, never in `.env` committed files (`.env` is git-ignored; `.env.example` lists keys with placeholder values).
- Rotation is manual: update the variable in the Railway dashboard, redeploy. Document any rotation in `docs/ops/` if it follows a suspected leak.
- `KYC_ENCRYPTION_KEY` and `GOLDRING_ENCRYPTION_KEY` are the highest-impact secrets (decrypt CNPs / broker creds) — rotating either requires a re-encryption migration, so treat with care.
