import logging
import secrets
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.core.logging import log_event
from app.models.kyc_documents import KYCDocument
from app.models.kyc_profile import KYCProfile
from app.models.users import User
from app.schemas.kyc import (
    KYCAdminReviewRequest,
    KYCDocumentResponse,
    KYCProfileRequest,
    KYCProfileResponse,
    KYCStatusResponse,
)
from app.services.audit_logger import record_audit
from app.core.limiter import _get_real_ip
from app.services.kyc_verification import run_auto_review_for_user

router = APIRouter(prefix="/kyc", tags=["kyc"])
logger = logging.getLogger(__name__)

ALLOWED_TYPES = {"image/jpeg", "image/png", "application/pdf"}
MAX_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
VALID_DOC_TYPES = {"identity_card", "passport", "selfie", "proof_of_address"}


def _upload_dir() -> Path:
    p = Path(settings.UPLOAD_DIR) / "kyc"
    p.mkdir(parents=True, exist_ok=True)
    return p


@router.get("/status", response_model=KYCStatusResponse)
async def kyc_status(current_user: User = Depends(get_current_user)):
    return KYCStatusResponse(
        kyc_status=current_user.kyc_status,
        submitted_at=current_user.kyc_submitted_at,
        reviewed_at=current_user.kyc_reviewed_at,
        rejection_reason=current_user.kyc_rejection_reason,
    )


@router.post("/submit", response_model=KYCDocumentResponse, status_code=status.HTTP_201_CREATED)
async def submit_document(
    background_tasks: BackgroundTasks,
    request: Request,
    document_type: str = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    log_event(logger, "info", "kyc.submit_started",
              user_id=current_user.id, document_type=document_type,
              content_type=file.content_type, filename=file.filename)

    if current_user.kyc_status == "approved":
        log_event(logger, "warning", "kyc.submit_rejected",
                  user_id=current_user.id, reason="already_approved")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "kyc_already_approved", "code": 409},
        )

    if document_type not in VALID_DOC_TYPES:
        log_event(logger, "warning", "kyc.submit_rejected",
                  user_id=current_user.id, reason="invalid_document_type",
                  document_type=document_type)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error": "invalid_document_type", "code": 422, "valid": list(VALID_DOC_TYPES)},
        )

    if file.content_type not in ALLOWED_TYPES:
        log_event(logger, "warning", "kyc.submit_rejected",
                  user_id=current_user.id, reason="unsupported_file_type",
                  content_type=file.content_type)
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={"error": "unsupported_file_type", "code": 415},
        )

    content = await file.read()
    if len(content) > MAX_SIZE_BYTES:
        log_event(logger, "warning", "kyc.submit_rejected",
                  user_id=current_user.id, reason="file_too_large",
                  size_bytes=len(content), max_bytes=MAX_SIZE_BYTES)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={"error": "file_too_large", "code": 413},
        )

    # Store outside web root — never log content. Filename carries a random
    # component so documents can't be enumerated if the directory ever ends up
    # reachable; access goes through the authenticated admin download endpoint.
    ext = Path(file.filename).suffix.lower() if file.filename else ".bin"
    stored_name = (
        f"user_{current_user.id}_{document_type}_"
        f"{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{secrets.token_hex(16)}{ext}"
    )
    stored_path = _upload_dir() / stored_name
    stored_path.write_bytes(content)

    doc = KYCDocument(
        user_id=current_user.id,
        document_type=document_type,
        original_filename=file.filename or stored_name,
        stored_path=str(stored_path),
    )
    db.add(doc)

    if current_user.kyc_status == "pending":
        current_user.kyc_status = "submitted"
        current_user.kyc_submitted_at = datetime.now(timezone.utc)
        await record_audit(db, "kyc_submitted", current_user.id, _get_real_ip(request))

    await db.commit()
    await db.refresh(doc)

    log_event(logger, "info", "kyc.submit_stored",
              user_id=current_user.id, document_type=document_type,
              document_id=doc.id, size_bytes=len(content),
              kyc_status=current_user.kyc_status)

    # Trigger auto-review once both required docs are on file. We re-query
    # rather than tracking flags because the user may have uploaded docs in
    # any order across multiple requests.
    has_id = (
        await db.execute(
            select(KYCDocument.id).where(
                KYCDocument.user_id == current_user.id,
                KYCDocument.document_type == "identity_card",
            ).limit(1)
        )
    ).first() is not None
    has_selfie = (
        await db.execute(
            select(KYCDocument.id).where(
                KYCDocument.user_id == current_user.id,
                KYCDocument.document_type == "selfie",
            ).limit(1)
        )
    ).first() is not None
    if has_id and has_selfie:
        log_event(logger, "info", "kyc.auto_review_scheduled",
                  user_id=current_user.id)
        background_tasks.add_task(run_auto_review_for_user, current_user.id)

    return doc


@router.get("/documents", response_model=list[KYCDocumentResponse])
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(KYCDocument).where(KYCDocument.user_id == current_user.id).order_by(KYCDocument.submitted_at)
    )
    return result.scalars().all()


@router.post("/restart", response_model=KYCStatusResponse)
async def restart_kyc(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Wipe the user's KYC documents and reset status back to 'pending'.

    Used when a user's submission was rejected and they want to start over
    with fresh photos. Only allowed when current status is 'rejected' — we
    don't want users to undo an 'approved' state through this endpoint.
    """
    if current_user.kyc_status not in {"rejected", "submitted"}:
        log_event(logger, "warning", "kyc.restart_rejected",
                  user_id=current_user.id, reason="invalid_status",
                  kyc_status=current_user.kyc_status)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": "kyc_restart_not_allowed",
                "code": 409,
                "message": f"Restart only allowed when status is 'rejected' or 'submitted', currently '{current_user.kyc_status}'",
            },
        )

    docs = (
        await db.execute(
            select(KYCDocument).where(KYCDocument.user_id == current_user.id)
        )
    ).scalars().all()

    # Delete files on disk first; if the file is already gone we still want
    # to drop the DB row so the user can restart cleanly.
    for d in docs:
        try:
            Path(d.stored_path).unlink(missing_ok=True)
        except OSError:
            pass
        await db.delete(d)

    current_user.kyc_status = "pending"
    current_user.kyc_submitted_at = None
    current_user.kyc_reviewed_at = None
    current_user.kyc_rejection_reason = None
    current_user.kyc_auto_review_at = None
    current_user.kyc_auto_review_decision = None
    current_user.kyc_auto_review_cnp_score = None
    current_user.kyc_auto_review_face_score = None
    current_user.kyc_auto_review_details = None

    await db.commit()

    log_event(logger, "info", "kyc.restart_done",
              user_id=current_user.id, deleted_documents=len(docs))

    return KYCStatusResponse(
        kyc_status=current_user.kyc_status,
        submitted_at=None,
        reviewed_at=None,
        rejection_reason=None,
    )


# ── KYC profile (CNP / birth date / county) ──────────────────────────────────


def _mask_cnp(cnp: str) -> str:
    return cnp[:6] + "*" * 7


@router.post("/profile", response_model=KYCProfileResponse, status_code=status.HTTP_201_CREATED)
async def submit_profile(
    body: KYCProfileRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.account_type != "individual":
        log_event(logger, "warning", "kyc.profile_rejected",
                  user_id=current_user.id, reason="not_individual_account",
                  account_type=current_user.account_type)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error": "kyc_profile_only_individual", "code": 422},
        )

    result = await db.execute(
        select(KYCProfile).where(KYCProfile.user_id == current_user.id)
    )
    existing = result.scalar_one_or_none()
    now = datetime.now(timezone.utc)

    if existing:
        existing.cnp = body.cnp
        existing.birth_date = body.birth_date
        existing.county = body.county
        existing.updated_at = now
        profile = existing
    else:
        profile = KYCProfile(
            user_id=current_user.id,
            cnp=body.cnp,
            birth_date=body.birth_date,
            county=body.county,
            submitted_at=now,
            updated_at=now,
        )
        db.add(profile)

    await db.commit()
    await db.refresh(profile)

    log_event(logger, "info", "kyc.profile_saved",
              user_id=current_user.id, county=profile.county,
              cnp_masked=_mask_cnp(profile.cnp),
              created=existing is None)

    return KYCProfileResponse(
        cnp_masked=_mask_cnp(profile.cnp),
        birth_date=profile.birth_date,
        county=profile.county,
        submitted_at=profile.submitted_at,
        updated_at=profile.updated_at,
    )


@router.get("/profile", response_model=KYCProfileResponse)
async def get_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(KYCProfile).where(KYCProfile.user_id == current_user.id)
    )
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": "kyc_profile_not_found", "code": 404},
        )
    return KYCProfileResponse(
        cnp_masked=_mask_cnp(profile.cnp),
        birth_date=profile.birth_date,
        county=profile.county,
        submitted_at=profile.submitted_at,
        updated_at=profile.updated_at,
    )


# ── Admin endpoint ──

@router.get("/admin/documents/{user_id}", response_model=list[KYCDocumentResponse])
async def admin_list_documents(
    user_id: int,
    current_user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(KYCDocument).where(KYCDocument.user_id == user_id).order_by(KYCDocument.id)
    )
    return result.scalars().all()


@router.get("/admin/documents/{document_id}/download")
async def admin_download_document(
    document_id: int,
    request: Request,
    current_user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """Only route through which a stored KYC file can be read — the upload
    directory itself is never web-served. Every access is audit-logged
    (GDPR: who viewed which identity document, when)."""
    result = await db.execute(select(KYCDocument).where(KYCDocument.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail={"error": "document_not_found", "code": 404})

    path = Path(doc.stored_path)
    if not path.is_file():
        log_event(logger, "error", "kyc.admin_download_missing_file",
                  admin_id=current_user.id, document_id=document_id)
        raise HTTPException(status_code=status.HTTP_410_GONE,
                            detail={"error": "document_file_missing", "code": 410})

    await record_audit(db, "kyc_document_downloaded", current_user.id,
                       _get_real_ip(request),
                       {"document_id": document_id, "target_user_id": doc.user_id})
    await db.commit()
    return FileResponse(path, filename=doc.original_filename)


@router.post("/admin/review/{user_id}", status_code=status.HTTP_200_OK)
async def admin_review(
    user_id: int,
    body: KYCAdminReviewRequest,
    current_user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    if body.action not in ("approve", "reject"):
        log_event(logger, "warning", "kyc.admin_review_rejected",
                  admin_id=current_user.id, target_user_id=user_id,
                  reason="invalid_action", action=body.action)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error": "invalid_action", "code": 422},
        )

    if body.action == "reject" and not body.rejection_reason:
        log_event(logger, "warning", "kyc.admin_review_rejected",
                  admin_id=current_user.id, target_user_id=user_id,
                  reason="rejection_reason_required")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error": "rejection_reason_required", "code": 422},
        )

    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        log_event(logger, "warning", "kyc.admin_review_rejected",
                  admin_id=current_user.id, target_user_id=user_id,
                  reason="user_not_found")
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error": "user_not_found", "code": 404})

    if target.kyc_status != "submitted":
        log_event(logger, "warning", "kyc.admin_review_rejected",
                  admin_id=current_user.id, target_user_id=user_id,
                  reason="not_submitted", current_status=target.kyc_status)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "kyc_not_submitted", "code": 409},
        )

    target.kyc_status = "approved" if body.action == "approve" else "rejected"
    target.kyc_reviewed_at = datetime.now(timezone.utc)
    target.kyc_rejection_reason = body.rejection_reason if body.action == "reject" else None

    await db.commit()

    log_event(logger, "info", "kyc.admin_review_done",
              admin_id=current_user.id, target_user_id=user_id,
              action=body.action, new_status=target.kyc_status)

    return {"kyc_status": target.kyc_status, "user_id": target.id}


@router.post("/admin/auto-review/{user_id}", status_code=status.HTTP_200_OK)
async def admin_trigger_auto_review(
    user_id: int,
    current_user: User = Depends(require_role("admin")),
):
    """Manually re-run the auto-review pipeline for a user. Useful when an
    admin wants to retry after the user re-uploaded a clearer photo, or to
    debug a needs_review case.
    """
    log_event(logger, "info", "kyc.auto_review_manual_triggered",
              admin_id=current_user.id, target_user_id=user_id)
    result = await run_auto_review_for_user(user_id)
    if result is None:
        log_event(logger, "warning", "kyc.auto_review_manual_skipped",
                  admin_id=current_user.id, target_user_id=user_id,
                  reason="missing_docs_or_already_approved")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "auto_review_skipped", "code": 409, "reason": "missing docs/profile or already approved"},
        )
    log_event(logger, "info", "kyc.auto_review_manual_done",
              admin_id=current_user.id, target_user_id=user_id,
              decision=result.decision, reason=result.reason,
              cnp_score=result.cnp_score, face_score=result.face_score)
    return {
        "user_id": user_id,
        "decision": result.decision,
        "reason": result.reason,
        "cnp_score": result.cnp_score,
        "face_score": result.face_score,
        "details": result.details,
    }
