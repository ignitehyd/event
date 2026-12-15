from typing import List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field
from datetime import date


class UpdatePricingPhaseRequest(BaseModel):
    price: Optional[float] = Field(default=None, ge=0)
    is_enabled: Optional[bool] = None
    quota_limit: Optional[int] = Field(default=None, ge=0)
    starts_at: Optional[str] = None
    ends_at: Optional[str] = None
    access_code: Optional[str] = None
    clear_access_code: bool = False
    reason: Optional[str] = "Updated by Super Admin"


class EarlyBirdGlobalRequest(BaseModel):
    enabled: bool
    require_access_code: bool = False


class EventSetupConfirmationRequest(BaseModel):
    confirmed: bool


class CreateEventRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    slug: str = Field(..., min_length=2, max_length=255, pattern="^[a-z0-9]+(?:-[a-z0-9]+)*$")
    subtitle: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = None
    venue: str = Field(..., min_length=2, max_length=255)
    venue_address: Optional[str] = None
    start_time: str
    end_time: str
    booking_open_at: str
    booking_close_at: str
    total_capacity: int = Field(..., ge=1)
    template_event_id: Optional[str] = None
    allow_online: bool = True
    allow_offline: bool = True


class UpdateEventRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=255)
    subtitle: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = None
    venue: Optional[str] = Field(default=None, min_length=2, max_length=255)
    venue_address: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    booking_open_at: Optional[str] = None
    booking_close_at: Optional[str] = None
    total_capacity: Optional[int] = Field(default=None, ge=1)
    allow_online: Optional[bool] = None
    allow_offline: Optional[bool] = None
    gate_validation_enabled: Optional[bool] = None
    food_validation_enabled: Optional[bool] = None
    status: Optional[Literal["DRAFT", "PUBLISHED", "REGISTRATION_CLOSED", "LIVE", "COMPLETED", "CANCELLED", "ARCHIVED"]] = None


class CreateSettlementRequest(BaseModel):
    amount: float = Field(..., gt=0)
    settlement_date: date
    reference: str = Field(..., min_length=1, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=2000)


class ReverseSettlementRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class CreateStaffRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    phone: Optional[str] = None
    password: str = Field(..., min_length=8, max_length=128)
    roles: List[str] = Field(..., min_length=1)


class UpdateStaffRolesRequest(BaseModel):
    roles: List[str] = Field(..., min_length=1)


class AssignEventManagersRequest(BaseModel):
    user_ids: List[str] = Field(default_factory=list, max_length=100)


class EventStaffAssignmentInput(BaseModel):
    user_id: str
    role_name: Literal["EVENT_MANAGER", "OFFLINE_COLLECTOR", "GATE_STAFF", "FOOD_STAFF"]


class AssignEventStaffRequest(BaseModel):
    assignments: List[EventStaffAssignmentInput] = Field(default_factory=list, max_length=300)


class ConvenienceFeeRequest(BaseModel):
    enabled: bool
    type: str = Field(..., pattern="^(PERCENTAGE|FLAT)$")
    value: float = Field(..., ge=0)


class VenueContactUpdateRequest(BaseModel):
    venue: str = Field(..., min_length=2, max_length=255)
    venue_address: str = Field(default="", max_length=500)
    hosted_by: str = Field(default="IGNITE.HYD", max_length=160)
    contact_phone: str = Field(default="", max_length=40)
    contact_email: str = Field(default="", max_length=160)
    schedule_label: str = Field(default="", max_length=160)
    map_query: str = Field(default="", max_length=300)
    latitude: str = Field(default="", max_length=40)
    longitude: str = Field(default="", max_length=40)
    google_maps_url: str = Field(default="", max_length=500)
