"""
Bangla localization (Feature 36): namespaced bn/en UI strings.

GET /localization/{locale} returns the full bundle for a locale (with
English fallback for missing keys). Admins can upsert strings; a string
is only served as "reviewed" once is_reviewed=true.
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin
from app.models.growth_commerce import LocaleString
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser

router = APIRouter(prefix="/localization", tags=["Bangla Localization"])


class LocaleStringUpsertRequest(BaseModel):
    namespace: str = Field("common", min_length=1, max_length=100)
    key: str = Field(..., min_length=1, max_length=200)
    locale: str = Field(..., pattern="^(bn|en)$")
    value: str = Field(..., min_length=1, max_length=5000)
    is_reviewed: bool = False


@router.get("/{locale}", response_model=StandardResponse[Dict[str, Any]])
async def get_locale_bundle(locale: str, db: AsyncSession = Depends(get_db)):
    if locale not in ("bn", "en"):
        locale = "bn"
    rows = (
        await db.execute(
            select(LocaleString).where(LocaleString.locale == locale)
        )
    ).scalars().all()
    bundle: Dict[str, Dict[str, str]] = {}
    for row in rows:
        bundle.setdefault(row.namespace, {})[row.key] = row.value
    # English fallback for any key missing in Bangla.
    if locale == "bn":
        en_rows = (
            await db.execute(select(LocaleString).where(LocaleString.locale == "en"))
        ).scalars().all()
        for row in en_rows:
            bundle.setdefault(row.namespace, {}).setdefault(row.key, row.value)
    return StandardResponse[Dict[str, Any]](
        success=True, message=f"Localization bundle ({locale})",
        data={"locale": locale, "strings": bundle},
    )


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def upsert_string(
    payload: LocaleStringUpsertRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(require_admin),
):
    existing = (
        await db.execute(
            select(LocaleString)
            .where(LocaleString.namespace == payload.namespace)
            .where(LocaleString.key == payload.key)
            .where(LocaleString.locale == payload.locale)
        )
    ).scalar_one_or_none()
    if existing is None:
        row = LocaleString(
            namespace=payload.namespace, key=payload.key, locale=payload.locale,
            value=payload.value, is_reviewed=payload.is_reviewed,
        )
        db.add(row)
    else:
        row = existing
        row.value = payload.value
        row.is_reviewed = payload.is_reviewed
    await db.commit()
    await db.refresh(row)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Localization string saved",
        data={"namespace": row.namespace, "key": row.key, "locale": row.locale,
              "value": row.value, "is_reviewed": row.is_reviewed},
    )
