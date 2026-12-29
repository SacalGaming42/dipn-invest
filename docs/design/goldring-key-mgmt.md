# GoldRing API Key Management — Design Doc

**Owner:** Teodor Ittu (@IttuTeodor)
**Revisor:** Luca Sacal (@SacalGaming42)
**Status:** Approved — implementare deblocată (Luca, 2026-05-15)
**Closes:** #191

---

## Context

`app/api/orders.py:215` expune `_get_goldring_api_key(user)` care returnează un singur `GOLDRING_API_KEY`
global din settings. Toți utilizatorii activi share-uiesc aceeași cheie broker — inacceptabil la scale
din perspectivă de compliance, audit-trail și separare de fonduri.

Înainte de implementare, avem nevoie de decizie clară pe 6 subiecte.

---

## 1. Per-user vs App-global?

**Recomandare: App-global pentru launch, infrastructură per-user adăugată post-MVP.**

| Criteriu | Per-user | App-global |
|---|---|---|
| UX | Utilizatorul trebuie să aibă cont GoldRing separat și să copieze manual API key-ul | KYC aprobat = gata de tranzacționare |
| Compliance | Separare clară de fonduri per cont | Omnibus account — cerințe MiFID II mai stricte |
| Audit | Nativ per-user | Necesită ledger intern obligatoriu |
| Time-to-demo | Luni (onboarding flow, UI, validare cheie) | Zile (1 env var + ledger simplu) |

**Decizie:** DIPN&Invest funcționează ca intermediar cu un singur cont broker corporativ la GoldRing.
Toți utilizatorii tranzacționează prin acest cont; intern menținem un ledger per-user (cumpărare/vânzare
de unități, nu de acțiuni reale). Aceasta e modelul standard pentru platformele retail de tip "fractional
shares" și pentru startups pre-licențiere ANSF.

Viitor (post-MVP, după licențiere): opțional per-user key în Settings, dacă GoldRing oferă API
multi-tenant. Infrastructura DB (coloane nullable pe `User`) se adaugă acum pentru a evita o migrație
disruptivă mai târziu.

---

## 2. Storage

**Recomandare: Fernet at-rest, cheie separată de `KYC_ENCRYPTION_KEY`.**

- Câmpuri noi pe `User` (nullable, pentru viitoarea opțiune per-user):
  - `goldring_api_key_enc: bytes | None` — cheia API criptată Fernet
  - `goldring_api_secret_enc: bytes | None` — secretul API criptat Fernet
- Cheia de decriptare: `GOLDRING_ENCRYPTION_KEY` (env var pe Railway, separată de `KYC_ENCRYPTION_KEY`)
  - Separarea cheilor limitează blast radius dacă o cheie e compromisă
- Cheia corporativă globală rămâne **exclusiv în env**: `GOLDRING_API_KEY` (string plain) pe Railway;
  niciodată în DB, niciodată în cod
- `_get_goldring_api_key(user)` devine:
  1. Dacă `user.goldring_api_key_enc` is not None → decriptare Fernet (per-user, post-MVP)
  2. Altfel → `settings.GOLDRING_API_KEY` (app-global, launch)

---

## 3. Onboarding Flow

**Launch (app-global):** Niciun flow de onboarding pentru utilizator. KYC aprobat → tranzacționare
activă automat. Cheia globală e configurată o dată de admin în Railway dashboard.

**Post-MVP (per-user):**

```
Settings → tab "Conexiune Broker"
  ├─ Form: API Key + API Secret (input type="password")
  ├─ Buton "Salvează" → POST /auth/me/broker-connection
  │    ├─ Validare: ping GoldRing /account endpoint cu cheia furnizată
  │    ├─ Dacă valid: criptare Fernet → salvare în goldring_api_key_enc
  │    └─ Răspuns: {"status": "connected", "account_name": "..."}
  └─ Buton "Deconectează" → DELETE /auth/me/broker-connection
       └─ Setează goldring_api_key_enc = NULL
```

Validarea cheii la salvare e obligatorie — nu stocăm chei invalide.

---

## 4. Revocation la ștergere cont

**Recomandare: două acțiuni sincrone la `DELETE /auth/me`.**

1. **Anulare ordine active:** `goldring_client.cancel_order()` pentru fiecare `Order` cu
   `status IN ('pending', 'open')` și `is_paper=False` al userului. Rulat ca background task
   (timeout 10s per ordin, cu retry x1).
2. **Ștergere cheie per-user (post-MVP):** `user.goldring_api_key_enc = None`,
   `user.goldring_api_secret_enc = None` — înainte de commit-ul de soft-delete.
3. **Cheia app-global nu se atinge** — aparține DIPN&Invest, nu utilizatorului.

GDPR (dreptul la ștergere): datele de ordine rămân în DB pentru obligații de raportare (MiFID II
impune 5 ani), dar `goldring_api_key_enc` se șterge imediat (acesta e PII/secret).

---

## 5. Audit Log

**Recomandare: tabel dedicat `goldring_audit_log`, orice utilizare a cheii înregistrată.**

```sql
CREATE TABLE goldring_audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    action      VARCHAR(50) NOT NULL,   -- 'place_order' | 'cancel_order' | 'key_rotation'
    order_id    INTEGER REFERENCES orders(id),
    goldring_order_id VARCHAR(100),
    request_payload  TEXT,             -- JSON, fără câmpuri sensibile
    response_payload TEXT,             -- JSON
    status_code INTEGER,
    error_msg   TEXT,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

Logăm: succes, eșec GoldRing (timeout, 4xx, 5xx), revocări de cheie. Nu logăm cheia în sine.
Util pentru: dispute resolution, debugging, raportare MiFID II.

**Paper orders nu se logează în `goldring_audit_log`.** Ordinele paper sunt simulate intern, fără atingerea GoldRing API (fill instant, simulator local). Audit log se scrie exclusiv pentru `Order.is_paper=False`.

---

## 6. Mock Provider pentru Demo

**Recomandare: `MockGoldringClient` în `app/services/goldring_client.py`, activat prin env var.**

```python
GOLDRING_MOCK_MODE = True  # env var; implicit True în dev/CI, False în prod
```

Comportament mock:
- **80% șansă fill** după 2 secunde delay simulat
- **20% șansă reject** cu eroare `"Insufficient market liquidity"`
- `orderId` generat random (`"MOCK-{uuid4().hex[:8].upper()}"`)
- `cancel_order` → returnează întotdeauna succes instant

Aceasta permite demo end-to-end complet fără parteneriat GoldRing live. Activat implicit în
`pytest` (override prin `monkeypatch` sau env var în CI).

**Mock determinist în CI:** 80/20 fill/reject e acceptabil pentru demo manual, dar produce teste flaky dacă mock-ul e apelat într-un test integration. Soluție: `random.seed(0)` în fixture sau override explicit per test:

```python
# conftest.py
@pytest.fixture(autouse=True)
def _deterministic_mock():
    import random
    random.seed(0)
    yield

# sau override per test (explicit, preferat)
def test_order_filled(monkeypatch):
    monkeypatch.setattr("app.services.goldring_client.MockGoldringClient._should_fill", lambda self: True)
```

Fixture-ul `autouse` garantează că 80/20 random nu cauzează intermitent failure în CI.

---

## 6b. Fail-Mode dacă GoldRing API e Jos

**Retry policy:** exponential backoff × 3, apoi 502 + audit log entry.

```
goldring_client.place_order(...)
    ├─ Attempt 1 → 5xx / timeout (5s)
    │       └─ sleep 1s
    ├─ Attempt 2 → 5xx / timeout (5s)
    │       └─ sleep 2s
    ├─ Attempt 3 → 5xx / timeout (5s)
    │       └─ goldring_audit_log INSERT (action="place_order", error_msg="GoldRing unavailable after 3 retries", status_code=...)
    └─ Raise GoldringUnavailableError → 502 {"error": "goldring_unavailable", "code": "GOLDRING_UNAVAILABLE"}
```

- Timeout per attempt: 5 secunde (configurabil prin `GOLDRING_TIMEOUT_SECONDS`).
- 502 e returnat utilizatorului cu mesaj clar; ordinul **nu e salvat** în DB dacă GoldRing nu confirmă.
- Frontend (Luke) poate afișa banner degraded mode la 502 persistent.
- Dacă mock mode activ → retry nu se aplică (mock nu dă 5xx).

---

## Flow Complet — Plasare Ordin

```
User (browser)
    │
    ▼
POST /orders/real
    │
    ├─ [Autentificare + KYC check]
    │
    ├─ _get_goldring_api_key(user)
    │       ├─ user.goldring_api_key_enc? → Fernet decrypt [post-MVP]
    │       └─ settings.GOLDRING_API_KEY  → app-global [launch]
    │
    ├─ goldring_client.place_order(api_key, ticker, qty, price)
    │       ├─ MOCK_MODE=True  → asyncio.sleep(2), random fill/reject
    │       └─ MOCK_MODE=False → POST https://api.goldring.ro/v1/orders
    │
    ├─ [Succes] order.goldring_order_id = result["orderId"]
    │           order.status = "open"
    │           goldring_audit_log INSERT (action="place_order", status=200)
    │
    └─ [Eșec]   GoldringError → 502 goldring_error
                goldring_audit_log INSERT (action="place_order", error_msg=...)
```

---

## Migrații DB Necesare

| # | Fișier | Conținut |
|---|---|---|
| 0017 | `0017_goldring_user_keys.py` | Coloane `goldring_api_key_enc`, `goldring_api_secret_enc` pe `users` (nullable) |
| 0018 | `0018_goldring_audit_log.py` | Tabel `goldring_audit_log` + index compus `(user_id, created_at DESC)` |

Numerotare: 0015 = market_tables (Dev B, #234), 0016 = audit_events (#207/#218) — deja merged în dev.

Migrația 0018 include explicit index compus pentru filtrare eficientă per user + interval timp (rapoarte MiFID II):

```sql
CREATE INDEX ix_goldring_audit_log_user_created
    ON goldring_audit_log (user_id, created_at DESC);
```

Ambele migrații se livrează în același PR cu implementarea, **după aprobarea acestui design doc**.

---

## Estimare Implementare (după approval)

| Task | Ore |
|---|---|
| Migrații 0016 + 0017 | 1h |
| `MockGoldringClient` + env flag | 2h |
| Refactor `_get_goldring_api_key` (hibrid app-global/per-user) | 1h |
| `goldring_audit_log` — scriere în place_order + cancel_order | 1.5h |
| Revocation la delete-account (background task) | 1h |
| Teste: mock provider + audit log + revocation | 2h |
| **Total** | **~8.5h** |

---

## Open Questions — Rezolvate (Luca, 2026-05-15)

1. **GoldRing multi-tenant?** — Lăsăm deoparte momentan. Post-MVP dacă e cazul; launch rămâne app-global.
2. **Licență ANSF?** — Nu avem licență; acesta e un MVP/demo școlar. Omnibus account acceptabil în context.
3. **`GOLDRING_API_KEY` real sau placeholder?** — 100% placeholder. Toate request-urile merg prin `MockGoldringClient` (`GOLDRING_MOCK_MODE=True` implicit). Zero call-uri reale.
