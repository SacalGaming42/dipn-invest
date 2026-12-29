"""AI UI-orchestration protocol — EPIC #331, Sub 1 (#332).

Defines the wire format for UI actions the assistant can dispatch over the
`/api/v1/ai/chat` and `/api/v1/ai/chat/stream` endpoints. The model emitting
these actions is wired up in Sub 2 (#333); this module is just the contract.

SSE protocol (`text/event-stream`) — each event is one `data:` line. Only the
`action` event is new; the others are unchanged for backwards-compatibility:

    data: {"chunk": "partial assistant text"}\n\n
    data: {"action": "open_company_report", "params": {"ticker": "TLV"}}\n\n
    data: {"error": "Stream error"}\n\n
    data: [DONE]\n\n

Frontend mirror of these shapes lives in `frontend/src/services/ai.ts`
(`UiAction` + `parseUiAction`). Keep the two in sync when adding an action.
"""
from __future__ import annotations

import json
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, TypeAdapter, field_validator


# --- per-action params -------------------------------------------------------

class OpenCompanyReportParams(BaseModel):
    ticker: str

    @field_validator("ticker")
    @classmethod
    def _normalise(cls, v: str) -> str:
        v = (v or "").strip().upper()
        if not v:
            raise ValueError("ticker must not be empty")
        return v


class OpenPortfolioOverviewParams(BaseModel):
    # No params today. Kept as a model so the shape can grow (e.g. a tab to
    # focus) without breaking the discriminated union or older clients.
    pass


class CompareTickersFullscreenParams(BaseModel):
    tickers: list[str]

    @field_validator("tickers")
    @classmethod
    def _normalise(cls, v: list[str]) -> list[str]:
        out = [t.strip().upper() for t in (v or []) if t and t.strip()]
        if len(out) < 2:
            raise ValueError("compare_tickers_fullscreen requires at least two tickers")
        return out


# --- actions (discriminated union by `action`) -------------------------------

class OpenCompanyReport(BaseModel):
    action: Literal["open_company_report"]
    params: OpenCompanyReportParams


class OpenPortfolioOverview(BaseModel):
    action: Literal["open_portfolio_overview"]
    params: OpenPortfolioOverviewParams = Field(default_factory=OpenPortfolioOverviewParams)


class CompareTickersFullscreen(BaseModel):
    action: Literal["compare_tickers_fullscreen"]
    params: CompareTickersFullscreenParams


UiAction = Annotated[
    Union[OpenCompanyReport, OpenPortfolioOverview, CompareTickersFullscreen],
    Field(discriminator="action"),
]

_UiActionAdapter: TypeAdapter = TypeAdapter(UiAction)

# Action names the frontend knows how to render. #333's Gemini tool validates
# against this so the model can't dispatch a view that doesn't exist yet.
SUPPORTED_ACTIONS: tuple[str, ...] = (
    "open_company_report",
    "open_portfolio_overview",
    "compare_tickers_fullscreen",
)


def validate_ui_action(data: dict) -> BaseModel:
    """Validate a raw dict into the matching UiAction model.

    Raises pydantic.ValidationError on an unknown `action` or bad params.
    """
    return _UiActionAdapter.validate_python(data)


def format_action_event(action: BaseModel) -> str:
    """Serialise a validated UiAction as an SSE `data:` line.

    Used by #333's dispatcher to emit the action alongside text chunks.
    """
    return f"data: {json.dumps(action.model_dump(mode='json'))}\n\n"
