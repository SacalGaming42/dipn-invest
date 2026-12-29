"""Tests for news feed tagger and /news API — issue #202 coverage target."""
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select

from app.models.users import User
from app.models.news_article import NewsArticle
from app.models.ticker import Ticker


# ── helpers ──────────────────────────────────────────────────────────────────

async def _seed_tickers(db) -> dict:
    """Seed the tickers catalog the tagger reads from, return symbol→name.

    The tagger (news_feed._build_ticker_patterns) builds patterns from the
    live tickers table; with no rows it falls back to symbols-only. Seeding
    names is what exercises company-name tagging.

    The test DB is shared across the session with no per-test rollback, so we
    clear the table first — that makes the built patterns deterministic
    regardless of rows other tests may have left behind (and avoids a PK
    clash on the symbol when this runs more than once).
    """
    rows = {
        "TLV": "Banca Transilvania",
        "SNP": "OMV Petrom",
        "SNG": "Romgaz",
        "FP": "Fondul Proprietatea",
        "BRD": "BRD Groupe Societe Generale",
    }
    await db.execute(delete(Ticker))
    for symbol, name in rows.items():
        db.add(Ticker(symbol=symbol, name=name, market="BVB"))
    await db.commit()
    return rows

async def _auth(client: AsyncClient, db, email: str) -> dict:
    await client.post("/api/v1/auth/register", json={
        "email": email, "password": "parola123", "full_name": "News User",
        "terms_accepted": True,
    })
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one()
    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.commit()
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "parola123"})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _add_article(db, **kwargs) -> NewsArticle:
    defaults = {
        "title": "Articol test",
        "summary": None,
        "source": "TestSource",
        "url": f"https://test.com/article/{kwargs.get('ticker_tag', 'none')}-{id(kwargs)}",
        "ticker_tag": None,
        "category": "general",
        "published_at": datetime.now(timezone.utc),
        "fetched_at": datetime.now(timezone.utc),
    }
    defaults.update(kwargs)
    article = NewsArticle(**defaults)
    db.add(article)
    await db.commit()
    await db.refresh(article)
    return article


# ── Tagger unit tests ─────────────────────────────────────────────────────────
# news_feed._tag_ticker(text, patterns) takes patterns built from the live
# tickers catalog via the async _build_ticker_patterns(db). Symbols match
# case-SENSITIVELY (so "el"/"one" aren't mis-tagged); company names match
# case-insensitively.

@pytest.mark.asyncio
async def test_tag_ticker_by_symbol(db):
    from app.services.news_feed import _build_ticker_patterns, _tag_ticker
    await _seed_tickers(db)
    patterns = await _build_ticker_patterns(db)
    assert _tag_ticker("TLV a crescut la bursa", patterns) == "TLV"


@pytest.mark.asyncio
async def test_tag_ticker_by_company_name(db):
    from app.services.news_feed import _build_ticker_patterns, _tag_ticker
    await _seed_tickers(db)
    patterns = await _build_ticker_patterns(db)
    assert _tag_ticker("Banca Transilvania raporteaza profit record", patterns) == "TLV"


@pytest.mark.asyncio
async def test_tag_ticker_snp_by_name(db):
    from app.services.news_feed import _build_ticker_patterns, _tag_ticker
    await _seed_tickers(db)
    patterns = await _build_ticker_patterns(db)
    assert _tag_ticker("OMV Petrom investeste in energie regenerabila", patterns) == "SNP"


@pytest.mark.asyncio
async def test_tag_ticker_sng_by_name(db):
    from app.services.news_feed import _build_ticker_patterns, _tag_ticker
    await _seed_tickers(db)
    patterns = await _build_ticker_patterns(db)
    assert _tag_ticker("Romgaz semneaza un contract important cu MOL", patterns) == "SNG"


@pytest.mark.asyncio
async def test_tag_ticker_fp_by_name(db):
    from app.services.news_feed import _build_ticker_patterns, _tag_ticker
    await _seed_tickers(db)
    patterns = await _build_ticker_patterns(db)
    assert _tag_ticker("Fondul Proprietatea distribuie dividende speciale", patterns) == "FP"


@pytest.mark.asyncio
async def test_tag_ticker_returns_none_for_unrelated(db):
    from app.services.news_feed import _build_ticker_patterns, _tag_ticker
    await _seed_tickers(db)
    patterns = await _build_ticker_patterns(db)
    assert _tag_ticker("Guvernul a aprobat bugetul pe 2026", patterns) is None


@pytest.mark.asyncio
async def test_tag_ticker_case_insensitive_name(db):
    from app.services.news_feed import _build_ticker_patterns, _tag_ticker
    await _seed_tickers(db)
    patterns = await _build_ticker_patterns(db)
    # Company names match case-insensitively even though symbols do not.
    assert _tag_ticker("banca transilvania creste", patterns) == "TLV"


@pytest.mark.asyncio
async def test_tag_ticker_symbol_case_sensitive(db):
    from app.services.news_feed import _build_ticker_patterns, _tag_ticker
    await _seed_tickers(db)
    patterns = await _build_ticker_patterns(db)
    # Lowercase "fp" must NOT tag FP — that was the false-positive class the
    # case-sensitive symbol match (#352) fixed. The name doesn't appear either.
    assert _tag_ticker("acest fp este irelevant", patterns) is None


@pytest.mark.asyncio
async def test_tag_ticker_matches_a_present_symbol(db):
    from app.services.news_feed import _build_ticker_patterns, _tag_ticker
    await _seed_tickers(db)
    patterns = await _build_ticker_patterns(db)
    # Both TLV and BRD appear; the tagger returns whichever the catalog
    # iteration reaches first (no ORDER BY guarantee), so accept either.
    result = _tag_ticker("TLV si BRD au crescut impreuna", patterns)
    assert result in ("TLV", "BRD")


# ── /news API tests ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_news_requires_auth(client: AsyncClient):
    resp = await client.get("/api/v1/news")
    # HTTPBearer returns 403 when no credentials are supplied; 401 for a
    # present-but-invalid token. Accept both, matching the convention in
    # test_devA_companies.py / test_devA_kyc_profile.py.
    assert resp.status_code in (401, 403)


@pytest.mark.asyncio
async def test_news_list_empty(client: AsyncClient, db):
    headers = await _auth(client, db, "news_empty@test.com")
    resp = await client.get("/api/v1/news", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert "total" in data


@pytest.mark.asyncio
async def test_news_list_returns_articles(client: AsyncClient, db):
    headers = await _auth(client, db, "news_list@test.com")
    await _add_article(db, title="Stire despre piata de capital", url="https://test.com/art1x")
    await _add_article(db, title="Alta stire financiara", url="https://test.com/art2x")

    resp = await client.get("/api/v1/news", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["total"] >= 2


@pytest.mark.asyncio
async def test_news_filter_by_ticker(client: AsyncClient, db):
    headers = await _auth(client, db, "news_ticker@test.com")
    await _add_article(db, ticker_tag="TLV", title="TLV creste",
                       url="https://test.com/tlv-art-unique")
    await _add_article(db, ticker_tag="SNP", title="SNP scade",
                       url="https://test.com/snp-art-unique")
    await _add_article(db, ticker_tag=None, title="General",
                       url="https://test.com/gen-art-unique")

    resp = await client.get("/api/v1/news?ticker=TLV", headers=headers)
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert all(a["ticker_tag"] == "TLV" for a in items)


@pytest.mark.asyncio
async def test_news_filter_by_category(client: AsyncClient, db):
    headers = await _auth(client, db, "news_cat@test.com")
    await _add_article(db, category="announcement", title="Anunt BVB",
                       url="https://test.com/ann-unique")
    await _add_article(db, category="general", title="General news",
                       url="https://test.com/gen2-unique")

    resp = await client.get("/api/v1/news?category=announcement", headers=headers)
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert all(a["category"] == "announcement" for a in items)


@pytest.mark.asyncio
async def test_news_pagination(client: AsyncClient, db):
    headers = await _auth(client, db, "news_page@test.com")
    for i in range(5):
        await _add_article(db, title=f"Pagina articol {i}",
                           url=f"https://test.com/page-art-{i}-{id(i)}")

    resp = await client.get("/api/v1/news?limit=2&page=1", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["items"]) <= 2
    assert data["page"] == 1


@pytest.mark.asyncio
async def test_news_article_fields(client: AsyncClient, db):
    headers = await _auth(client, db, "news_fields@test.com")
    await _add_article(db, title="Campuri articol", ticker_tag="BRD",
                       url="https://test.com/fields-unique",
                       source="Ziarul Financiar", category="general")

    resp = await client.get("/api/v1/news?ticker=BRD", headers=headers)
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) >= 1
    article = next(a for a in items if a["ticker_tag"] == "BRD")
    assert "id" in article
    assert "title" in article
    assert "source" in article
    assert "url" in article
    assert "category" in article
    assert "ticker_tag" in article


@pytest.mark.asyncio
async def test_news_invalid_category_ignored(client: AsyncClient, db):
    headers = await _auth(client, db, "news_badcat@test.com")
    # Invalid category should be ignored (not 422) and return all articles
    await _add_article(db, title="Articol pentru badcat", url="https://test.com/badcat-unique")
    resp = await client.get("/api/v1/news?category=invalid_cat", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    # Invalid filter is ignored, so the seeded article is still returned.
    assert data["total"] >= 1
