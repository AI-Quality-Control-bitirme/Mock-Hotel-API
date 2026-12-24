"""Read-only endpoints of the v1 contract (`openapi/v1.json`). There are no write endpoints."""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ota_api.api.deps import get_catalog
from ota_api.catalog import Catalog, NotFoundError
from ota_api.schemas import Availability, Error, Hotel, Procedure, Product, ProductList

MAX_NIGHTS = 30

router = APIRouter(
    prefix="/v1",
    tags=["v1"],
    responses={
        status.HTTP_404_NOT_FOUND: {"model": Error, "description": "Unknown product ID, hotel ID or call type."},
        422: {"model": Error, "description": "Invalid input."},
    },
)


def _versioned(catalog: Catalog, body: dict[str, Any]) -> dict[str, Any]:
    return {"data_version": catalog.data_version, **body}


def _not_found(exc: NotFoundError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/products", response_model=ProductList, summary="list_products")
def list_products(catalog: Catalog = Depends(get_catalog)) -> dict[str, Any]:
    """All catalog products, so the precheck can map the hotels, rooms and rate plans discussed to product IDs."""
    return _versioned(catalog, {"products": catalog.list_products()})


@router.get("/products/{product_id}", response_model=Product, summary="get_product")
def get_product(product_id: str, catalog: Catalog = Depends(get_catalog)) -> dict[str, Any]:
    """Hotel, room type and rate plan of a product: use calculate_price for dated quotes. Includes breakfast, cancellation and modification terms."""
    try:
        return _versioned(catalog, catalog.get_product(product_id))
    except NotFoundError as exc:
        raise _not_found(exc) from exc


@router.get("/products/{product_id}/quote", response_model=Availability, summary="calculate_price", operation_id="calculate_price")
@router.get("/products/{product_id}/availability", response_model=Availability, summary="get_availability")
def get_availability(
    product_id: str,
    arrival_date: date = Query(description="First night, YYYY-MM-DD."),
    departure_date: date = Query(description="Day of departure (exclusive), YYYY-MM-DD."),
    adults: int | None = Query(None, ge=1, le=30),
    child_ages: list[int] = Query(default=[]),
    catalog: Catalog = Depends(get_catalog),
) -> dict[str, Any]:
    """One room, checkout excluded. Only calendar entries are priced. Totals are null if any night is unavailable."""
    if child_ages and (not adults or len(child_ages) > 29 or any(a < 0 or a > 17 for a in child_ages)):
        raise HTTPException(422, "Yetişkin sayısı ve 0–17 arası çocuk yaşlarını girin.")
    if departure_date <= arrival_date:
        raise HTTPException(status_code=422, detail="departure_date must be after arrival_date")
    if (departure_date - arrival_date).days > MAX_NIGHTS:
        raise HTTPException(status_code=422, detail=f"the stay may be at most {MAX_NIGHTS} nights")
    try:
        return _versioned(catalog, catalog.get_availability(product_id, arrival_date, departure_date, adults, child_ages))
    except NotFoundError as exc:
        raise _not_found(exc) from exc


@router.get("/hotels/{hotel_id}", response_model=Hotel, summary="get_hotel")
def get_hotel(hotel_id: str, catalog: Catalog = Depends(get_catalog)) -> dict[str, Any]:
    """Facilities of a hotel the agency sells. The hotel IDs come with the products."""
    try:
        return _versioned(catalog, catalog.get_hotel(hotel_id))
    except NotFoundError as exc:
        raise _not_found(exc) from exc


@router.get("/procedures/{call_type}", response_model=Procedure, summary="get_procedure")
def get_procedure(call_type: str, catalog: Catalog = Depends(get_catalog)) -> dict[str, Any]:
    """Mandatory procedure steps for a call type (enquiry, booking, date_change, cancellation, complaint)."""
    try:
        return _versioned(catalog, catalog.get_procedure(call_type))
    except NotFoundError as exc:
        raise _not_found(exc) from exc
