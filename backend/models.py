from pydantic import BaseModel, ConfigDict, EmailStr, Field
from datetime import datetime
from typing import Annotated, Literal

ReservationStatus = Literal["scheduled", "arrived", "departed", "cancelled", "no_show"]


class ReservationStatusUpdate(BaseModel):
    status: ReservationStatus


class ReservationStatusEvent(BaseModel):
    previous_status: ReservationStatus
    status: ReservationStatus
    changed_at: datetime


class RestaurantTable(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    number: int
    capacity: int = Field(gt=0)
    x: float
    y: float

class RestaurantTableCreate(BaseModel):
    number: int = Field(gt=0)
    capacity: int = Field(gt=0)
    x: float
    y: float

class RestaurantTableUpdate(BaseModel):
    number: int | None = Field(default=None, gt=0)
    capacity: int | None = Field(default=None, gt=0)
    x: float | None = None
    y: float | None = None

ReservationSource = Literal["phone", "email", "in_person", "other"]


class ReservationDetails(BaseModel):
    guest_email: Annotated[EmailStr, Field(max_length=254)] | None = None
    guest_phone: Annotated[str, Field(max_length=40, pattern=r"^\+?[0-9 ().-]*[0-9][0-9 ().-]*$")] | None = None
    internal_notes: Annotated[str, Field(max_length=1000)] | None = None
    source: ReservationSource | None = None


class ReservationResponse(ReservationDetails):
    version: int
    status: ReservationStatus
    arrived_at: datetime | None
    departed_at: datetime | None
    status_history: list[ReservationStatusEvent]
    id: int
    guest_name: str
    guest_count: int
    starts_at: datetime
    ends_at: datetime
    table_ids: list[int]    

class ReservationCreate(ReservationDetails):
    guest_name: str = Field(min_length=1, max_length=100)
    guest_count: int = Field(gt=0)
    starts_at: datetime
    ends_at: datetime
    table_ids: list[int] = Field(default_factory=list)    

class TableReplacement(BaseModel):
    source_id: int
    target_id: int


class ReservationUpdate(ReservationDetails):
    replace_table: TableReplacement | None = None
    guest_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )
    guest_count: int | None = Field(default=None, gt=0)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    table_ids: list[int] | None = None