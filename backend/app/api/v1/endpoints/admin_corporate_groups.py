"""Admin Corporate & Group Travel endpoints (/api/v1/admin/corporate-groups/...).

Office tours, school trips and large family groups: create the group,
manage members (with passport / NID details), book flight / hotel /
package / tour / train for the whole group at a per-member price, run the
approval workflow, and bill it on one invoice with split payments.

RBAC follows the existing admin pattern: ``bookings.view`` /
``bookings.create`` / ``bookings.edit`` for day-to-day work,
``payments.settle`` for recording money, and an admin-or-agency check
for approval decisions. Tenant / agency isolation is enforced in the
service from the resolved ``CurrentUser`` — never from client input.
"""

import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_admin_permission
from app.api.v1.endpoints.admin_portal import write_admin_audit_log
from app.core.exceptions import BadRequestError, PermissionDeniedError
from app.schemas.common import StandardResponse
from app.schemas.corporate_group import (
    GROUP_STATUSES,
    CorporateGroupApprovalCreate,
    CorporateGroupBookingCreate,
    CorporateGroupBookingResponse,
    CorporateGroupCreate,
    CorporateGroupDetailResponse,
    CorporateGroupInvoiceResponse,
    CorporateGroupMemberCreate,
    CorporateGroupMemberResponse,
    CorporateGroupPaymentCreate,
    CorporateGroupPaymentResponse,
)
from app.schemas.user import CurrentUser
from app.services import corporate_group_service as service

router = APIRouter(prefix="/admin/corporate-groups", tags=["Admin Corporate Groups"])


async def require_corporate_approver(
    current_user: CurrentUser = Depends(get_current_user),
) -> CurrentUser:
    """Approval decisions need an administrator or an agency approver."""
    if current_user.is_active_admin or current_user.agency_id is not None:
        return current_user
    raise PermissionDeniedError("An administrator or agency approver is required")


def _page_payload(items: List[Dict[str, Any]], total: int, page: int, page_size: int) -> Dict[str, Any]:
    total_pages = max(1, (total + page_size - 1) // page_size)
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "has_next": page < total_pages,
        "has_prev": page > 1,
    }


@router.post(
    "",
    response_model=StandardResponse[CorporateGroupDetailResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a corporate / group trip",
)
async def create_corporate_group(
    payload: CorporateGroupCreate,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.create")),
    db: AsyncSession = Depends(get_db),
):
    group = await service.create_group(db, current_user, payload)
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="CORPORATE_GROUP_CREATED",
        module="corporate_groups",
        entity_type="corporate_group",
        entity_id=str(group["id"]),
        details={"name": group["name"], "group_type": group["group_type"]},
        request=request,
    )
    await db.commit()
    return StandardResponse[CorporateGroupDetailResponse](
        success=True, message="Corporate group created", data=group
    )


@router.get(
    "",
    response_model=StandardResponse[Dict[str, Any]],
    summary="List corporate / group trips (tenant & agency scoped)",
)
async def list_corporate_groups(
    status: Optional[str] = Query(None),
    group_type: Optional[str] = Query(None),
    agency_id: Optional[uuid.UUID] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: CurrentUser = Depends(require_admin_permission("bookings.view")),
    db: AsyncSession = Depends(get_db),
):
    if status is not None and status not in GROUP_STATUSES:
        raise BadRequestError(f"Unknown group status: {status}")
    items, total = await service.list_groups(
        db,
        current_user,
        status=status,
        group_type=group_type,
        agency_id=agency_id,
        search=search,
        page=page,
        page_size=page_size,
    )
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Corporate groups listed",
        data=_page_payload(items, total, page, page_size),
    )


@router.get(
    "/{group_id}",
    response_model=StandardResponse[CorporateGroupDetailResponse],
    summary="Get one corporate group with members, bookings, approvals and invoice",
)
async def get_corporate_group(
    group_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.view")),
    db: AsyncSession = Depends(get_db),
):
    group = await service.get_group(db, current_user, group_id)
    return StandardResponse[CorporateGroupDetailResponse](
        success=True, message="Corporate group fetched", data=group
    )


@router.post(
    "/{group_id}/members",
    response_model=StandardResponse[CorporateGroupMemberResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Add a member (name, age, passport / NID, meal, special needs)",
)
async def add_corporate_group_member(
    group_id: uuid.UUID,
    payload: CorporateGroupMemberCreate,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.create")),
    db: AsyncSession = Depends(get_db),
):
    member = await service.add_member(db, current_user, group_id, payload)
    return StandardResponse[CorporateGroupMemberResponse](
        success=True, message="Member added", data=member
    )


@router.delete(
    "/{group_id}/members/{member_id}",
    response_model=StandardResponse[CorporateGroupMemberResponse],
    summary="Remove a member (soft delete)",
)
async def remove_corporate_group_member(
    group_id: uuid.UUID,
    member_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.edit")),
    db: AsyncSession = Depends(get_db),
):
    member = await service.remove_member(db, current_user, group_id, member_id)
    return StandardResponse[CorporateGroupMemberResponse](
        success=True, message="Member removed", data=member
    )


@router.post(
    "/{group_id}/bookings",
    response_model=StandardResponse[CorporateGroupBookingResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Book flight / hotel / package / tour / train for the whole group",
)
async def create_corporate_group_booking(
    group_id: uuid.UUID,
    payload: CorporateGroupBookingCreate,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.create")),
    db: AsyncSession = Depends(get_db),
):
    booking = await service.create_booking(db, current_user, group_id, payload)
    return StandardResponse[CorporateGroupBookingResponse](
        success=True, message="Group booking created", data=booking
    )


@router.post(
    "/{group_id}/approvals",
    response_model=StandardResponse[CorporateGroupDetailResponse],
    summary="Approval decision: approve_manager / approve_agency / confirm / reject / cancel",
)
async def decide_corporate_group_approval(
    group_id: uuid.UUID,
    payload: CorporateGroupApprovalCreate,
    request: Request,
    current_user: CurrentUser = Depends(require_corporate_approver),
    db: AsyncSession = Depends(get_db),
):
    group = await service.decide_approval(db, current_user, group_id, payload)
    await write_admin_audit_log(
        db,
        actor=current_user,
        action=f"CORPORATE_GROUP_{payload.decision.upper()}",
        module="corporate_groups",
        entity_type="corporate_group",
        entity_id=str(group_id),
        details={"decision": payload.decision, "status": group["status"]},
        request=request,
    )
    await db.commit()
    return StandardResponse[CorporateGroupDetailResponse](
        success=True, message="Approval decision recorded", data=group
    )


@router.get(
    "/{group_id}/invoice",
    response_model=StandardResponse[CorporateGroupInvoiceResponse],
    summary="Get the group invoice (total, advance, paid, balance)",
)
async def get_corporate_group_invoice(
    group_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("bookings.view")),
    db: AsyncSession = Depends(get_db),
):
    invoice = await service.get_invoice(db, current_user, group_id)
    return StandardResponse[CorporateGroupInvoiceResponse](
        success=True, message="Invoice fetched", data=invoice
    )


@router.post(
    "/{group_id}/payments",
    response_model=StandardResponse[CorporateGroupPaymentResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Record a payment against the group invoice (supports split shares)",
)
async def record_corporate_group_payment(
    group_id: uuid.UUID,
    payload: CorporateGroupPaymentCreate,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("payments.settle")),
    db: AsyncSession = Depends(get_db),
):
    payment = await service.record_payment(db, current_user, group_id, payload)
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="CORPORATE_GROUP_PAYMENT_RECORDED",
        module="corporate_groups",
        entity_type="corporate_group",
        entity_id=str(group_id),
        details={
            "amount_bdt": payment["amount_bdt"],
            "payment_method": payment["payment_method"],
        },
        request=request,
    )
    await db.commit()
    return StandardResponse[CorporateGroupPaymentResponse](
        success=True, message="Payment recorded", data=payment
    )
