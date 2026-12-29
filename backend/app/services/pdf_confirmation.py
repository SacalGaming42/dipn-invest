"""MiFID II trade confirmation PDF generator — issue #257.

Renders the on-demand download served by GET /orders/{id}/confirmation.pdf.
Uses the same fpdf2 renderer family as trade_confirmation.py (the email
attachment) so both documents share one library and one layout language —
previously this module used reportlab, which shipped a second PDF stack and
couldn't render Romanian ș/ț with the built-in Helvetica.
"""
from datetime import datetime, timezone

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from app.services.trade_confirmation import _ascii

_SIDE_LABEL = {"buy": "CUMPARARE", "sell": "VANZARE"}


def _fmtron(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:,.4f} RON".replace(",", "X").replace(".", ",").replace("X", ".")


def _fmtqty(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def build_confirmation_pdf(
    order_id: int,
    ticker: str,
    order_type: str,          # "buy" | "sell"
    quantity: int,
    fill_price: float | None,
    status: str,
    validity: str,
    is_paper: bool,
    execution_date: datetime,
    investor_name: str | None,
    investor_email: str,
    goldring_order_id: str | None = None,
) -> bytes:
    """Return a PDF bytes blob for the given order."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    # ── Header ────────────────────────────────────────────────────────────────
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(0, 12, "DIPN&Invest", new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 8, f"Confirmare tranzactie - Ordin #{order_id}",
             new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C")
    if is_paper:
        pdf.set_font("Helvetica", "I", 9)
        pdf.cell(0, 6, "(tranzactie simulata - paper trading)",
                 new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C")
    pdf.ln(6)

    pdf.set_draw_color(180, 180, 180)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(4)

    # ── Investor ──────────────────────────────────────────────────────────────
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 7, _ascii(f"Investitor: {investor_name or investor_email}"),
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.cell(0, 7, _ascii(f"Email: {investor_email}"),
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(4)

    # ── Order details table ───────────────────────────────────────────────────
    col_w = 90
    row_h = 9

    def row(label: str, value: str) -> None:
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(col_w, row_h, label)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(col_w, row_h, _ascii(value), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    total_value = (fill_price or 0) * quantity if fill_price else None
    exec_date_str = execution_date.astimezone(timezone.utc).strftime("%d.%m.%Y %H:%M UTC")

    row("Numar ordin:", f"#{order_id}")
    row("Simbol BVB:", ticker)
    row("Directie:", _SIDE_LABEL.get(order_type, order_type.upper()))
    row("Cantitate:", _fmtqty(quantity))
    row("Pret executie:", _fmtron(fill_price))
    row("Valoare totala:", _fmtron(total_value))
    row("Status:", status.upper())
    row("Valabilitate:", validity.upper())
    row("Tip cont:", "Demo (Paper Trading)" if is_paper else "Real (GoldRing)")
    row("GoldRing ID:", goldring_order_id or "-")
    row("Data executarii:", exec_date_str)

    pdf.ln(8)
    pdf.set_draw_color(180, 180, 180)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(6)

    # ── MiFID II disclaimer ───────────────────────────────────────────────────
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(100, 100, 100)
    pdf.multi_cell(0, 5, _ascii(
        "Acest document constituie confirmarea tranzactiei in conformitate cu "
        "cerintele Directivei MiFID II (2014/65/UE). Pastrati-l pentru evidentele "
        "dvs. DIPN&Invest - Bucuresti, Romania - contact@dipn-invest.com"
    ))
    pdf.set_font("Helvetica", "I", 7)
    pdf.cell(0, 5, f"Generat la {datetime.now(timezone.utc).strftime('%d.%m.%Y %H:%M UTC')} - Document electronic",
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    return bytes(pdf.output())
