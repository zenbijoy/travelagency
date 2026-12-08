"""
Bangla voice assistant (Feature 11) — customer voice commands.

This is a travel voice assistant (search, booking status, SOS, support).
It is NOT a coding agent and is NOT branded "Muse" anywhere.

Flow: POST /voice/command with a transcript (text) — or audio bytes, which
the mock STT provider decodes as UTF-8 for development — resolves an
intent, stores a VoiceSession, and returns a Bangla + English reply.
Sensitive intents (book / pay / cancel) return approval_status =
pending_approval and do NOTHING until POST /voice/{id}/approve.
"""

import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, UploadFile, File, Form, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_optional_user
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.customer_experience import VoiceSession
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.voice_assistant_service import (
    MockSttProvider,
    MockTtsProvider,
    build_response,
    parse_intent,
    requires_approval,
)

router = APIRouter(prefix="/voice", tags=["Bangla Voice Assistant"])

_stt = MockSttProvider()
_tts = MockTtsProvider()


class VoiceCommandRequest(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=2000)
    language: str = Field("bn", pattern="^(bn|en)$")


class VoiceApprovalRequest(BaseModel):
    approve: bool = True


def _session_dict(s: VoiceSession) -> Dict[str, Any]:
    return {
        "id": str(s.id), "language": s.language, "transcript": s.transcript,
        "intent": s.intent, "intent_confidence": s.intent_confidence,
        "stt_provider": s.stt_provider, "tts_provider": s.tts_provider,
        "requires_approval": s.requires_approval,
        "approval_status": s.approval_status,
        "action_payload": s.action_payload or {},
        "response_text_bn": s.response_text_bn,
        "response_text_en": s.response_text_en,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }


async def _handle_command(db: AsyncSession, user_id, transcript: str, language: str) -> VoiceSession:
    intent, confidence, slots = parse_intent(transcript)
    needs_approval = requires_approval(intent)
    reply_bn, reply_en = build_response(intent, language)
    session = VoiceSession(
        user_id=user_id,
        language="bn" if any("\u0980" <= ch <= "\u09ff" for ch in transcript) else language,
        transcript=transcript,
        intent=intent,
        intent_confidence=confidence,
        stt_provider=_stt.name,
        tts_provider=_tts.name,
        requires_approval=needs_approval,
        approval_status="pending_approval" if needs_approval else "not_required",
        action_payload={"intent": intent, "slots": slots},
        response_text_bn=reply_bn,
        response_text_en=reply_en,
    )
    db.add(session)
    await db.flush()
    return session


@router.post("/command", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def voice_command(
    payload: VoiceCommandRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[CurrentUser] = Depends(get_optional_user),
):
    session = await _handle_command(
        db, current_user.id if current_user else None, payload.transcript, payload.language
    )
    await db.commit()
    await db.refresh(session)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Voice command processed", data=_session_dict(session)
    )


@router.post("/command/audio", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def voice_command_audio(
    audio: UploadFile = File(...),
    language: str = Form("bn"),
    db: AsyncSession = Depends(get_db),
    current_user: Optional[CurrentUser] = Depends(get_optional_user),
):
    """Audio upload. The shipped STT provider is a mock (decodes UTF-8 text);
    a real Bangla ASR provider plugs into the same interface."""
    raw = await audio.read()
    transcript, detected = await _stt.transcribe(raw, language_hint=language)
    if not transcript:
        raise BadRequestError("Could not transcribe audio (mock STT expects UTF-8 text bytes)")
    session = await _handle_command(
        db, current_user.id if current_user else None, transcript, detected
    )
    await db.commit()
    await db.refresh(session)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Voice audio processed (mock STT)", data=_session_dict(session)
    )


@router.post("/{session_id}/approve", response_model=StandardResponse[Dict[str, Any]])
async def approve_voice_action(
    session_id: uuid.UUID,
    payload: VoiceApprovalRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    session = await db.get(VoiceSession, session_id)
    if session is None:
        raise NotFoundError("Voice session not found")
    if session.user_id is not None and session.user_id != current_user.id:
        raise NotFoundError("Voice session not found")
    if session.approval_status != "pending_approval":
        raise BadRequestError("This voice action does not need approval")
    # Approval records the user's decision. The underlying travel action
    # (booking/payment/cancel) is executed by the owning domain service,
    # not by the voice layer — this endpoint only flips the gate.
    session.approval_status = "approved" if payload.approve else "rejected"
    await db.commit()
    await db.refresh(session)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Voice action approved — hand off to booking/payment service" if payload.approve else "Voice action rejected",
        data=_session_dict(session),
    )


@router.get("/history", response_model=StandardResponse[List[Dict[str, Any]]])
async def voice_history(
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    rows = (
        await db.execute(
            select(VoiceSession).where(VoiceSession.user_id == current_user.id)
            .order_by(VoiceSession.created_at.desc()).limit(20)
        )
    ).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Voice history listed", data=[_session_dict(s) for s in rows]
    )
