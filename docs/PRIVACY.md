# DIPN Invest — Data Retention & Privacy Policy

## Account Deletion (GDPR Art. 17 — Right to Erasure)

When a user requests account deletion via `DELETE /api/v1/auth/me`:

1. **Immediate effect** — `is_active` is set to `false`; all active sessions (refresh tokens) are revoked. The user is logged out from all devices.
2. **30-day cool-off** — A recovery link valid for 30 days is emailed to the user. During this window the user can cancel deletion via `POST /api/v1/auth/recover-account`.
3. **Anonymization** — After 30 days, a daily background job anonymizes the record:
   - `email` → `deleted-{id}@dipn.local`
   - `password_hash`, `full_name`, `mfa_secret` → cleared
   - `pending_email` → cleared
   - The `users` row is **kept** (not hard-deleted) to preserve foreign-key integrity for order history and audit logs required by Romanian financial regulations.

## Why Not Hard-Delete?

Romanian law (Regulamentul BNR, MiFID II) requires brokers to retain order and transaction records for a minimum of **5 years**. Hard-deleting a user row would cascade and destroy this audit trail. Anonymization satisfies GDPR while meeting the legal retention requirement.

## Data We Store

| Data | Purpose | Retention |
|---|---|---|
| Email | Authentication, notifications | Until anonymized |
| Password hash | Authentication | Until anonymized |
| Full name | KYC, display | Until anonymized |
| KYC documents | Regulatory compliance | 5 years post-deletion |
| Order history | Legal/tax | 5 years post-deletion |
| IP / user-agent (sessions) | Security | 7 days (token expiry) |

## Contact

For data requests, contact: **privacy@dipn.ro**
