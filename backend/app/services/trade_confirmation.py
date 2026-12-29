"""Trade confirmation email with PDF attachment (MiFID II, #204)."""
import asyncio
import logging
import unicodedata
from datetime import datetime, timezone

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from app.core.logging import log_event

logger = logging.getLogger(__name__)

_ORDER_TYPE_LABEL = {"buy": "CUMPARARE", "sell": "VANZARE"}


def _ascii(text: str) -> str:
    """Strip diacritics — Helvetica built-in font is Latin-1 only."""
    return unicodedata.normalize("NFD", text).encode("ascii", "ignore").decode("ascii")


def _build_pdf(
    order_id: int,
    ticker: str,
    order_type: str,
    quantity: int,
    fill_price: float,
    filled_at: datetime,
    user_name: str,
    is_paper: bool,
) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    # ── Header ────────────────────────────────────────────────────────────────
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(0, 12, "DIPN Invest", new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 8, "Confirmare Tranzactie", new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C")
    if is_paper:
        pdf.set_font("Helvetica", "I", 9)
        pdf.cell(0, 6, "(tranzactie simulata - paper trading)",
                 new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C")
    pdf.ln(6)

    # ── Divider ───────────────────────────────────────────────────────────────
    pdf.set_draw_color(180, 180, 180)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(6)

    # ── Order details table ───────────────────────────────────────────────────
    col_w = 90
    row_h = 9

    def row(label: str, value: str) -> None:
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(col_w, row_h, label)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(col_w, row_h, value, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    total = quantity * fill_price
    ts = filled_at.strftime("%d.%m.%Y %H:%M:%S UTC")

    row("Numar ordin:", f"#{order_id}")
    row("Data executie:", ts)
    row("Tip:", _ORDER_TYPE_LABEL.get(order_type, order_type.upper()))
    row("Simbol:", ticker)
    row("Cantitate:", str(quantity))
    row("Pret executie:", f"{fill_price:.4f} RON")
    row("Valoare totala:", f"{total:.2f} RON")
    row("Titular:", _ascii(user_name))

    pdf.ln(8)
    pdf.set_draw_color(180, 180, 180)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(8)

    # ── MiFID II disclaimer ───────────────────────────────────────────────────
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(100, 100, 100)
    disclaimer = (
        "Acest document constituie confirmarea executarii ordinului in conformitate cu "
        "cerintele Directivei MiFID II (2014/65/UE) si ale Regulamentului delegat "
        "(UE) 2017/565. DIPN&Invest - Bucuresti, Romania. "
        "Pastrati acest document pentru evidenta fiscala."
    )
    pdf.multi_cell(0, 5, disclaimer)

    return bytes(pdf.output())


async def send_trade_confirmation(
    *,
    to: str,
    user_name: str,
    order_id: int,
    ticker: str,
    order_type: str,
    quantity: int,
    fill_price: float,
    is_paper: bool,
    filled_at: datetime | None = None,
) -> None:
    if filled_at is None:
        filled_at = datetime.now(timezone.utc)

    try:
        # fpdf2 rendering is sync CPU work — keep it off the event loop.
        pdf_bytes = await asyncio.to_thread(
            _build_pdf,
            order_id=order_id,
            ticker=ticker,
            order_type=order_type,
            quantity=quantity,
            fill_price=fill_price,
            filled_at=filled_at,
            user_name=user_name,
            is_paper=is_paper,
        )
    except Exception as exc:
        log_event(logger, "warning", "trade_confirmation.pdf_failed",
                  order_id=order_id, error=str(exc))
        return

    label = _ORDER_TYPE_LABEL.get(order_type, order_type.upper())
    total = quantity * fill_price
    subject = f"Confirmare ordin {label} {ticker} — DIPN Invest"
    paper_note = "<p><em>(Tranzacție simulată — paper trading)</em></p>" if is_paper else ""
    html = f"""
    <p>Stimate {user_name},</p>
    {paper_note}
    <p>Ordinul dumneavoastră a fost executat cu succes:</p>
    <table cellpadding="6" style="border-collapse:collapse">
      <tr><td><b>Simbol</b></td><td>{ticker}</td></tr>
      <tr><td><b>Tip</b></td><td>{label}</td></tr>
      <tr><td><b>Cantitate</b></td><td>{quantity}</td></tr>
      <tr><td><b>Preț execuție</b></td><td>{fill_price:.4f} RON</td></tr>
      <tr><td><b>Valoare totală</b></td><td>{total:.2f} RON</td></tr>
    </table>
    <p>Confirmarea detaliată se găsește în atașament (PDF).</p>
    <p>Cu stimă,<br>Echipa DIPN Invest</p>
    """

    attachment = {"filename": f"confirmare_ordin_{order_id}.pdf", "data": pdf_bytes}

    from app.services.email import send_email_with_attachment
    await send_email_with_attachment(to, subject, html, attachment)
    log_event(logger, "info", "trade_confirmation.sent",
              order_id=order_id, to=to, ticker=ticker)
