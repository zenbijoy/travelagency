"""Schemas for Feature 5: document wallet (metadata only)."""

import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class DocumentItemCreate(BaseModel):
    doc_type: str = Field(..., pattern="^(passport|visa|ticket|nid|other)$")
    title: str = Field(..., min_length=2, max_length=200)
    mime_type: Optional[str] = Field(default=None, max_length=120)
    size_bytes: Optional[int] = Field(default=None, ge=0)
    expires_on: Optional[date] = None
    # Free-form metadata. Document numbers / secrets are stripped server-side.
    metadata: Dict[str, Any] = Field(default_factory=dict)


class DocumentItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_id: uuid.UUID
    doc_type: str
    title: str
    file_key: Optional[str] = None
    mime_type: Optional[str] = None
    size_bytes: Optional[int] = None
    expires_on: Optional[date] = None
    created_at: datetime


class UploadUrlOut(BaseModel):
    item_id: uuid.UUID
    file_key: str
    upload_url: str
    expires_in_seconds: int = 900


class DownloadUrlOut(BaseModel):
    item_id: uuid.UUID
    download_url: str
    expires_in_seconds: int = 900


class ShareCreate(BaseModel):
    shared_with: str = Field(..., min_length=3, max_length=200)
    expires_in_hours: int = Field(default=24, ge=1, le=720)


class ShareOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    item_id: uuid.UUID
    shared_with: str
    expires_at: datetime
    revoked: bool
    share_token: Optional[str] = None  # returned once, at creation only


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    item_id: uuid.UUID
    action: str
    detail: Dict[str, Any]
    created_at: datetime
