# ADR-011 — Audit Event Retention Policy (MiFID II)

**Status:** Accepted  
**Date:** 2026-05-14  
**Author:** Teodor Ittu (@IttuTeodor)  
**Closes:** #207

---

## Context

MiFID II Article 25 requires investment firms to keep records of all transactions and order-related communications for **5 years**. DIPN&Invest executes orders through GoldRing on behalf of users, so every `login`, `logout`, `order_placed`, and `kyc_submitted` event constitutes a compliance-relevant record.

Current state: events exist only in structlog stdout output, which is lost at redeploy on Railway.

---

## Decision

Introduce a durable `audit_events` table (migration 0015) populated synchronously within the same DB transaction as each business operation. Events older than 30 days are archived daily to Cloudflare R2 object storage (S3-compatible) and deleted from the local DB; retained in R2 for 5 years via bucket lifecycle rules.

### Event types recorded

| Event | Trigger | Payload |
|---|---|---|
| `login` | Successful password or MFA login | — |
| `logout` | Explicit logout (refresh token revoked) | — |
| `order_placed` | Real order submitted to GoldRing | `order_id`, `ticker`, `order_type`, `quantity` |
| `kyc_submitted` | User uploads first KYC document | — |

Paper orders are **not** recorded — they are simulated internally without touching the GoldRing API.

### Retention tiers

| Tier | Location | Duration |
|---|---|---|
| Hot | `audit_events` (MySQL/SQLite) | 0–30 days |
| Cold | Cloudflare R2 (`audit/<date>-batch.jsonl`) | 5 years |

R2 bucket lifecycle rule: `ExpirationDays = 1825` (5 years × 365).

### Archival job

`run_audit_archive_loop()` runs as a background asyncio task in the FastAPI process, waking every 24 hours. When R2 credentials (`R2_BUCKET_NAME`) are absent, it logs a warning and skips — no data is deleted from the local DB. The actual R2 upload is wired in issue #213.

---

## Consequences

**Positive:**
- Compliance with MiFID II 5-year retention requirement.
- Audit trail survives redeploys and pod restarts.
- Archival keeps the hot DB table small (≤ 30 days of events).
- Fail-safe: skips archival (and does NOT delete local rows) when R2 is not configured.

**Negative / Trade-offs:**
- Each auditable request does one extra DB INSERT in the same transaction — negligible latency (~1 ms).
- Cold archive is append-only JSONL; querying it requires downloading the batch file. Acceptable for compliance audits (infrequent, offline).
- No anonymization of IP addresses in the archive — acceptable under MiFID II (IPs are required for order provenance) but noted for future GDPR review.

---

## Restore Drill (quarterly)

1. Download a JSONL batch from R2: `aws s3 cp s3://<bucket>/audit/2026-04-01-batch.jsonl .`
2. Verify row count matches the archived count logged at archival time.
3. Spot-check 5 random rows for expected fields (`user_id`, `event_type`, `created_at`).
4. Log outcome in `docs/ops/restore-drills.md`.
