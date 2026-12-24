"""The seeded catalog of the online travel agency (OTA) and the read-only lookups served by the API.

The agency sells rooms of several hotels: every room type belongs to one hotel.

The response shapes match `FixtureOtaData` in AIP-Service's `app/tools/ota_data.py`, plus `data_version`.
"""

import copy
import json
from datetime import date
from uuid import uuid4

from ota_api.pricing import calculate_price
from ota_api.migrate import LEGACY, upgrade
from pathlib import Path
from typing import Any

CATALOG_FILE = Path(__file__).parent / "data" / "catalog.json"

# Weekend nights are matched with date.weekday(), not a formatted day name,
# because formatted names depend on the process locale.
_WEEKDAYS = {
    "Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3,
    "Friday": 4, "Saturday": 5, "Sunday": 6,
}
_WEEKDAY_NAMES = {number: name for name, number in _WEEKDAYS.items()}

_REQUIRED_KEYS = (
    "data_version", "agency", "hotels", "pricing_rules", "room_types", "rate_plans", "products", "procedures",
)


class CatalogError(Exception):
    """The seed file is missing or malformed. The service does not start without valid data."""


class NotFoundError(Exception):
    """An unknown product ID, hotel ID or call type."""


class Catalog:
    def __init__(self, data: dict[str, Any]) -> None:
        missing = [key for key in _REQUIRED_KEYS if key not in data]
        if missing:
            raise CatalogError(f"Catalog is missing keys: {', '.join(missing)}")
        for hotel_id, hotel in data["hotels"].items():
            facilities = hotel.get("facilities")
            if not isinstance(facilities, list) or not all(isinstance(item, str) for item in facilities):
                raise CatalogError(f"{hotel_id}: facilities must be a list of texts")
            policies = hotel.get("policies", [])
            if not isinstance(policies, list) or not all(isinstance(item, str) for item in policies):
                raise CatalogError(f"{hotel_id}: policies must be a list of texts")
        for room_type, room in data["room_types"].items():
            if room.get("hotel_id") not in data["hotels"]:
                raise CatalogError(f"{room_type}: unknown hotel_id {room.get('hotel_id')}")
        for product in data["products"]:
            if product["room_type"] not in data["room_types"]:
                raise CatalogError(f"{product['product_id']}: unknown room_type {product['room_type']}")
            if product["rate_plan"] not in data["rate_plans"]:
                raise CatalogError(f"{product['product_id']}: unknown rate_plan {product['rate_plan']}")
        for name in data["pricing_rules"]["weekend_nights"]:
            if name not in _WEEKDAYS:
                raise CatalogError(f"Unknown weekend night: {name}")
        self._data = data
        self._products = {p["product_id"]: p for p in data["products"]}

    @property
    def data_version(self) -> str:
        return self._data["data_version"]

    def _lookup(self, product_id: str) -> tuple[dict, dict, dict, dict]:
        product = self._products.get(LEGACY.get(product_id, product_id))
        if product is None:
            raise NotFoundError(f"Unknown product_id: {product_id}")
        room = self._data["room_types"][product["room_type"]]
        plan = self._data["rate_plans"][product["rate_plan"]]
        hotel = self._data["hotels"][room["hotel_id"]]
        return product, hotel, room, plan

    def snapshot(self):
        # Published dictionaries are immutable. Each read sees a single revision.
        return copy.copy(self)

    def list_products(self) -> list[dict[str, Any]]:
        summaries = []
        for product_id, product in self._products.items():
            _, hotel, room, plan = self._lookup(product_id)
            summaries.append(
                {
                    "product_id": product["product_id"],
                    "name": f"{room['name']} - {plan['name']}",
                    "hotel_id": room["hotel_id"],
                    "hotel_name": hotel["name"],
                    "room_type": product["room_type"],
                    "room_name": room["name"],
                    "rate_plan": product["rate_plan"],
                    "rate_plan_name": plan["name"],
                }
            )
        return summaries

    def get_product(self, product_id: str) -> dict[str, Any]:
        product, hotel, room, plan = self._lookup(product_id)
        rules = self._data["pricing_rules"]
        return {
            "product_id": product["product_id"],
            "hotel_id": room["hotel_id"],
            "hotel_name": hotel["name"],
            "region": hotel["region"],
            "room_type": product["room_type"],
            "room_name": room["name"],
            "view": room["view"],
            "max_guests": room["max_guests"],
            "rate_plan": product["rate_plan"],
            "rate_plan_name": plan["name"],
            "currency": self._data["agency"]["currency"],
            "breakfast_included": plan["name"] != "Sadece Oda",
            "breakfast_addon_per_person_per_night": rules["breakfast_addon_per_person_per_night"],
            "cancellation": plan["cancellation"],
            "modification": plan["modification"],
            "board": plan["name"],
            "payment": product.get("payment"),
            "program": list(product.get("program") or []),
            "daily_rates": copy.deepcopy(product["daily_rates"]),
            "facilities": list(hotel["facilities"]),
            "policies": list(hotel.get("policies") or []),
        }

    def get_availability(self, product_id: str, arrival: date, departure: date, adults=None, ages=()) -> dict[str, Any]:
        product, _, room, plan = self._lookup(product_id)
        return calculate_price(product, room, plan, self._data["pricing_rules"], arrival, departure, adults, ages)

    def get_hotel(self, hotel_id: str) -> dict[str, Any]:
        hotel = self._data["hotels"].get(hotel_id)
        if hotel is None:
            raise NotFoundError(f"Unknown hotel_id: {hotel_id}")
        return {
            "hotel_id": hotel_id,
            "hotel_name": hotel["name"],
            "region": hotel["region"],
            "facilities": list(hotel["facilities"]),
            "policies": list(hotel.get("policies") or []),
        }

    def update_product(self, product_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        if patch.get("version", self.data_version) != self.data_version:
            raise ValueError("Katalog değişti. Sayfayı yenileyip tekrar deneyin.")
        draft = Catalog(copy.deepcopy(self._data))
        product, hotel, room, plan = draft._lookup(product_id)
        for field, target, key in (
            ("hotel_name", hotel, "name"), ("region", hotel, "region"),
            ("room_name", room, "name"), ("view", room, "view"),
            ("board", plan, "name"), ("cancellation", plan, "cancellation"),
            ("modification", plan, "modification"),
        ):
            if field in patch:
                target[key] = _text(patch[field], field)
        for field, target in (("facilities", hotel), ("policies", hotel), ("program", product)):
            if field in patch:
                target[field] = _text_list(patch[field], field)
        if "max_guests" in patch:
            room["max_guests"] = patch["max_guests"]
        for field in ("daily_rates", "payment"):
            if field in patch:
                product[field] = patch[field]
        draft._data["data_version"] = "v4-" + uuid4().hex[:12]
        self._data, self._products = draft._data, draft._products
        return {"data_version": draft.data_version, **draft.get_product(product_id)}

    def get_procedure(self, call_type: str) -> dict[str, Any]:
        procedures = self._data["procedures"]
        if call_type not in procedures:
            raise NotFoundError(f"Unknown call_type: {call_type}")
        # A copy, so a caller that edits the result cannot change the shared catalog.
        return {"call_type": call_type, "required_steps": copy.deepcopy(procedures[call_type])}


def load_catalog(path: Path = CATALOG_FILE) -> Catalog:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise CatalogError(f"Catalog file not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise CatalogError(f"Catalog file is not valid JSON: {path} ({exc})") from None
    return Catalog(upgrade(data) if "data_version" in data else data)


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty text")
    return value.strip()


def _text_list(value: Any, field: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{field} must be a list of texts")
    return [item.strip() for item in value if item.strip()]
