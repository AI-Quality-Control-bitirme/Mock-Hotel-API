"""Console endpoints used by the Mock OTA screens. The v1 contract stays read-only."""

from uuid import UUID
from datetime import date
from fastapi.responses import JSONResponse, Response
from typing import Any, Literal

from ota_api.pricing import DailyRate, Payment

import httpx
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ota_api.api.deps import get_catalog
from ota_api.catalog import Catalog, NotFoundError
from ota_api.config import get_settings

router = APIRouter(prefix="/console", tags=["console"])


class LoginRequest(BaseModel):
    email: str
    password: str


class ProductPatch(BaseModel):
    hotel_name: str | None = None
    region: str | None = None
    room_name: str | None = None
    view: str | None = None
    model_config = ConfigDict(extra="forbid")
    version: str | None = None
    board: Literal["Sadece Oda", "Oda Kahvaltı", "Yarım Pansiyon", "Tam Pansiyon", "Her Şey Dahil"] | None = None
    max_guests: int | None = Field(None, ge=1, le=30)
    daily_rates: dict[date, DailyRate] | None = None
    cancellation: str | None = None
    modification: str | None = None
    facilities: list[str] | None = None
    policies: list[str] | None = None
    program: list[str] | None = None
    payment: Payment | None = None

    @model_validator(mode="after")
    def require_values(self):
        if not self.model_fields_set or any(getattr(self, k) is None for k in self.model_fields_set):
            raise ValueError("Boş alan gönderilemez.")
        return self


class NewProduct(ProductPatch):
    room_type: str | None = None
    hotel_id: str | None = None
    room_name: str
    view: str
    board: Literal["Sadece Oda", "Oda Kahvaltı", "Yarım Pansiyon", "Tam Pansiyon", "Her Şey Dahil"]
    max_guests: int = Field(ge=1, le=30)
    cancellation: str
    modification: str
    payment: Payment

    @model_validator(mode="after")
    def hotel_details(self):
        if self.daily_rates is not None:
            raise ValueError("Fiyat ve kontenjanı ürün oluşturduktan sonra takvimden girin.")
        if not self.hotel_id and not (self.hotel_name and self.region):
            raise ValueError("Yeni otel için ad ve bölge zorunlu.")
        return self


@router.post("/products", status_code=201)
def create_product(body: NewProduct, catalog=Depends(get_catalog)) -> dict[str, Any]:
    try:
        return catalog.create_product(body.model_dump(mode="json", exclude_none=True))
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _admin_url(path: str) -> str:
    return get_settings().admin_service_url.rstrip("/") + path


def _forward_error(response: httpx.Response) -> HTTPException:
    detail: Any
    try:
        body = response.json()
        detail = body.get("detail", body) if isinstance(body, dict) else body
    except ValueError:
        detail = response.text or "Admin Service request failed"
    return HTTPException(status_code=response.status_code, detail=detail)


@router.get("/products")
def list_console_products(catalog: Catalog = Depends(get_catalog)) -> dict[str, Any]:
    products = []
    for summary in catalog.list_products():
        products.append({**summary, **catalog.get_product(summary["product_id"])})
    return {"data_version": catalog.data_version, "products": products, "hotels": [catalog.get_hotel(k) for k in catalog._data["hotels"]]}


@router.get("/products/{product_id}")
def get_console_product(product_id: str, catalog: Catalog = Depends(get_catalog)) -> dict[str, Any]:
    try:
        return {"data_version": catalog.data_version, **catalog.get_product(product_id)}
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/products/{product_id}")
def update_console_product(
    product_id: str,
    patch: ProductPatch,
    catalog: Catalog = Depends(get_catalog),
) -> dict[str, Any]:
    try:
        updated = catalog.update_product(product_id, patch.model_dump(mode="json", exclude_none=True))
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return updated


@router.post("/login")
def login(body: LoginRequest) -> dict[str, Any]:
    try:
        response = httpx.post(
            _admin_url("/auth/login"),
            json={"email": body.email, "password": body.password},
            timeout=15,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Admin Service unreachable") from exc
    if response.status_code >= 400:
        raise _forward_error(response)
    return response.json()


@router.get("/representatives")
def representatives(authorization: str | None = Header(default=None)) -> list[dict[str, Any]]:
    if not authorization:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        response = httpx.get(
            _admin_url("/representatives"),
            headers={"Authorization": authorization},
            timeout=15,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Admin Service unreachable") from exc
    if response.status_code >= 400:
        raise _forward_error(response)
    return response.json()


@router.post("/calls", status_code=status.HTTP_201_CREATED)
async def upload_call(
    representative_id: str = Form(),
    product_id: str = Form(),
    audio: UploadFile = File(),
    call_date: date | None = Form(None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    if not authorization:
        raise HTTPException(status_code=401, detail="Authentication required")
    content = await audio.read()
    files = {"audio": (audio.filename or "recording.wav", content, audio.content_type or "application/octet-stream")}
    data = {"representative_id": representative_id, "product_id": product_id.strip().upper()}
    if call_date:
        data["call_date"] = call_date.isoformat()
    try:
        response = httpx.post(
            _admin_url("/calls"),
            headers={"Authorization": authorization},
            data=data,
            files=files,
            timeout=60,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Admin Service unreachable") from exc
    if response.status_code >= 400:
        raise _forward_error(response)
    return response.json()


def _call_request(path: str, authorization: str | None) -> httpx.Response:
    if not authorization:
        raise HTTPException(status_code=401, detail="Şirket hesabıyla giriş yapın.")
    try:
        response = httpx.get(_admin_url(path), headers={"Authorization": authorization}, timeout=30)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Çağrı servisine erişilemiyor.") from exc
    if response.status_code != 200:
        raise _forward_error(response)
    return response


@router.get("/recordings")
def recordings(authorization: str | None = Header(default=None)) -> Response:
    """Admin enforces company and role access. Do not expose a static WAV directory."""
    rows = _call_request("/calls", authorization).json()
    fields = ("call_id", "product_id", "original_filename", "uploaded_at", "evaluation_phase",
              "overall_score", "scorecard_ready")
    return JSONResponse([{key: row.get(key) for key in fields} for row in rows],
                        headers={"Cache-Control": "private, no-store"})


@router.get("/recordings/{call_id}/audio")
def recording_audio(call_id: UUID, authorization: str | None = Header(default=None)) -> Response:
    upstream = _call_request(f"/calls/{call_id}/audio", authorization)
    mime = upstream.headers.get("content-type", "").split(";")[0]
    if mime not in {"audio/wav", "audio/mpeg"}:
        raise HTTPException(502, "Ses dosyası alınamadı.")
    return Response(upstream.content, media_type=mime, headers={"Cache-Control": "private, no-store"})


class HotelDetails(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    hotel_name: str = Field(min_length=1, max_length=150)
    region: str = Field(min_length=1, max_length=150)
    facilities: list[str] = Field(default_factory=list)
    policies: list[str] = Field(default_factory=list)
    version: str | None = None


@router.post("/hotels", status_code=201)
@router.put("/hotels/{hotel_id}")
def save_hotel(body: HotelDetails, hotel_id: str | None = None, catalog=Depends(get_catalog)):
    try:
        return catalog.save_hotel(body.model_dump(), hotel_id)
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
