"""
User and Security Authentication Schemas.
"""

import datetime
import uuid
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field


class UserRole(str, Enum):
    USER = "user"
    CREATOR = "creator"
    PARTNER = "partner"
    AGENCY = "agency"
    HOTEL_STAFF = "hotel_staff"
    ADMIN = "admin"


ADMIN_ROLE_PERMISSIONS: Dict[str, List[str]] = {
    "super_admin": [
        "users.view", "users.create", "users.ban", "users.suspend", "users.verify_kyc", "users.delete",
        "agencies.view", "agencies.create", "agencies.verify", "agencies.suspend", "agencies.reject", "agencies.reactivate",
        "hotels.view", "hotels.create", "hotels.verify", "hotels.suspend", "hotels.activate", "hotels.pricing",
        "flights.view", "flights.manage",
        "tours.view", "tours.manage",
        "vehicles.view", "vehicles.manage",
        "marketplace.view", "marketplace.verify",
        "refunds.view", "refunds.approve", "refunds.process", "refunds.reject", "refunds.hold",
        "payments.view", "payments.settle",
        "commissions.view", "commissions.update", "commissions.payout",
        "bookings.view", "bookings.create", "bookings.edit", "bookings.modify", "bookings.cancel", "bookings.export",
        "destinations.view", "destinations.manage",
        "marketing.view", "marketing.campaigns", "ads.manage",
        "reviews.view", "reviews.moderate",
        "support.view", "support.manage", "notifications.send",
        "monitoring.view", "reports.view", "reports.export",
        "fraud.view", "fraud.manage",
        "audit.view", "settings.view", "settings.manage", "rbac.manage",
    ],
    "main_admin": [
        "users.view", "users.create", "users.suspend", "users.verify_kyc",
        "agencies.view", "agencies.create", "agencies.verify", "agencies.suspend", "agencies.reject", "agencies.reactivate",
        "hotels.view", "hotels.create", "hotels.verify", "hotels.suspend", "hotels.activate", "hotels.pricing",
        "flights.view", "flights.manage",
        "tours.view", "tours.manage",
        "vehicles.view", "vehicles.manage",
        "marketplace.view", "marketplace.verify",
        "refunds.view", "refunds.approve", "refunds.process", "refunds.reject", "refunds.hold",
        "payments.view", "payments.settle",
        "commissions.view", "commissions.update", "commissions.payout",
        "bookings.view", "bookings.create", "bookings.edit", "bookings.modify", "bookings.cancel", "bookings.export",
        "destinations.view", "destinations.manage",
        "marketing.view", "marketing.campaigns", "ads.manage",
        "reviews.view", "reviews.moderate",
        "support.view", "support.manage", "notifications.send",
        "monitoring.view", "reports.view", "reports.export",
        "fraud.view", "fraud.manage",
        "audit.view", "settings.view",
    ],
    "ops_admin": [
        "users.view", "users.verify_kyc", "users.suspend",
        "agencies.view", "agencies.create", "agencies.verify", "agencies.suspend", "agencies.reject", "agencies.reactivate",
        "hotels.view", "hotels.verify", "hotels.suspend", "hotels.activate",
        "bookings.view", "bookings.create", "bookings.edit", "bookings.modify", "bookings.cancel", "bookings.export",
        "vehicles.view", "vehicles.manage",
        "tours.view", "tours.manage",
        "refunds.view", "refunds.hold",
        "support.view", "support.manage",
        "monitoring.view", "audit.view",
    ],
    "booking_admin": [
        "users.view",
        "agencies.view",
        "hotels.view",
        "bookings.view", "bookings.create", "bookings.edit", "bookings.modify", "bookings.cancel", "bookings.export",
        "refunds.view",
        "monitoring.view",
        "audit.view",
    ],
    "flight_admin": [
        "users.view",
        "agencies.view",
        "flights.view", "flights.manage",
        "bookings.view",
        "monitoring.view",
        "audit.view",
    ],
    "hotel_admin": [
        "users.view",
        "agencies.view",
        "hotels.view", "hotels.create", "hotels.verify", "hotels.suspend", "hotels.activate", "hotels.pricing",
        "bookings.view",
        "audit.view",
    ],
    "tour_admin": [
        "users.view",
        "agencies.view",
        "tours.view", "tours.manage",
        "vehicles.view", "vehicles.manage",
        "bookings.view",
        "audit.view",
    ],
    "agency_admin": [
        "users.view",
        "agencies.view", "agencies.create", "agencies.verify", "agencies.suspend", "agencies.reject", "agencies.reactivate",
        "hotels.view",
        "marketplace.view", "marketplace.verify",
        "bookings.view", "commissions.view",
        "audit.view",
    ],
    "finance_admin": [
        "users.view", "agencies.view", "hotels.view", "bookings.view",
        "refunds.view", "refunds.approve", "refunds.process", "refunds.reject", "refunds.hold",
        "payments.view", "payments.settle",
        "commissions.view", "commissions.update", "commissions.payout",
        "reports.view", "reports.export", "audit.view",
    ],
    "accountant_admin": [
        "users.view", "agencies.view", "hotels.view", "bookings.view",
        "payments.view",
        "commissions.view", "commissions.update", "commissions.payout",
        "refunds.view",
        "reports.view", "reports.export", "audit.view",
    ],
    "marketing_admin": [
        "users.view", "destinations.view", "destinations.manage",
        "marketing.view", "marketing.campaigns", "ads.manage",
        "notifications.send", "reports.view",
    ],
    "content_admin": [
        "destinations.view", "destinations.manage",
        "reviews.view", "reviews.moderate",
        "marketing.view", "hotels.view", "marketplace.view",
    ],
    "support_admin": [
        "users.view", "users.verify_kyc", "users.suspend",
        "agencies.view", "hotels.view", "marketplace.view",
        "bookings.view", "bookings.create", "bookings.edit", "bookings.modify", "bookings.cancel", "bookings.export",
        "vehicles.view", "vehicles.manage",
        "tours.view", "tours.manage",
        "refunds.view", "refunds.hold",
        "reviews.view", "reviews.moderate",
        "support.view", "support.manage", "notifications.send",
        "monitoring.view", "audit.view",
    ],
    "fraud_admin": [
        "users.view", "users.suspend",
        "agencies.view", "hotels.view", "marketplace.view",
        "bookings.view", "bookings.create", "bookings.edit", "bookings.modify", "bookings.cancel", "bookings.export",
        "refunds.view", "refunds.approve", "refunds.reject", "refunds.hold",
        "payments.view",
        "fraud.view", "fraud.manage",
        "monitoring.view", "audit.view",
    ],
    "readonly": [
        "users.view", "agencies.view", "hotels.view", "marketplace.view",
        "flights.view", "tours.view", "vehicles.view",
        "bookings.view", "refunds.view", "payments.view", "commissions.view",
        "destinations.view", "marketing.view", "reviews.view", "support.view",
        "monitoring.view", "reports.view", "fraud.view", "audit.view", "settings.view",
    ],
    "custom_role": [],
}


class AdminRolePermissionCreate(BaseModel):
    """Schema for creating a admin role permission."""
    permission: str
    allowed: bool = True


class AdminRoleCreate(BaseModel):
    """Schema for creating a custom admin role."""
    name: str
    description: Optional[str] = None
    permissions: List[str] = Field(default_factory=list)


class AdminRoleUpdate(BaseModel):
    """Schema for updating a custom admin role."""
    name: Optional[str] = None
    description: Optional[str] = None
    permissions: Optional[List[str]] = None


class AdminRole(BaseModel):
    """Schema for a custom admin role."""
    id: uuid.UUID
    name: str
    description: Optional[str] = None
    permissions: List[str] = Field(default_factory=list)
    created_at: datetime.datetime
    updated_at: datetime.datetime

    model_config = ConfigDict(from_attributes=True)


class AdminRolePermission(BaseModel):
    """Schema for an admin role permission link."""
    id: uuid.UUID
    role_id: uuid.UUID
    permission: str

    model_config = ConfigDict(from_attributes=True)


class AdminRoleAssignRequest(BaseModel):
    """Request schema for assigning a role to an admin user."""
    role_id: uuid.UUID
    user_email: EmailStr


class AdminUserInviteRequest(BaseModel):
    """Request schema for inviting/creating a new admin user with role assignment."""
    user_email: EmailStr
    full_name: Optional[str] = None
    role_id: uuid.UUID
    permissions: Optional[Dict[str, bool]] = Field(default_factory=dict)


class UserTenantMembershipSummary(BaseModel):
    """Server-resolved active tenant membership returned by /api/v1/auth/me."""
    tenant_id: uuid.UUID
    name: str
    slug: str
    role: str
    status: str = "active"


class CurrentUser(BaseModel):
    """Authenticated user context resolved from Supabase JWT & DB RBAC."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: Optional[str] = None
    full_name: Optional[str] = None
    role: UserRole = UserRole.USER
    roles: List[str] = Field(default_factory=list)
    admin_role: Optional[str] = None
    admin_permissions: Dict[str, bool] = Field(default_factory=dict)
    agency_id: Optional[uuid.UUID] = None
    agency_name: Optional[str] = None
    agency_role: Optional[str] = None
    hotel_id: Optional[uuid.UUID] = None
    hotel_name: Optional[str] = None
    hotel_role: Optional[str] = None
    tenant_memberships: List[UserTenantMembershipSummary] = Field(default_factory=list)
    active_tenant_id: Optional[uuid.UUID] = None
    is_active: bool = True
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @computed_field
    @property
    def is_active_admin(self) -> bool:
        return (
            self.role == UserRole.ADMIN
            or UserRole.ADMIN.value in self.roles
            or bool(self.admin_role)
        )

    @computed_field
    @property
    def effective_permissions(self) -> List[str]:
        if not self.is_active_admin:
            return []
        effective_role = (self.admin_role or "readonly").lower()
        base = set(ADMIN_ROLE_PERMISSIONS.get(effective_role, []))
        for perm, allowed in (self.admin_permissions or {}).items():
            if allowed:
                base.add(perm)
            else:
                base.discard(perm)
        return sorted(base)

    def has_admin_permission(self, permission: str) -> bool:
        if not self.is_active_admin:
            return False
        if permission in self.admin_permissions:
            return bool(self.admin_permissions[permission])
        effective_role = (self.admin_role or "readonly").lower()
        return permission in ADMIN_ROLE_PERMISSIONS.get(effective_role, [])


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    display_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    avatar_url: Optional[str] = None
    role: str = "user"
    is_verified: bool = False
