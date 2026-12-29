"""FCM device registration endpoints — issue #285.

POST   /notifications/devices        register (upsert) device token
GET    /notifications/devices        list user's registered devices
DELETE /notifications/devices/{id}   remove device (logout / toggle off)
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.fcm_device import FcmDevice

router = APIRouter(prefix="/notifications/devices", tags=["notifications"])

_PLATFORM_VALUES = ("web", "ios", "android")


class DeviceRegisterRequest(BaseModel):
    token: str = Field(min_length=1, max_length=512)
    platform: str = Field(pattern="^(web|ios|android)$")


class DeviceResponse(BaseModel):
    id: int
    token: str
    platform: str
    created_at: datetime
    last_used_at: datetime
    model_config = {"from_attributes": True}


@router.post("", response_model=DeviceResponse, status_code=201)
async def register_device(
    body: DeviceRegisterRequest,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DeviceResponse:
    now = datetime.now(timezone.utc)

    result = await db.execute(
        select(FcmDevice).where(
            FcmDevice.user_id == current_user.id,
            FcmDevice.token == body.token,
        )
    )
    device = result.scalar_one_or_none()

    if device:
        device.last_used_at = now
    else:
        device = FcmDevice(
            user_id=current_user.id,
            token=body.token,
            platform=body.platform,
            created_at=now,
            last_used_at=now,
        )
        db.add(device)

    await db.commit()
    await db.refresh(device)
    return device


@router.get("", response_model=list[DeviceResponse])
async def list_devices(
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DeviceResponse]:
    result = await db.execute(
        select(FcmDevice)
        .where(FcmDevice.user_id == current_user.id)
        .order_by(FcmDevice.last_used_at.desc())
    )
    return result.scalars().all()


@router.delete("/{device_id}", status_code=204)
async def remove_device(
    device_id: int,
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(
        select(FcmDevice).where(
            FcmDevice.id == device_id,
            FcmDevice.user_id == current_user.id,
        )
    )
    device = result.scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=404, detail={"error": "device_not_found", "code": "DEV_404"})
    await db.delete(device)
    await db.commit()
