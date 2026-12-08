"""Feature 5 endpoints -- document wallet (metadata only; signed URLs)."""

import uuid
from typing import List
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.schemas.document_wallet import (
    AuditOut,
    DocumentItemCreate,
    DocumentItemOut,
    DownloadUrlOut,
    ShareCreate,
    ShareOut,
    UploadUrlOut,
)
from app.schemas.user import CurrentUser
from app.services.document_wallet_service import (
    DocumentWalletService,
    verify_download_token,
)

router = APIRouter(tags=["Document Wallet"])


@router.post("/document-wallet/items", response_model=DocumentItemOut,
             status_code=status.HTTP_201_CREATED)
async def create_item(
    payload: DocumentItemCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentItemOut:
    item = await DocumentWalletService.create_item(
        db, current_user.id, payload.doc_type, payload.title,
        mime_type=payload.mime_type, size_bytes=payload.size_bytes,
        expires_on=payload.expires_on, metadata=payload.metadata,
    )
    return DocumentItemOut.model_validate(item)


@router.get("/document-wallet/items", response_model=List[DocumentItemOut])
async def list_items(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[DocumentItemOut]:
    items = await DocumentWalletService.list_items(db, current_user.id)
    return [DocumentItemOut.model_validate(i) for i in items]


@router.get("/document-wallet/items/{item_id}", response_model=DocumentItemOut)
async def get_item(
    item_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentItemOut:
    item = await DocumentWalletService.get_item(db, item_id, current_user.id)
    return DocumentItemOut.model_validate(item)


@router.delete("/document-wallet/items/{item_id}", status_code=status.HTTP_200_OK)
async def delete_item(
    item_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    item = await DocumentWalletService.get_item(db, item_id, current_user.id)
    await DocumentWalletService.delete_item(db, item)
    return {"success": True, "id": str(item_id)}


@router.post("/document-wallet/items/{item_id}/upload-url", response_model=UploadUrlOut)
async def upload_url(
    item_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UploadUrlOut:
    item = await DocumentWalletService.get_item(db, item_id, current_user.id)
    return UploadUrlOut(**DocumentWalletService.upload_descriptor(item))


@router.post("/document-wallet/items/{item_id}/download-url", response_model=DownloadUrlOut)
async def download_url(
    item_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DownloadUrlOut:
    item = await DocumentWalletService.get_item(db, item_id, current_user.id)
    return DownloadUrlOut(**await DocumentWalletService.download_url(db, item))


@router.get("/document-wallet/items/{item_id}/download")
async def download(
    item_id: uuid.UUID,
    token: str = Query(...),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Verify the signed token; the actual bytes are served by object storage.

    This endpoint only proves the token is valid for this item and owner.
    It never returns file content itself.
    """
    item = await DocumentWalletService.get_item(db, item_id, current_user.id)
    if not verify_download_token(item.id, token):
        raise PermissionDeniedError("Download link is invalid or expired.")
    return {
        "success": True,
        "item_id": str(item.id),
        "file_key": item.file_key,
        "verified": True,
    }


@router.post("/document-wallet/items/{item_id}/share", response_model=ShareOut,
             status_code=status.HTTP_201_CREATED)
async def share_item(
    item_id: uuid.UUID,
    payload: ShareCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ShareOut:
    item = await DocumentWalletService.get_item(db, item_id, current_user.id)
    share, raw_token = await DocumentWalletService.share_item(
        db, item, payload.shared_with, payload.expires_in_hours
    )
    out = ShareOut.model_validate(share)
    out.share_token = raw_token  # returned once only; only the hash is stored
    return out


@router.post("/document-wallet/shares/{share_id}/revoke", response_model=ShareOut)
async def revoke_share(
    share_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ShareOut:
    share = await DocumentWalletService.revoke_share(db, share_id, current_user.id)
    return ShareOut.model_validate(share)


@router.get("/document-wallet/items/{item_id}/audit", response_model=List[AuditOut])
async def list_audit(
    item_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[AuditOut]:
    rows = await DocumentWalletService.list_audit(db, item_id, current_user.id)
    return [AuditOut.model_validate(r) for r in rows]
