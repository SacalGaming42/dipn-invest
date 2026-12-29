"""Support ticket endpoint — issue #268.

POST /support/ticket   submit a support request (authenticated or anonymous)
"""
import logging
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPBearer
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.limiter import limiter
from app.core.security import decode_token
from app.models.support_ticket import SupportTicket

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/support", tags=["support"])

_bearer_optional = HTTPBearer(auto_error=False)


class TicketCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    # Mirrors the SUBJECTS picker in frontend/src/pages/Contact.tsx.
    subject: Literal[
        "Problemă tehnică",
        "Întrebare despre cont",
        "Întrebare despre abonament",
        "Raportare bug",
        "Sugestie",
        "Altele",
    ]
    message: str = Field(min_length=10, max_length=4000)


class TicketResponse(BaseModel):
    id: int
    status: str


@router.post("/ticket", response_model=TicketResponse, status_code=201)
@limiter.limit("5/hour")
async def create_ticket(
    body: TicketCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TicketResponse:
    # Optional auth: attach the user id when a valid access token is present.
    # (The previous version called a nonexistent decode_access_token inside a
    # blanket except — user_id was silently always None.)
    user_id: int | None = None
    try:
        creds = await _bearer_optional(request)
        if creds:
            payload = decode_token(creds.credentials)
            if payload.get("type") == "access":
                user_id = int(payload.get("sub", 0)) or None
    except Exception:
        pass

    ticket = SupportTicket(
        name=body.name,
        email=body.email,
        subject=body.subject,
        message=body.message,
        user_id=user_id,
        created_at=datetime.now(timezone.utc),
    )
    db.add(ticket)
    await db.commit()
    await db.refresh(ticket)

    logger.info(
        "Support ticket #%s from %s <%s> — %s",
        ticket.id, body.name, body.email, body.subject,
    )
    return TicketResponse(id=ticket.id, status=ticket.status)
