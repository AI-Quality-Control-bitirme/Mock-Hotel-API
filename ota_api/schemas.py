"""Response models. They document the OpenAPI contract; every response carries `data_version`."""

from datetime import date
from typing import Any

from pydantic import BaseModel, Field

DATA_VERSION = Field(description="Version of the seeded data the answer was read from.", examples=["v3"])


class Versioned(BaseModel):
    data_version: str = DATA_VERSION


class ProductSummary(BaseModel):
    product_id: str = Field(examples=["KAZ-SUP"], description="Use with get_product and get_availability.")
    name: str = Field(examples=["Kaz Dağları Superior Oda - Yarım Pansiyon"])
    hotel_id: str = Field(examples=["KAZ"])
    hotel_name: str = Field(description="The hotel that owns the room.", examples=["Adempira Kaz Dağları"])
    room_type: str = Field(examples=["SUP"])
    room_name: str
    rate_plan: str = Field(examples=["NRF"])
    rate_plan_name: str


class ProductList(Versioned):
    products: list[ProductSummary] = Field(description="Every product of the catalog, in seed order.")


class Product(Versioned):
    product_id: str = Field(examples=["KAZ-SUP"])
    hotel_id: str
    hotel_name: str
    region: str
    room_type: str
    room_name: str
    view: str
    max_guests: int
    rate_plan: str
    rate_plan_name: str
    weekday_price_per_night: int = Field(description="Price for one room, rate plan discount applied.")
    weekend_price_per_night: int = Field(description="Price for one room, rate plan discount applied.")
    weekend_nights: list[str]
    currency: str
    breakfast_included: bool
    breakfast_addon_per_person_per_night: int
    cancellation: str
    modification: str
    board: str
    quoted_occupancy: dict[str, Any] | None = None
    payment: dict[str, Any] | None = None
    program: list[str] = Field(default_factory=list)
    stay_quotes: list[dict[str, Any]] = Field(default_factory=list)
    facilities: list[str] = Field(default_factory=list)
    policies: list[str] = Field(default_factory=list)


class Night(BaseModel):
    night_of: date
    weekday: str
    weekend: bool
    price: int
    available: bool


class Availability(Versioned):
    product_id: str
    arrival_date: date
    departure_date: date
    nights: list[Night] = Field(description="One entry per night, from arrival (inclusive) to departure (exclusive).")
    all_nights_available: bool
    total_price_one_room: int
    currency: str
    board: str | None = None
    card_total: int | None = None
    wire_total: int | None = None
    remaining_rooms: int | None = None
    quoted_occupancy: dict[str, Any] | None = None
    payment: dict[str, Any] | None = None


class Hotel(Versioned):
    hotel_id: str = Field(examples=["IST"])
    hotel_name: str
    region: str
    facilities: list[str] = Field(
        description="What the agency has on record. A facility that is not listed is unknown, not absent.",
        examples=[["Kapalı termal havuz"]],
    )
    policies: list[str] = Field(default_factory=list)


class ProcedureStep(BaseModel):
    step_id: str
    description: str


class Procedure(Versioned):
    call_type: str
    required_steps: list[ProcedureStep]


class Health(Versioned):
    status: str = Field(examples=["ok"])
    service: str
    version: str


class Error(Versioned):
    detail: str | list[dict[str, Any]] = Field(
        description="A message, or the list of validation errors for invalid input (422)."
    )
