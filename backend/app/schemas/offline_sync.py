"""Schemas for Feature 4: offline sync."""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field

ALLOWED_ENTITY_TYPES = ("ticket", "itinerary", "hotel", "emergency_contact")


class ManifestIn(BaseModel):
    device_id: str = Field(..., min_length=2, max_length=120)


class ManifestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_id: uuid.UUID
    device_id: str
    version: int
    updated_at: datetime


class SyncChangeIn(BaseModel):
    entity_type: str
    entity_id: str = Field(..., min_length=1, max_length=200)
    operation: str = Field(default="upsert")
    payload: Dict[str, Any] = Field(default_factory=dict)
    client_version: int = Field(..., ge=1)


class SyncChangesIn(BaseModel):
    device_id: str = Field(..., min_length=2, max_length=120)
    changes: List[SyncChangeIn] = Field(..., min_length=1, max_length=200)


class SyncChangeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    manifest_id: uuid.UUID
    entity_type: str
    entity_id: str
    operation: str
    client_version: int
    status: str
    server_version: Optional[int] = None


class SyncResultOut(BaseModel):
    manifest: ManifestOut
    applied: List[SyncChangeOut]
    conflicted: List[SyncChangeOut]
    note: str = (
        "শুধু আগে থেকে বুক করা টিকিট / itinerary / হোটেল / জরুরি যোগাযোগ "
        "সিঙ্ক হয়; লাইভ বুকিং অফলাইনে করা যায় না।"
    )


class ResolveConflictIn(BaseModel):
    change_id: uuid.UUID
    resolution: str = Field(..., pattern="^(server_wins|retry_with_server_version)$")
    client_version: Optional[int] = None
