"""The seeded catalog of the online travel agency (OTA) and the read-only lookups served by the API.

The agency sells rooms of several hotels: every room type belongs to one hotel.

The response shapes match `FixtureOtaData` in AIP-Service's `app/tools/ota_data.py`, plus `data_version`.
"""

import copy
import json
from datetime import date, timedelta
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
        product = self._products.get(product_id)
        if product is None:
            raise NotFoundError(f"Unknown product_id: {product_id}")
        room = self._data["room_types"][product["room_type"]]
        plan = self._data["rate_plans"][product["rate_plan"]]
        hotel = self._data["hotels"][room["hotel_id"]]
        return product, hotel, room, plan

    def _stay_quote(self, product: dict, arrival: date, departure: date) -> dict[str, Any] | None:
        for quote in product.get("stay_quotes") or []:
            if quote.get("arrival_date") == arrival.isoformat() and quote.get("departure_date") == departure.isoformat():
                return quote
        return None

    def list_products(self) -> list[dict[str, Any]]:
        summaries = []
        for product_id, product in self._products.items():
            _, hotel, room, plan = self._lookup(product_id)
            summaries.append(
                {
                    "product_id": product_id,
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
        factor = 1 - plan["discount_percent"] / 100
        rules = self._data["pricing_rules"]
        return {
            "product_id": product_id,
            "hotel_id": room["hotel_id"],
            "hotel_name": hotel["name"],
            "region": hotel["region"],
            "room_type": product["room_type"],
            "room_name": room["name"],
            "view": room["view"],
            "max_guests": room["max_guests"],
            "rate_plan": product["rate_plan"],
            "rate_plan_name": plan["name"],
            "weekday_price_per_night": round(room["weekday_price"] * factor),
            "weekend_price_per_night": round(room["weekend_price"] * factor),
            "weekend_nights": list(rules["weekend_nights"]),
            "currency": self._data["agency"]["currency"],
            "breakfast_included": plan["breakfast_included"],
            "breakfast_addon_per_person_per_night": rules["breakfast_addon_per_person_per_night"],
            "cancellation": plan["cancellation"],
            "modification": plan["modification"],
            "board": product.get("board") or plan["name"],
            "quoted_occupancy": product.get("quoted_occupancy"),
            "payment": product.get("payment"),
            "program": list(product.get("program") or []),
            "stay_quotes": copy.deepcopy(product.get("stay_quotes") or []),
            "facilities": list(hotel["facilities"]),
            "policies": list(hotel.get("policies") or []),
        }

    def get_availability(self, product_id: str, arrival: date, departure: date) -> dict[str, Any]:
        # Date order and the night limit are checked by the route.
        product, _, room, plan = self._lookup(product_id)
        factor = 1 - plan["discount_percent"] / 100
        weekend_days = {_WEEKDAYS[name] for name in self._data["pricing_rules"]["weekend_nights"]}
        nights = []
        total = 0
        for offset in range((departure - arrival).days):
            night = arrival + timedelta(days=offset)
            is_weekend = night.weekday() in weekend_days
            price = round((room["weekend_price"] if is_weekend else room["weekday_price"]) * factor)
            nights.append(
                {
                    "night_of": night.isoformat(),
                    "weekday": _WEEKDAY_NAMES[night.weekday()],
                    "weekend": is_weekend,
                    "price": price,
                    "available": night.isoformat() not in room["sold_out_nights"],
                }
            )
            total += price
        quote = self._stay_quote(product, arrival, departure)
        if quote is not None:
            total = int(quote["wire_total"])
        return {
            "product_id": product_id,
            "arrival_date": arrival.isoformat(),
            "departure_date": departure.isoformat(),
            "nights": nights,
            "all_nights_available": all(n["available"] for n in nights),
            "total_price_one_room": total,
            "currency": self._data["agency"]["currency"],
            "board": (quote or {}).get("board") or product.get("board") or plan["name"],
            "card_total": None if quote is None else quote["card_total"],
            "wire_total": None if quote is None else quote["wire_total"],
            "remaining_rooms": None if quote is None else quote["remaining_rooms"],
            "quoted_occupancy": None if quote is None else {
                "adults": quote["adults"],
                "children": quote["children"],
            },
            "payment": product.get("payment"),
        }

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
    return Catalog(data)
