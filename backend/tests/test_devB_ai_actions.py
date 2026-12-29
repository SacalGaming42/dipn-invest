"""Unit tests for the AI UI-action protocol schema — #332 (EPIC #331).

Pure schema tests — no DB/client fixtures needed.
"""
import json

import pytest
from pydantic import ValidationError

from app.schemas.ai import (
    SUPPORTED_ACTIONS,
    format_action_event,
    validate_ui_action,
)


def test_open_company_report_normalises_ticker():
    a = validate_ui_action({"action": "open_company_report", "params": {"ticker": " tlv "}})
    assert a.action == "open_company_report"
    assert a.params.ticker == "TLV"


def test_open_company_report_rejects_empty_ticker():
    with pytest.raises(ValidationError):
        validate_ui_action({"action": "open_company_report", "params": {"ticker": "  "}})


def test_portfolio_overview_params_optional():
    a = validate_ui_action({"action": "open_portfolio_overview"})
    assert a.action == "open_portfolio_overview"


def test_compare_requires_at_least_two_tickers():
    with pytest.raises(ValidationError):
        validate_ui_action({"action": "compare_tickers_fullscreen", "params": {"tickers": ["TLV"]}})


def test_compare_normalises_and_keeps_order():
    a = validate_ui_action(
        {"action": "compare_tickers_fullscreen", "params": {"tickers": ["tlv", " snp "]}}
    )
    assert a.params.tickers == ["TLV", "SNP"]


def test_unknown_action_rejected():
    with pytest.raises(ValidationError):
        validate_ui_action({"action": "drop_table", "params": {}})


def test_supported_actions_listed():
    assert set(SUPPORTED_ACTIONS) == {
        "open_company_report",
        "open_portfolio_overview",
        "compare_tickers_fullscreen",
    }


def test_format_action_event_sse_shape():
    a = validate_ui_action({"action": "open_company_report", "params": {"ticker": "SNP"}})
    line = format_action_event(a)
    assert line.startswith("data: ")
    assert line.endswith("\n\n")
    payload = json.loads(line[len("data: ") :].strip())
    assert payload == {"action": "open_company_report", "params": {"ticker": "SNP"}}
