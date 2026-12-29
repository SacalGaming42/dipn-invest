"""AI investment assistant — issue #35 / B6 / #23.

POST /api/v1/ai/chat         — full response + Gemini function calling
POST /api/v1/ai/chat/stream  — SSE streaming (progressive reply + tool calling)

SSE protocol (UI-orchestration, EPIC #331 / #332) — each event is one `data:`
line. The `action` event lets the assistant drive the UI; the others are the
pre-existing shapes (unchanged for backwards-compatibility):

    data: {"chunk": "partial assistant text"}\n\n
    data: {"action": "open_company_report", "params": {"ticker": "TLV"}}\n\n
    data: {"error": "Stream error"}\n\n
    data: [DONE]\n\n

The `action` wire format and helpers live in `app/schemas/ai.py`
(`UiAction`, `validate_ui_action`, `format_action_event`). Emission of
`action` events from the model is wired in Sub 2 (#333).
"""
import json
import logging
from typing import Any, AsyncGenerator

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_redis
from app.core.config import settings
from app.core.database import get_db
from app.models.daily_quote import DailyQuote
from app.models.portfolio_holdings import PortfolioHolding
from app.models.ticker import Ticker
from app.services import bvb_feed

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ai", tags=["ai"])


class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str = Field(max_length=8_000)


class ChatRequest(BaseModel):
    # Caps keep a single request from shipping an arbitrarily large prompt to
    # Gemini (cost + latency); the UI never produces anywhere near these.
    message: str = Field(min_length=1, max_length=4_000)
    history: list[ChatMessage] = Field(default=[], max_length=30)


class ChatResponse(BaseModel):
    reply: str


# ---------------------------------------------------------------------------
# Portfolio context builder
# ---------------------------------------------------------------------------

async def _build_portfolio_context(
    user_id: int,
    user_tier: str,
    db: AsyncSession,
    redis: aioredis.Redis,
) -> str:
    result = await db.execute(
        select(PortfolioHolding).where(
            PortfolioHolding.user_id == user_id,
            PortfolioHolding.is_paper == False,
            PortfolioHolding.quantity > 0,
        )
    )
    holdings: list[PortfolioHolding] = list(result.scalars().all())

    if not holdings:
        return "Utilizatorul nu are nicio poziție activă în portofoliu."

    lines: list[str] = ["Portofoliu actual al utilizatorului (date BVB live):"]
    total_value = 0.0
    total_cost = 0.0

    for h in holdings:
        try:
            quote: dict[str, Any] = await bvb_feed.get_quote(h.ticker, user_tier, redis, db=db)
            current_price: float = quote.get("last_price", h.avg_buy_price)
        except Exception:
            current_price = h.avg_buy_price

        value = h.quantity * current_price
        cost = h.quantity * h.avg_buy_price
        pnl_pct = ((current_price - h.avg_buy_price) / h.avg_buy_price * 100) if h.avg_buy_price else 0
        total_value += value
        total_cost += cost

        lines.append(
            f"  - {h.ticker}: {h.quantity:.2f} acțiuni @ preț mediu {h.avg_buy_price:.4f} RON, "
            f"preț curent {current_price:.4f} RON, valoare {value:.2f} RON, P&L {pnl_pct:+.2f}%"
        )

    overall_pnl = ((total_value - total_cost) / total_cost * 100) if total_cost else 0
    lines.append(f"\nValoare totală portofoliu: {total_value:.2f} RON")
    lines.append(f"P&L total: {overall_pnl:+.2f}%")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """Ești un asistent financiar specializat pe Bursa de Valori București (BVB).
Rolul tău este să ajuți investitorii retail români să înțeleagă piața de capital, să analizeze
acțiunile listate la BVB și să ia decizii de investiție informate.

Reguli stricte:
1. Nu dai niciodată sfaturi de investiție definitive (nu spune "cumpără" sau "vinde" ferm).
2. Menționează întotdeauna că deciziile de investiție implică riscuri.
3. Răspunde în limba în care ți se adresează utilizatorul (română sau engleză).
4. Folosește datele din portofoliul utilizatorului furnizate mai jos când sunt relevante.
5. Fii concis și clar — nu mai mult de 300 de cuvinte per răspuns.
6. Când ai nevoie de cotații live BVB pentru un titlu, folosește get_quote sau compare_tickers.
7. Când utilizatorul întreabă despre piață în ansamblu (volum total, top creșteri/scăderi, "ieri pe BVB"), folosește get_market_summary.
"""


# ---------------------------------------------------------------------------
# Gemini tools — get_quote + compare_tickers
# ---------------------------------------------------------------------------

_BVB_TOOLS = types.Tool(
    function_declarations=[
        types.FunctionDeclaration(
            name="get_quote",
            description="Returnează cotația live BVB pentru un simbol (ticker). Folosește-o când utilizatorul întreabă de prețul unui titlu specific.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "ticker": {
                        "type": "STRING",
                        "description": "Simbolul BVB, ex: TLV, SNP, FP, BRD",
                    }
                },
                "required": ["ticker"],
            },
        ),
        types.FunctionDeclaration(
            name="compare_tickers",
            description="Compară două titluri BVB: prețuri, variație zilnică și volum.",
            parameters={
                "type": "OBJECT",
                "properties": {
                    "ticker1": {"type": "STRING", "description": "Primul simbol BVB"},
                    "ticker2": {"type": "STRING", "description": "Al doilea simbol BVB"},
                },
                "required": ["ticker1", "ticker2"],
            },
        ),
        types.FunctionDeclaration(
            name="get_market_summary",
            description=(
                "Sumar agregat al pieței BVB pentru ultima sesiune de tranzacționare: "
                "volum total, valoare totală în RON, număr de simboluri tranzacționate, "
                "câștigători/perdanți și top movers. Folosește pentru întrebări gen "
                "'cât s-a tranzacționat ieri pe BVB' sau 'care au fost top creșteri/scăderi'."
            ),
            parameters={"type": "OBJECT", "properties": {}},
        ),
    ]
)


async def _market_summary(db: AsyncSession) -> str:
    latest_date = (
        await db.execute(
            select(DailyQuote.date).order_by(DailyQuote.date.desc()).limit(1)
        )
    ).scalar_one_or_none()
    if latest_date is None:
        return "Nu există date BVB în baza de date momentan."

    rows = (
        await db.execute(
            select(DailyQuote, Ticker)
            .join(Ticker, Ticker.symbol == DailyQuote.ticker_symbol)
            .where(DailyQuote.date == latest_date)
        )
    ).all()
    if not rows:
        return f"Nu există tranzacții raportate pentru {latest_date.isoformat()}."

    total_volume = sum(int(q.volume) for q, _ in rows)
    total_value = sum(
        float(q.value) if q.value is not None else float(q.close) * int(q.volume)
        for q, _ in rows
    )
    gainers = sum(1 for q, _ in rows if (q.var_pct or 0) > 0)
    losers = sum(1 for q, _ in rows if (q.var_pct or 0) < 0)

    by_move = sorted(rows, key=lambda r: float(r[0].var_pct or 0), reverse=True)
    top_up = by_move[:3]
    top_down = list(reversed(by_move[-3:]))

    def fmt(items: list) -> str:
        return ", ".join(
            f"{t.symbol} {float(q.var_pct or 0):+.2f}%" for q, t in items
        )

    return (
        f"Sumar piață BVB ({latest_date.isoformat()}): "
        f"{len(rows)} simboluri tranzacționate, volum total {total_volume:,} acțiuni, "
        f"valoare totală {total_value:,.0f} RON. "
        f"Câștigători: {gainers}, scăderi: {losers}. "
        f"Top creșteri: {fmt(top_up)}. Top scăderi: {fmt(top_down)}."
    )


async def _execute_tool(
    name: str,
    args: dict[str, Any],
    user_tier: str,
    redis: aioredis.Redis,
    db: AsyncSession,
) -> str:
    if name == "get_market_summary":
        try:
            return await _market_summary(db)
        except Exception as exc:
            logger.warning("market_summary failed: %s", exc)
            return "Sumarul pieței BVB este indisponibil momentan."

    if name == "get_quote":
        ticker = str(args.get("ticker", "")).upper()
        try:
            q = await bvb_feed.get_quote(ticker, user_tier, redis)
            return (
                f"{q['ticker']} ({q['name']}): {q['last_price']:.4f} RON "
                f"({q['change_pct']:+.2f}%), volum={q['volume']:,}, "
                f"max={q['high']:.4f}, min={q['low']:.4f}"
            )
        except Exception:
            return f"Cotația pentru {ticker} este indisponibilă momentan."

    if name == "compare_tickers":
        parts: list[str] = []
        for key in ("ticker1", "ticker2"):
            ticker = str(args.get(key, "")).upper()
            try:
                q = await bvb_feed.get_quote(ticker, user_tier, redis)
                parts.append(
                    f"{q['ticker']} ({q['name']}): {q['last_price']:.4f} RON "
                    f"({q['change_pct']:+.2f}%), vol={q['volume']:,}"
                )
            except Exception:
                parts.append(f"{ticker}: indisponibil")
        return " | ".join(parts)

    return f"Unealtă necunoscută: {name}"


def _to_gemini_role(role: str) -> str:
    # Gemini accepts only "user" and "model"; frontend uses OpenAI-style "assistant".
    return "model" if role in ("assistant", "model") else "user"


def _build_contents(history: list[ChatMessage], message: str) -> list[types.Content]:
    contents: list[types.Content] = [
        types.Content(role=_to_gemini_role(msg.role), parts=[types.Part(text=msg.content)])
        for msg in history
    ]
    contents.append(types.Content(role="user", parts=[types.Part(text=message)]))
    return contents


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/chat", response_model=ChatResponse)
async def ai_chat(
    body: ChatRequest,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> ChatResponse:
    if not settings.GEMINI_API_KEY:
        raise HTTPException(
            status_code=503,
            detail={"error": "ai_unavailable", "code": "AI_NO_KEY", "message": "AI assistant not configured."},
        )

    portfolio_context = await _build_portfolio_context(current_user.id, current_user.subscription_tier, db, redis)
    system_with_context = f"{_SYSTEM_PROMPT}\n\n{portfolio_context}"
    client = genai.Client(api_key=settings.GEMINI_API_KEY,
                          http_options=types.HttpOptions(timeout=60_000))
    contents = _build_contents(body.history, body.message)
    config = types.GenerateContentConfig(
        system_instruction=system_with_context,
        tools=[_BVB_TOOLS],
    )

    try:
        response = await client.aio.models.generate_content(
            model="gemini-2.5-flash",
            contents=contents,
            config=config,
        )

        # Handle function calls in a single agentic turn
        max_rounds = 3
        for _ in range(max_rounds):
            fn_calls = [
                p.function_call
                for c in response.candidates
                for p in c.content.parts
                if p.function_call
            ]
            if not fn_calls:
                break

            fn_response_parts: list[types.Part] = []
            for fc in fn_calls:
                result = await _execute_tool(fc.name, dict(fc.args), current_user.subscription_tier, redis, db)
                fn_response_parts.append(
                    types.Part(
                        function_response=types.FunctionResponse(
                            name=fc.name,
                            response={"result": result},
                        )
                    )
                )

            # Append model turn + function results and call again
            contents.append(response.candidates[0].content)
            contents.append(types.Content(role="user", parts=fn_response_parts))
            response = await client.aio.models.generate_content(
                model="gemini-2.5-flash",
                contents=contents,
                config=config,
            )

        reply = response.text or ""
    except Exception as exc:
        logger.error("Gemini API error: %s", exc)
        raise HTTPException(
            status_code=502,
            detail={"error": "ai_error", "code": "AI_502", "message": "AI service returned an error."},
        )

    return ChatResponse(reply=reply)


@router.post("/chat/stream")
async def ai_chat_stream(
    body: ChatRequest,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> StreamingResponse:
    if not settings.GEMINI_API_KEY:
        raise HTTPException(
            status_code=503,
            detail={"error": "ai_unavailable", "code": "AI_NO_KEY", "message": "AI assistant not configured."},
        )

    portfolio_context = await _build_portfolio_context(current_user.id, current_user.subscription_tier, db, redis)
    system_with_context = f"{_SYSTEM_PROMPT}\n\n{portfolio_context}"
    contents = _build_contents(body.history, body.message)
    config = types.GenerateContentConfig(
        system_instruction=system_with_context,
        tools=[_BVB_TOOLS],
    )

    async def _stream() -> AsyncGenerator[str, None]:
        try:
            client = genai.Client(api_key=settings.GEMINI_API_KEY,
                          http_options=types.HttpOptions(timeout=60_000))
            for _ in range(3):
                accumulated_text = ""
                fn_calls: list[Any] = []
                stream = await client.aio.models.generate_content_stream(
                    model="gemini-2.5-flash",
                    contents=contents,
                    config=config,
                )
                async for chunk in stream:
                    for candidate in (chunk.candidates or []):
                        parts = getattr(candidate.content, "parts", None) or []
                        for part in parts:
                            text = getattr(part, "text", None)
                            fc = getattr(part, "function_call", None)
                            if text:
                                accumulated_text += text
                                yield f"data: {json.dumps({'chunk': text})}\n\n"
                            elif fc:
                                fn_calls.append(fc)

                if not fn_calls:
                    return

                # Replay model turn (text so far + function_call parts) then tool results.
                model_parts: list[types.Part] = []
                if accumulated_text:
                    model_parts.append(types.Part(text=accumulated_text))
                for fc in fn_calls:
                    model_parts.append(types.Part(function_call=fc))
                contents.append(types.Content(role="model", parts=model_parts))

                fn_response_parts: list[types.Part] = []
                for fc in fn_calls:
                    result = await _execute_tool(fc.name, dict(fc.args), current_user.subscription_tier, redis, db)
                    fn_response_parts.append(
                        types.Part(
                            function_response=types.FunctionResponse(
                                name=fc.name, response={"result": result}
                            )
                        )
                    )
                contents.append(types.Content(role="user", parts=fn_response_parts))
        except Exception as exc:
            logger.error("Gemini stream error: %s", exc)
            yield f"data: {json.dumps({'error': 'Stream error'})}\n\n"
        finally:
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
