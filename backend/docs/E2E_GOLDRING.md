# GoldRing E2E Integration — Design & Runbook

> **Issue:** #204 | **PR:** #246 | **Owner:** Dev A (Teodor)  
> **Status:** Implementat — mock mode activ; sandbox/prod după configurare Railway

---

## Arhitectură

```
Client
  │
  ▼
POST /api/v1/orders (orders.py)
  │
  ├─ is_paper=True  ─► _fill_paper_order()  ─► PortfolioHolding upsert
  │                                           ─► trade confirmation email + PDF
  │
  └─ is_paper=False ─► _assert_can_trade_live() (KYC check)
                     ─► goldring_client.place_order()
                          │
                          ├─ GOLDRING_MOCK_MODE=True  ─► MockGoldringClient
                          │                              (80% fill / 20% reject)
                          │
                          └─ GOLDRING_MOCK_MODE=False ─► HTTP → GoldRing API
                                                          retry 3× cu backoff
                                                          (1s, 2s) pe 5xx/timeout
                     ─► GoldringAuditLog row
                     ─► AuditEvent row (MiFID II)
```

---

## Variabile de mediu

| Variabilă | Dev/test | Prod (Railway) |
|---|---|---|
| `GOLDRING_MOCK_MODE` | `True` | `False` |
| `GOLDRING_API_KEY` | `""` (ignorat în mock) | cheie reală GoldRing |
| `GOLDRING_ENCRYPTION_KEY` | cheie Fernet de test | cheie Fernet separată de `KYC_ENCRYPTION_KEY` |
| `GOLDRING_TIMEOUT_SECONDS` | `5.0` | `10.0` |

> **Atenție:** `GOLDRING_ENCRYPTION_KEY` trebuie să fie o cheie Fernet validă (base64, 32 bytes).  
> Generare: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`

---

## Chain migrații Alembic

```
0018 (companies, Dev B)
  └─ 0019 goldring_user_keys   — ADD COLUMN users.goldring_api_key_enc / _secret_enc
       └─ 0020 goldring_audit_log  — CREATE TABLE goldring_audit_log
            └─ 0021 orders_idempotency_key — ADD COLUMN orders.idempotency_key + UNIQUE(user_id, idempotency_key)
```

---

## MockGoldringClient

- **Fill rate:** 80% (`random.random() < 0.8`)
- **Reject:** ridică `GoldringError("Insufficient market liquidity", status_code=422)`
- **Deterministă în CI:** fixture `random.seed(1)` → primul apel = 0.13 → fill garantat
- **Cancel:** întotdeauna succes

---

## Idempotency key

Clientul poate trimite `idempotency_key` (UUID v4, max 36 chars) în body-ul `POST /orders`.

- Dacă un ordin cu același `(user_id, idempotency_key)` există deja → răspuns `200 OK` cu ordinul existent
- Dacă nu → creare normală, răspuns `201 Created`
- Cheile sunt namespace-uite per user: același key de la doi useri diferiți creează două ordine distincte
- Ordine fără cheie (`null`) nu intră niciodată în conflict între ele (SQL: `NULL != NULL`)

```bash
# Primul apel — crează ordin
curl -X POST /api/v1/orders \
  -H "Authorization: Bearer <token>" \
  -d '{"ticker":"TLV","order_type":"buy","quantity":1,"price":15.0,
       "validity":"day","is_paper":true,"idempotency_key":"550e8400-e29b-41d4-a716-446655440000"}'
# → 201, {"id": 42, ...}

# Al doilea apel cu același key — returnează același ordin
curl -X POST /api/v1/orders \
  -H "Authorization: Bearer <token>" \
  -d '{"ticker":"TLV","order_type":"buy","quantity":1,"price":15.0,
       "validity":"day","is_paper":true,"idempotency_key":"550e8400-e29b-41d4-a716-446655440000"}'
# → 200, {"id": 42, ...}  ← același id, nicio dublă execuție
```

---

## Trade Confirmation Email (MiFID II)

La fiecare ordin paper executat (fill imediat), sistemul trimite un email cu:
- **Body HTML:** rezumat tranzacție (ticker, tip, cantitate, preț, valoare totală)
- **Atașament PDF:** confirmare detaliată generată cu fpdf2 (fără dependențe de sistem)

Provider routing (moștenit din `email.py`):
- Resend (HTTPS) dacă `RESEND_API_KEY` e setat — recomandat pe Railway
- SMTP fallback pentru dev local (MailHog)
- No-op dacă niciun provider nu e configurat (log info, fără eroare)

Fișiere relevante:
- `app/services/trade_confirmation.py` — `_build_pdf()` + `send_trade_confirmation()`
- `app/services/email.py` — `send_email_with_attachment()`

---

## Revocarea ordinelor la ștergerea contului

La `DELETE /api/v1/auth/me`, un `BackgroundTask` anulează toate ordinele live cu status
`pending`/`submitted` și `goldring_order_id` setat:

```python
# app/api/account.py
background_tasks.add_task(_revoke_live_orders, user.id, goldring_ids)
```

Retry: 2 încercări per ordin, erori logate ca `WARNING` (nu blochează ștergerea).

---

## Audit log (GoldRing)

Tabelul `goldring_audit_log` înregistrează fiecare apel GoldRing API:

| Coloană | Descriere |
|---|---|
| `action` | `place_order` / `cancel_order` |
| `order_id` | FK → orders.id (SET NULL la ștergerea ordinului) |
| `goldring_order_id` | ID-ul returnat de GoldRing |
| `request_payload` | JSON body trimis |
| `response_payload` | JSON body primit |
| `status_code` | HTTP status GoldRing |
| `error_msg` | Mesaj eroare (pe eșec) |

**Ordinele paper nu generează niciodată rânduri în `goldring_audit_log`.**

---

## Testare sandbox (după configurare Railway)

```bash
# 1. Setează variabile Railway
railway variables --set GOLDRING_MOCK_MODE=False
railway variables --set GOLDRING_API_KEY=<cheie_sandbox>

# 2. Redeploy
railway redeploy

# 3. Plasează ordin de test
curl -X POST https://api.dipn-invest.com/api/v1/orders \
  -H "Authorization: Bearer <token_kyc_approved>" \
  -d '{"ticker":"TLV","order_type":"buy","quantity":1,"price":15.0,"validity":"day","is_paper":false}'

# 4. Verifică audit log (admin endpoint sau direct DB)
# Așteptat: goldring_audit_log row cu action=place_order, status_code=200
# Așteptat: ordin cu status=submitted, goldring_order_id setat
```

---

## Erori și coduri HTTP

| Situație | HTTP | `detail.error` |
|---|---|---|
| KYC neaprobat, ordin live | 403 | `kyc_required_for_live_trading` |
| GoldRing API key lipsă | 503 | `goldring_not_configured` |
| GoldRing 4xx (ex. reject) | 502 | `goldring_error` |
| GoldRing 5xx / timeout după 3 retry | 502 | `goldring_unavailable` |
| Cantitate insuficientă (paper sell) | 400 | `insufficient_paper_quantity` |
| Quote BVB indisponibil (market order) | 404 | `ticker_quote_unavailable` |
