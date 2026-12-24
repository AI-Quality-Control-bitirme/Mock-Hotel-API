"""SQLite persistence for the small OTA. Each request reads a consistent revision."""
import json
from uuid import uuid4
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from ota_api.catalog import Catalog, NotFoundError, load_catalog
from ota_api.migrate import LEGACY, fix_seed_prices

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    id INTEGER PRIMARY KEY CHECK(id=1), version TEXT NOT NULL, agency TEXT NOT NULL, rules TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hotels (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, region TEXT NOT NULL,
    facilities TEXT NOT NULL, policies TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rooms (
    room_type TEXT PRIMARY KEY, hotel_id TEXT NOT NULL REFERENCES hotels(id),
    room_name TEXT NOT NULL, view TEXT NOT NULL, max_guests INTEGER NOT NULL CHECK(max_guests>0),
    UNIQUE(hotel_id,room_name)
);
CREATE TABLE IF NOT EXISTS products (
    id TEXT PRIMARY KEY, room_type TEXT NOT NULL REFERENCES rooms(room_type),
    plan_id TEXT NOT NULL UNIQUE, board TEXT NOT NULL, cancellation TEXT NOT NULL,
    modification TEXT NOT NULL, program TEXT NOT NULL,
    wire_discount_percent INTEGER NOT NULL CHECK(wire_discount_percent BETWEEN 0 AND 100),
    max_installments INTEGER NOT NULL CHECK(max_installments BETWEEN 1 AND 36),
    installments_interest_free INTEGER NOT NULL CHECK(installments_interest_free IN (0,1)),
    UNIQUE(room_type,board)
);
CREATE TABLE IF NOT EXISTS daily_rates (
    product_id TEXT NOT NULL REFERENCES products(id), night TEXT NOT NULL,
    price INTEGER CHECK(price>0), rooms INTEGER CHECK(rooms>=0),
    rules TEXT NOT NULL DEFAULT '{}', PRIMARY KEY(product_id,night)
);
CREATE TABLE IF NOT EXISTS procedures (call_type TEXT PRIMARY KEY, steps TEXT NOT NULL);
"""


def _save_product(db, catalog, code):
    product, hotel, room, plan = catalog._lookup(code)
    payment = product["payment"]
    db.execute("""INSERT INTO hotels VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
        name=excluded.name,region=excluded.region,facilities=excluded.facilities,policies=excluded.policies""",
        (room["hotel_id"], hotel["name"], hotel["region"], json.dumps(hotel["facilities"]),
         json.dumps(hotel.get("policies", []))))
    if db.execute("SELECT 1 FROM rooms WHERE hotel_id=? AND room_name=? AND room_type<>?",
                  (room["hotel_id"], room["name"], product["room_type"])).fetchone():
        raise ValueError("Bu oda mevcut. Yeni pansiyon için odanın içinden pansiyon ekleyin.")
    if db.execute("SELECT 1 FROM products WHERE room_type=? AND board=? AND id<>?",
                  (product["room_type"], plan["name"], code)).fetchone():
        raise ValueError("Bu pansiyon odada zaten tanımlı.")
    db.execute("""INSERT INTO rooms VALUES(?,?,?,?,?) ON CONFLICT(room_type) DO UPDATE SET
        room_name=excluded.room_name,view=excluded.view,max_guests=excluded.max_guests""",
        (product["room_type"], room["hotel_id"], room["name"], room["view"], room["max_guests"]))
    db.execute("""INSERT INTO products VALUES(?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET board=excluded.board,cancellation=excluded.cancellation,
        modification=excluded.modification,program=excluded.program,
        wire_discount_percent=excluded.wire_discount_percent,
        max_installments=excluded.max_installments,installments_interest_free=excluded.installments_interest_free""",
        (code, product["room_type"],
         product["rate_plan"], plan["name"], plan["cancellation"], plan["modification"],
         json.dumps(product.get("program", [])), payment["wire_discount_percent"], payment["max_installments"],
         payment["installments_interest_free"]))
    db.execute("DELETE FROM daily_rates WHERE product_id=?", (code,))
    db.executemany("INSERT INTO daily_rates VALUES(?,?,?,?,?)", [
        (code, day, rate.get("price"), rate.get("rooms"),
         json.dumps({k: v for k, v in rate.items() if k not in ("rooms", "price")}))
        for day, rate in product["daily_rates"].items()
    ])


def _read(db):
    settings = db.execute("SELECT * FROM settings").fetchone()
    hotels = {r["id"]: dict(name=r["name"], region=r["region"], facilities=json.loads(r["facilities"]),
                            policies=json.loads(r["policies"])) for r in db.execute("SELECT * FROM hotels")}
    procedures = {r["call_type"]: json.loads(r["steps"]) for r in db.execute("SELECT * FROM procedures")}
    rooms, plans, products = {}, {}, {}
    for r in db.execute("SELECT * FROM products JOIN rooms USING(room_type) ORDER BY products.rowid"):
        rooms[r["room_type"]] = dict(name=r["room_name"], hotel_id=r["hotel_id"], view=r["view"],
                                     max_guests=r["max_guests"])
        plans[r["plan_id"]] = dict(name=r["board"], cancellation=r["cancellation"], modification=r["modification"])
        products[r["id"]] = dict(product_id=r["id"], room_type=r["room_type"], rate_plan=r["plan_id"],
            program=json.loads(r["program"]), daily_rates={},
            payment=dict(max_installments=r["max_installments"], wire_discount_percent=r["wire_discount_percent"],
                         installments_interest_free=bool(r["installments_interest_free"])))
    for r in db.execute("SELECT * FROM daily_rates"):
        products[r["product_id"]]["daily_rates"][r["night"]] = json.loads(r["rules"]) | {
            k: r[k] for k in ("price", "rooms") if r[k] is not None
        }
    return Catalog(dict(data_version=settings["version"], pricing_rules=json.loads(settings["rules"]),
        agency=json.loads(settings["agency"]), hotels=hotels, products=list(products.values()),
        room_types=rooms, rate_plans=plans, procedures=procedures))


class Database:
    def __init__(self, path: Path, seed: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript(SCHEMA)
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM settings").fetchone():
                if db.execute("PRAGMA user_version").fetchone()[0] == 1:
                    db.execute("PRAGMA defer_foreign_keys=ON")
                    for old, new in LEGACY.items():
                        db.execute("UPDATE products SET id=?,plan_id=? WHERE id=?", (new, new + "-PLAN", old))
                        db.execute("UPDATE daily_rates SET product_id=? WHERE product_id=?", (new, old))
                    db.execute("UPDATE settings SET version='v4-numeric'")
                if db.execute("PRAGMA user_version").fetchone()[0] < 3:
                    # Preserve the previous tariff only for nights with explicit inventory or price.
                    db.execute("""UPDATE daily_rates SET
                        price=coalesce(price,(SELECT CASE WHEN strftime('%w',night) IN ('5','6')
                            THEN weekend_price ELSE weekday_price END FROM products WHERE id=product_id)),
                        rooms=coalesce(rooms,(SELECT rooms FROM products WHERE id=product_id))""")
                    for column in ("weekday_price", "weekend_price", "rooms"):
                        db.execute(f"ALTER TABLE products DROP COLUMN {column}")
                    db.execute("UPDATE settings SET version='v4-calendar'")
                    db.execute("PRAGMA user_version=3")
                if db.execute("PRAGMA user_version").fetchone()[0] == 3:
                    # Keep all IDs, nightly prices and links to historical calls.
                    db.execute("ALTER TABLE daily_rates RENAME TO rates_v3")
                    db.execute("ALTER TABLE products RENAME TO products_v3")
                    for statement in SCHEMA.split(";"):
                        if statement.strip():
                            db.execute(statement)
                    db.execute("""INSERT INTO rooms SELECT room_type,hotel_id,room_name,view,max_guests
                                  FROM products_v3""")
                    db.execute("""INSERT INTO products SELECT id,room_type,plan_id,board,cancellation,
                        modification,program,wire_discount_percent,max_installments,installments_interest_free
                        FROM products_v3""")
                    db.execute("""INSERT INTO daily_rates(product_id,night,price,rooms)
                        SELECT product_id,night,price,rooms FROM rates_v3""")
                    db.execute("DROP TABLE rates_v3")
                    db.execute("DROP TABLE products_v3")
                    db.execute("PRAGMA user_version=4")
                if db.execute("PRAGMA user_version").fetchone()[0] == 4:
                    if fix_seed_prices(db):
                        db.execute("UPDATE settings SET version='v4-seed-prices'")
                    db.execute("PRAGMA user_version=5")
                return
            catalog = load_catalog(seed)
            data = catalog._data
            db.execute("INSERT INTO settings VALUES(1,?,?,?)", (
                catalog.data_version, json.dumps(data["agency"]), json.dumps(data["pricing_rules"])))
            for p in data["products"]:
                _save_product(db, catalog, p["product_id"])
            db.executemany("INSERT INTO procedures VALUES(?,?)",
                           [(k, json.dumps(v)) for k, v in data["procedures"].items()])
            db.execute("PRAGMA user_version=5")

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        finally:
            db.close()

    @property
    def data_version(self):
        with self.connection() as db:
            return db.execute("SELECT version FROM settings").fetchone()[0]

    def snapshot(self):
        with self.connection() as db:
            db.execute("BEGIN")
            return _read(db)

    def update_product(self, product_id, patch):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            catalog = _read(db)
            updated = catalog.update_product(product_id, patch)
            _save_product(db, catalog, updated["product_id"])
            db.execute("UPDATE settings SET version=?", (catalog.data_version,))
            return updated

    def create_product(self, patch):
        with self.connection() as db:
            # The write lock covers allocation and insert, including parallel form submissions.
            db.execute("BEGIN IMMEDIATE")
            catalog = _read(db)
            code = str(db.execute("SELECT COALESCE(MAX(CAST(id AS INTEGER)),1000)+1 FROM products").fetchone()[0])
            data = catalog._data
            existing = patch.pop("hotel_id", None)
            hotel_id = existing or "H" + code
            if existing:
                if existing not in data["hotels"]:
                    raise NotFoundError("Otel bulunamadı.")
                for key in ("hotel_name", "region", "policies", "facilities"):
                    patch.pop(key, None)
            else:
                name = patch.get("hotel_name", "").strip().casefold()
                if any(h["name"].casefold() == name for h in data["hotels"].values()):
                    raise ValueError("Bu otel kayıtlı. Listeden seçin.")
                data["hotels"][hotel_id] = dict(name="", region="", facilities=[], policies=[])
            room_id, plan_id = "R" + code, code + "-PLAN"
            shared_room = patch.pop("room_type", None)
            if shared_room:
                original = data["room_types"].get(shared_room)
                if not original or original["hotel_id"] != hotel_id:
                    raise ValueError("Oda bu otele ait değil.")
                room_id = shared_room
                for k in ("room_name", "view", "max_guests"):
                    patch.pop(k, None)
            else:
                data["room_types"][room_id] = dict(hotel_id=hotel_id)
            data["rate_plans"][plan_id] = {}
            data["products"].append(dict(product_id=code, room_type=room_id, rate_plan=plan_id, daily_rates={}))
            updated = catalog.update_product(code, patch)
            _save_product(db, catalog, code)
            db.execute("UPDATE settings SET version=?", (catalog.data_version,))
            return updated

    def save_hotel(self, payload, hotel_id=None):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if payload.get("version") and payload["version"] != db.execute("SELECT version FROM settings").fetchone()[0]:
                raise ValueError("Katalog değişti. Sayfayı yenileyin.")
            if hotel_id and not db.execute("SELECT 1 FROM hotels WHERE id=?", (hotel_id,)).fetchone():
                raise NotFoundError("Otel bulunamadı.")
            code = hotel_id or "H" + uuid4().hex[:10].upper()
            if any(row["name"].casefold() == payload["hotel_name"].casefold() and row["id"] != code
                   for row in db.execute("SELECT id,name FROM hotels")):
                raise ValueError("Bu otel zaten kayıtlı.")
            db.execute("""INSERT INTO hotels VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                name=excluded.name,region=excluded.region,facilities=excluded.facilities,policies=excluded.policies""",
                (code, payload["hotel_name"], payload["region"], json.dumps(payload["facilities"]),
                 json.dumps(payload["policies"])))
            version = "v4-" + uuid4().hex[:12]
            db.execute("UPDATE settings SET version=?", (version,))
            return {"data_version": version, **_read(db).get_hotel(code)}
