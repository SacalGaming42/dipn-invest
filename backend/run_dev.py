"""Script de dev — creeaza tabelele din models si porneste serverul."""
import asyncio

import uvicorn

from app.core.database import Base, engine
import app.models.users  # noqa: F401
import app.models.kyc_documents  # noqa: F401
import app.models.orders  # noqa: F401
import app.models.refresh_tokens  # noqa: F401
import app.models.portfolio_holdings  # noqa: F401
import app.models.watchlist  # noqa: F401
import app.models.dividend  # noqa: F401
import app.models.subscription  # noqa: F401
import app.models.price_alert  # noqa: F401
import app.models.education  # noqa: F401


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


if __name__ == "__main__":
    asyncio.run(init_db())
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
