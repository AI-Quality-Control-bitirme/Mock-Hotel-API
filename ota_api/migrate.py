"""Upgrade the previous editable mock catalog, retaining the original on disk."""
import copy
from datetime import date, timedelta


LEGACY = {"IST-NYE": "1001", "KAZ-SUP": "1002", "ANK-HB": "1003"}


# The first console release seeded other prices than the demo calls quote. Each entry holds the wire
# discount and the nightly prices: what that release wrote, then the correct values.
SEED_PRICE_FIXES = {
    "1001": (
        (11, {"2026-12-31": 19000, "2027-01-01": 19000, "2027-01-02": 19000}),
        (10, {"2026-12-31": 19000, "2027-01-01": 18000, "2027-01-02": 18000}),
    ),
    "1002": (
        (10, {"2027-01-01": 16000, "2027-01-02": 16000}),
        (10, {"2027-01-01": 15310, "2027-01-02": 15310}),
    ),
}


def fix_seed_prices(db):
    """Correct the seeded prices. A product that someone edited in the console stays as it is."""
    fixed = False
    for product_id, (old, (discount, prices)) in SEED_PRICE_FIXES.items():
        row = db.execute("SELECT wire_discount_percent FROM products WHERE id=?", (product_id,)).fetchone()
        stored = dict(tuple(r) for r in db.execute(
            "SELECT night,price FROM daily_rates WHERE product_id=?", (product_id,)))
        if row is None or (row[0], stored) != old:
            continue
        db.execute("UPDATE products SET wire_discount_percent=? WHERE id=?", (discount, product_id))
        db.executemany("UPDATE daily_rates SET price=? WHERE product_id=? AND night=?",
                       [(price, product_id, night) for night, price in prices.items()])
        fixed = True
    return fixed


def upgrade(data):
    if data.get("schema_version") == 4:
        for p in data["products"]:
            if p["product_id"] in LEGACY:
                p["product_id"] = LEGACY[p["product_id"]]
                plan = data["rate_plans"].pop(p["rate_plan"])
                p["rate_plan"] = p["product_id"] + "-PLAN"
                data["rate_plans"][p["rate_plan"]] = plan
            room = data["room_types"][p["room_type"]]
            for day, rate in p.get("daily_rates", {}).items():
                key = "weekend_price" if date.fromisoformat(day).weekday() in (4, 5) else "weekday_price"
                if key in room:
                    rate.setdefault("price", room[key])
                    rate.setdefault("rooms", p.get("rooms", 0))
            p.pop("rooms", None)
            room.pop("weekday_price", None)
            room.pop("weekend_price", None)
        return data
    plans = {}
    for p in data["products"]:
        code = p["product_id"]
        plan = copy.deepcopy(data["rate_plans"][p["rate_plan"]])
        p["rate_plan"] = code + "-PLAN"
        plans[p["rate_plan"]] = plan
        board = p.pop("board", None) or plan["name"]
        if code == "KAZ-SUP" and board == "Oda kahvaltı" and plan["name"] == "Yarım Pansiyon":
            board = plan["name"]
        plan["name"] = "Yarım Pansiyon" if board == "Yarım pansiyon" else board
        plan.pop("breakfast_included", None)
        plan.pop("discount_percent", None)
        if code != "IST-NYE" and "İstanbul yılbaşı" in plan["cancellation"]:
            plan["cancellation"] = "Girişten en az 48 saat önce ücretsiz iptal. Sonrasında ilk gece bedeli kesilir."
        room = data["room_types"][p["room_type"]]
        if room["name"] == "Ankara Termal Yarım Pansiyon":
            room["name"] = "Ankara Termal Standart Oda"
        hotel = data["hotels"][room["hotel_id"]]
        hotel["facilities"] = [f for f in hotel["facilities"] if f not in ("Yarım pansiyon", "Yarım pansiyon, açık büfe", "Superior oda")]
        if code == "IST-NYE" and "Açık büfe" not in hotel["facilities"]:
            hotel["facilities"].append("Açık büfe")
        p.pop("quoted_occupancy", None)
        old = p.get("payment") or {}
        p["payment"] = {k: old.get(k, v) for k, v in dict(wire_discount_percent=0, max_installments=1,
                                                         installments_interest_free=True).items()}
        p["rooms"] = 10
        rates = p["daily_rates"] = {}
        for quote in p.pop("stay_quotes", []) or []:
            day = date.fromisoformat(quote["arrival_date"])
            while day < date.fromisoformat(quote["departure_date"]):
                rates[day.isoformat()] = {"rooms": quote["remaining_rooms"]}
                day += timedelta(days=1)
        for day in room.pop("sold_out_nights", []):
            rates[day] = {"rooms": 0}
    data["rate_plans"] = plans
    data.update(schema_version=4, data_version="v4")
    return upgrade(data)
