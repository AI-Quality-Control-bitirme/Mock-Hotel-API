"""Calendar prices in TRY. Round each night and the transfer discount to kuruş."""
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Price = Annotated[float, Field(gt=0, le=10_000_000, allow_inf_nan=False)]
Inventory = Annotated[int, Field(strict=True, ge=0, le=9999)]
ChildPrice = Annotated[float, Field(ge=0, le=10_000_000, allow_inf_nan=False)]


class DailyRate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    price: Price | None = None
    rooms: Inventory | None = None
    reserved: Inventory = 0
    status: Literal["open", "ask", "closed"] = "open"
    cta: bool = False
    ctd: bool = False
    min_nights: int = Field(1, ge=1, le=30)
    basis: Literal["room", "person"] = "room"
    single: Price | None = None
    double: Price | None = None
    child: ChildPrice | None = None
    child2: ChildPrice | None = None
    child3: ChildPrice | None = None
    age_rates: dict[Literal["0-6", "7-12", "13-17"], ChildPrice] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_rate(self):
        if self.price is None and self.rooms is None and not (self.cta or self.ctd or self.status == "closed"):
            raise ValueError("Gecelik fiyat veya kontenjan girin.")
        if self.reserved > (self.rooms or 0):
            raise ValueError("Rezervasyon sayısı kontenjanı aşamaz.")
        return self


class Payment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    wire_discount_percent: int = Field(strict=True, ge=0, le=100)
    max_installments: int = Field(strict=True, ge=1, le=36)
    installments_interest_free: bool = True


def money(value):
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def night_price(rate, adults, ages):
    if not rate.get("price"):
        return None
    base = money(rate["price"])
    if rate.get("basis") != "person":
        return base
    if not adults:
        return None
    if adults == 1:
        amount = money(rate.get("single", base * Decimal("1.5")))
    else:
        amount = money(rate.get("double", base * 2)) + base * (adults - 2)
    for index, age in enumerate(ages):
        band = "0-6" if age <= 6 else "7-12" if age <= 12 else "13-17"
        key = ("child", "child2", "child3")[min(index, 2)]
        default = base / (2 if index == 0 else 4)
        amount += money(rate.get("age_rates", {}).get(band, rate.get(key, default)))
    return amount


def calculate_price(product, room, plan, rules, arrival: date, departure: date, adults=None, ages=()):
    rates = product["daily_rates"]
    first = rates.get(arrival.isoformat(), {})
    stay = (departure - arrival).days
    reasons = []
    if first.get("cta"):
        reasons.append("Giriş günü girişe kapalı (CTA).")
    if rates.get(departure.isoformat(), {}).get("ctd"):
        reasons.append("Çıkış günü çıkışa kapalı (CTD).")
    if stay < first.get("min_nights", 1):
        reasons.append(f"En az {first['min_nights']} gece konaklama gerekiyor.")
    if (adults or 0) + len(ages) > room["max_guests"]:
        reasons.append("Oda kapasitesi aşıldı.")
    nights = []
    for offset in range(stay):
        day = arrival + timedelta(days=offset)
        key = day.isoformat()
        weekday = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")[day.weekday()]
        rate = rates.get(key, {})
        price = night_price(rate, adults, ages)
        if rate.get("basis") == "person" and not adults and "Kişi sayısı gerekli." not in reasons:
            reasons.append("Kişi sayısı gerekli.")
        rooms = max(0, rate.get("rooms", 0) - rate.get("reserved", 0))
        status = rate.get("status", "open") if rooms and rate.get("price") else "closed"
        nights.append(dict(night_of=key, weekday=weekday, weekend=weekday in rules["weekend_nights"],
                           price=price, status=status, basis=rate.get("basis", "room"),
                           remaining_rooms=rooms if status != "closed" else 0, available=status == "open"))
    if any(n["status"] == "closed" for n in nights):
        reasons.append("Satışa kapalı veya fiyatı eksik gece var.")
    ask = any(n["status"] == "ask" for n in nights)
    card = sum(n["price"] for n in nights) if not reasons else None
    payment = product["payment"]
    discount = money(card * payment["wire_discount_percent"] / 100) if card is not None else None
    return dict(product_id=product["product_id"], arrival_date=arrival, departure_date=departure,
                nights=nights, all_nights_available=not reasons and not ask,
                confirmation_required=ask and not reasons, restrictions=reasons,
                remaining_rooms=min(n["remaining_rooms"] for n in nights), board=plan["name"],
                currency="TRY", total_price_one_room=card, card_total=card, wire_discount=discount,
                wire_total=card - discount if card is not None else None, payment=payment.copy(),
                max_guests=room["max_guests"], cancellation=plan["cancellation"])
