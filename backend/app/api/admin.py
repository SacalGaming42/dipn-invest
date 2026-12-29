import csv
import io
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_role
from app.models.kyc_documents import KYCDocument
from app.models.orders import Order
from app.models.refresh_tokens import RefreshToken
from app.models.subscription import Subscription
from app.models.users import User
from app.schemas.account import SessionResponse
from app.services.bvb_csv_importer import _parse_date_from_filename, import_csv
from app.services.bvb_synthetic_history import backfill_history
from app.services.company_refresh import generate_missing_companies

router = APIRouter(prefix="/admin", tags=["admin"])

_qa_or_admin = require_role("qa", "admin")
_admin_only = require_role("admin")


# ── Schemas ───────────────────────────────────────────────────────────────────

class AdminUserSummary(BaseModel):
    id: int
    email: str
    full_name: str | None
    role: str
    kyc_status: str
    subscription_tier: str
    email_verified: bool
    is_active: bool
    account_type: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AdminOrderSummary(BaseModel):
    id: int
    ticker: str
    order_type: str
    quantity: int
    price: float | None
    status: str
    is_paper: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AdminKycDocSummary(BaseModel):
    id: int
    document_type: str
    original_filename: str
    submitted_at: datetime

    model_config = {"from_attributes": True}


class AdminSubscriptionSummary(BaseModel):
    tier: str
    billing_cycle: str
    status: str
    next_billing_date: datetime | None

    model_config = {"from_attributes": True}


class AdminUserReport(BaseModel):
    user: AdminUserSummary
    subscription: AdminSubscriptionSummary | None
    kyc_documents: list[AdminKycDocSummary]
    recent_orders: list[AdminOrderSummary]
    total_orders: int
    active_sessions: int


# ── User list ─────────────────────────────────────────────────────────────────

@router.get("/users", response_model=list[AdminUserSummary])
async def list_users(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=25, ge=1, le=100),
    _actor: User = Depends(_qa_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """QA/admin — paginated list of all registered users."""
    offset = (page - 1) * per_page
    result = await db.execute(
        select(User).order_by(User.created_at.desc()).offset(offset).limit(per_page)
    )
    return result.scalars().all()


# ── Per-user report ───────────────────────────────────────────────────────────

@router.get("/users/{user_id}/report", response_model=AdminUserReport)
async def get_user_report(
    user_id: int,
    _actor: User = Depends(_qa_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """QA/admin — full account report for a single user."""
    user_row = await db.get(User, user_id)
    if not user_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "user_not_found", "code": 404},
        )

    sub_row = (await db.execute(
        select(Subscription).where(Subscription.user_id == user_id)
    )).scalar_one_or_none()

    kyc_docs = (await db.execute(
        select(KYCDocument).where(KYCDocument.user_id == user_id).order_by(KYCDocument.submitted_at.desc())
    )).scalars().all()

    recent_orders = (await db.execute(
        select(Order).where(Order.user_id == user_id).order_by(Order.created_at.desc()).limit(10)
    )).scalars().all()

    total_orders = (await db.execute(
        select(func.count(Order.id)).where(Order.user_id == user_id)
    )).scalar_one()

    now = datetime.now(timezone.utc)
    active_sessions = (await db.execute(
        select(func.count(RefreshToken.id)).where(
            RefreshToken.user_id == user_id,
            RefreshToken.is_revoked.is_(False),
            RefreshToken.expires_at > now,
        )
    )).scalar_one()

    return AdminUserReport(
        user=AdminUserSummary.model_validate(user_row),
        subscription=AdminSubscriptionSummary.model_validate(sub_row) if sub_row else None,
        kyc_documents=[AdminKycDocSummary.model_validate(d) for d in kyc_docs],
        recent_orders=[AdminOrderSummary.model_validate(o) for o in recent_orders],
        total_orders=total_orders,
        active_sessions=active_sessions,
    )


@router.get("/users/{user_id}/sessions", response_model=list[SessionResponse])
async def qa_get_user_sessions(
    user_id: int,
    _actor: User = Depends(_qa_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """QA/admin — view active sessions for any user."""
    target = await db.execute(select(User).where(User.id == user_id))
    if not target.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "user_not_found", "code": 404},
        )

    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.user_id == user_id,
            RefreshToken.is_revoked.is_(False),
            RefreshToken.expires_at > now,
        )
    )
    return result.scalars().all()


# ── Market data import ────────────────────────────────────────────────────────

_MAX_CSV_BYTES = 5 * 1024 * 1024  # 5 MB — a daily BVB snapshot is ~80 KB.


@router.post("/market/import-csv", status_code=status.HTTP_200_OK)
async def import_bvb_csv(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    snapshot_date: str | None = Form(
        default=None,
        description="YYYY-MM-DD. If omitted, parsed from filename (snapshot_20260514.csv).",
    ),
    backfill_synthetic: bool = Form(
        default=True,
        description="Generate 252 trading days of synthetic history for newly imported tickers.",
    ),
    generate_company_info: bool = Form(
        default=True,
        description="After import, queue Gemini-backed company profile generation for any new ticker.",
    ),
    _actor: User = Depends(_admin_only),
    db: AsyncSession = Depends(get_db),
):
    """Admin — upload a BVB daily snapshot CSV (Symbol,Name,Market,Trades,Volume,
    Value,Open,Low,High,Avg.,Close,Ref. price,Var (%)) and upsert it into the
    market tables. Optionally back-fills synthetic history for any newly seen
    ticker so charts have something to draw immediately."""
    if file.content_type not in {"text/csv", "application/vnd.ms-excel", "application/octet-stream", None}:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={"error": "unsupported_file_type", "code": 415, "expected": "text/csv"},
        )

    blob = await file.read()
    if len(blob) > _MAX_CSV_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={"error": "file_too_large", "code": 413, "max_bytes": _MAX_CSV_BYTES},
        )

    # Date resolution: explicit form field > filename hint > today (last resort).
    parsed_date = None
    if snapshot_date:
        try:
            parsed_date = datetime.strptime(snapshot_date, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"error": "invalid_snapshot_date", "code": 422, "expected": "YYYY-MM-DD"},
            )
    elif file.filename:
        from pathlib import Path
        parsed_date = _parse_date_from_filename(Path(file.filename))

    if parsed_date is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": "snapshot_date_required",
                "code": 422,
                "hint": "Pass snapshot_date=YYYY-MM-DD as a form field, or name the file like snapshot_20260514.csv.",
            },
        )

    # Decode + parse. BVB sometimes ships UTF-8-BOM, hence utf-8-sig.
    try:
        text = blob.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = blob.decode("latin-1")  # fallback for older exports

    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)

    import_result = await import_csv(db, rows, parsed_date)
    # Commit import before synthetic fill so the FK target rows (`tickers`)
    # are durably written. MariaDB checks FKs immediately on INSERT — running
    # synthetic in the same transaction can hit `daily_quotes_ibfk_1` if the
    # autoflush ordering interleaves the writes.
    await db.commit()

    synth_result = None
    if backfill_synthetic and import_result.tickers_inserted > 0:
        synth_result = await backfill_history(db)
        await db.commit()

    # Queue Gemini-backed company profiles for any newly imported ticker.
    # Runs after the response is sent (fire-and-forget) so the operator
    # isn't blocked waiting on ~150 sequential Gemini calls (~6 min at the
    # 2s sleep between calls). The task opens its own DB session so the
    # request session can close cleanly.
    if generate_company_info and import_result.tickers_inserted > 0:
        background_tasks.add_task(generate_missing_companies)

    return {
        "import": import_result.as_dict(),
        "synthetic": (
            {
                "tickers_filled": synth_result.tickers_filled,
                "tickers_skipped": synth_result.tickers_skipped,
                "quotes_inserted": synth_result.quotes_inserted,
            }
            if synth_result
            else None
        ),
        "company_info_queued": generate_company_info and import_result.tickers_inserted > 0,
    }
