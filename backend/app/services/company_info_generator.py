"""Gemini-backed company info generator for tickers we don't have a curated
JSON for.

Used by:
  - the CSV importer admin endpoint, fire-and-forget after a fresh ticker
    set lands
  - the nightly refresh task, to fill any `companies` row that still has
    `description_source IS NULL` or `'gemini'` but stale data
  - the live `GET /market/companies/{ticker}` route as a last-resort
    fallback when the row is missing entirely

Output is best-effort. If Gemini is unreachable, returns the API quota, or
the key isn't configured, this returns `None` and the caller is expected to
render a "stats-only, description unavailable" view (per Luke's product
decision — better to ship the page than 500).

The prompt asks Gemini for plausible values *anchored on the ticker's BVB
listing*. The output is marked `is_ai_generated=True` and
`description_source='gemini'` so the operator knows what's curated vs
hallucinated and the refresh job knows it's safe to overwrite.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from google import genai
from google.genai import types

from app.core.config import settings

logger = logging.getLogger(__name__)

# Schema we ask Gemini to fill. Keep this aligned with the `Company` model so
# the caller can just `Company(**payload)` after a quick validation pass.
_RESPONSE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "sector": {"type": "string"},
        "industry": {"type": "string"},
        "description": {"type": "string"},
        "founded_year": {"type": "integer"},
        "headquarters": {"type": "string"},
        "employees": {"type": "integer"},
        "ceo_name": {"type": "string"},
        "website": {"type": "string"},
        "phone": {"type": "string"},
        "isin": {"type": "string"},
        "fiscal_year_end": {"type": "string"},
        "shares_outstanding": {"type": "integer"},
        "pe_ratio": {"type": "number"},
        "eps_ttm": {"type": "number"},
        "dividend_yield_pct": {"type": "number"},
        "revenue_ttm": {"type": "integer"},
        "net_income_ttm": {"type": "integer"},
    },
    "required": [
        "sector",
        "industry",
        "description",
    ],
}


@dataclass
class GeneratedCompanyInfo:
    """Result envelope. Fields are optional because Gemini may decline to
    estimate some (e.g. EPS for an illiquid AeRO listing). Caller copies the
    populated ones into the Company row and leaves the rest NULL."""

    sector: str | None = None
    industry: str | None = None
    description: str | None = None
    founded_year: int | None = None
    headquarters: str | None = None
    employees: int | None = None
    ceo_name: str | None = None
    website: str | None = None
    phone: str | None = None
    isin: str | None = None
    fiscal_year_end: str | None = None
    shares_outstanding: int | None = None
    pe_ratio: float | None = None
    eps_ttm: float | None = None
    dividend_yield_pct: float | None = None
    revenue_ttm: int | None = None
    net_income_ttm: int | None = None
    generated_at: datetime | None = None


def _build_prompt(ticker: str, name: str, market: str, is_etf: bool) -> str:
    asset_class = "ETF / fond deschis" if is_etf else "companie listată"
    return (
        f"Ești un analist financiar pentru piața românească. Generează un profil "
        f"al următoarei {asset_class} listate la Bursa de Valori București:\n\n"
        f"  - Ticker: {ticker}\n"
        f"  - Nume: {name}\n"
        f"  - Piață BVB: {market} (REGS = principal, XRS1 = AeRO alternative, XRSI = international)\n\n"
        f"Răspunde cu JSON conform schemei furnizate. Toate textele să fie în limba română.\n\n"
        f"Reguli:\n"
        f"  • `description`: 2-3 paragrafe (8-12 propoziții total), istoric + activitate + poziție în piață. "
        f"NU include disclaimere despre faptul că nu ai date real-time.\n"
        f"  • `sector`: nume scurt (Financiar, Energie, Tehnologie, Sănătate, Materiale, Bunuri de consum, "
        f"Imobiliar, Utilități, Industrial, Telecomunicații).\n"
        f"  • `industry`: subcategorie specifică (ex. 'Banking', 'Oil & Gas Integrated', 'Software').\n"
        f"  • `founded_year`: anul real al înființării companiei, cel mai bun estimat dacă nu știi exact.\n"
        f"  • `headquarters`: doar orașul din România (ex. 'București', 'Cluj-Napoca').\n"
        f"  • `employees`: număr aproximativ. Dacă nu există date, estimează pe baza dimensiunii companiei.\n"
        f"  • `ceo_name`: nume real dacă-l știi, altfel omite câmpul.\n"
        f"  • `website`: URL oficial (https://...) — omite dacă nu ești sigur.\n"
        f"  • `isin`: cod ISIN dacă-l știi (format 'ROxxxxxxxxxx'), altfel omite.\n"
        f"  • `fiscal_year_end`: cel mai des '31 decembrie' pentru companii românești.\n"
        f"  • Fundamentale (`pe_ratio`, `eps_ttm`, `dividend_yield_pct`, `revenue_ttm`, `net_income_ttm`, "
        f"`shares_outstanding`): estimează valori plauzibile pentru anul 2026. Lasă goale câmpurile pentru "
        f"care nu ai un anchor rezonabil — nu inventa cifre la întâmplare. revenue_ttm și net_income_ttm "
        f"în RON (folosește numere întregi, ex. 1500000000 pentru 1.5 mld RON).\n"
        f"  • Dacă tickerul e un ETF: descrierea menționează indicele urmărit; sector/industry pot fi "
        f"'Fonduri' / 'ETF index'; nu completa P/E sau EPS.\n"
    )


async def generate(
    ticker: str, name: str, market: str, is_etf: bool = False
) -> GeneratedCompanyInfo | None:
    """Ask Gemini for a structured profile. Returns `None` on any failure so
    the caller can render the stats-only fallback. Logs the failure reason."""
    if not settings.GEMINI_API_KEY:
        logger.warning("company_info_generator: GEMINI_API_KEY unset — skip %s", ticker)
        return None

    prompt = _build_prompt(ticker, name, market, is_etf)
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=_RESPONSE_SCHEMA,
        temperature=0.4,
    )

    try:
        response = await client.aio.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=config,
        )
    except Exception as exc:
        logger.warning("Gemini company gen failed for %s: %s", ticker, exc)
        return None

    text = (response.text or "").strip()
    if not text:
        logger.warning("Gemini returned empty body for %s", ticker)
        return None

    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        # Schema-mode should prevent this but it's been observed when the
        # model hits its max-tokens budget mid-emit.
        logger.warning("Gemini JSON parse failed for %s: %s; body=%r", ticker, exc, text[:200])
        return None

    if not isinstance(payload, dict):
        logger.warning("Gemini returned non-object for %s: %r", ticker, payload)
        return None

    # Drop description sentences that start with disclaimers — they sometimes
    # leak through despite the prompt rule and look unprofessional in the UI.
    description = (payload.get("description") or "").strip() or None
    if description:
        bad_starts = ("Nu am date", "Nu pot oferi", "Ca model AI", "Datele mele")
        if any(description.startswith(b) for b in bad_starts):
            description = None

    return GeneratedCompanyInfo(
        sector=payload.get("sector"),
        industry=payload.get("industry"),
        description=description,
        founded_year=_safe_int(payload.get("founded_year")),
        headquarters=payload.get("headquarters"),
        employees=_safe_int(payload.get("employees")),
        ceo_name=payload.get("ceo_name"),
        website=payload.get("website"),
        phone=payload.get("phone"),
        isin=payload.get("isin"),
        fiscal_year_end=payload.get("fiscal_year_end"),
        shares_outstanding=_safe_int(payload.get("shares_outstanding")),
        pe_ratio=_safe_float(payload.get("pe_ratio")),
        eps_ttm=_safe_float(payload.get("eps_ttm")),
        dividend_yield_pct=_safe_float(payload.get("dividend_yield_pct")),
        revenue_ttm=_safe_int(payload.get("revenue_ttm")),
        net_income_ttm=_safe_int(payload.get("net_income_ttm")),
        generated_at=datetime.now(timezone.utc),
    )


def _safe_int(v) -> int | None:
    if v is None:
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _safe_float(v) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
