"""The first console release seeded prices that differ from the ones quoted in the demo calls."""
import sqlite3

import pytest

from ota_api.catalog import CATALOG_FILE
from ota_api.database import Database

OLD_NIGHTS = {
    "1001": {"2026-12-31": 19000, "2027-01-01": 19000, "2027-01-02": 19000},
    "1002": {"2027-01-01": 16000, "2027-01-02": 16000},
}
OLD_DISCOUNT = {"1001": 11, "1002": 10}


def nights(database, product_id):
    with database.connection() as db:
        return dict(tuple(row) for row in db.execute(
            "SELECT night,price FROM daily_rates WHERE product_id=? ORDER BY night", (product_id,)))


def discount(database, product_id):
    return database.snapshot().get_product(product_id)["payment"]["wire_discount_percent"]


@pytest.fixture
def old_file(tmp_path):
    """A database as the first console release left it on a developer's computer."""
    path = tmp_path / "ota.sqlite3"
    Database(path, CATALOG_FILE)
    run(path, "PRAGMA user_version=4")
    for product_id, prices in OLD_NIGHTS.items():
        run(path, "UPDATE products SET wire_discount_percent=? WHERE id=?", OLD_DISCOUNT[product_id], product_id)
        for night, price in prices.items():
            run(path, "UPDATE daily_rates SET price=? WHERE product_id=? AND night=?", price, product_id, night)
    return path


def run(path, statement, *values):
    db = sqlite3.connect(path)
    with db:
        db.execute(statement, values)
    db.close()


def test_untouched_old_prices_are_corrected(old_file):
    database = Database(old_file, CATALOG_FILE)

    assert nights(database, "1001") == {"2026-12-31": 19000, "2027-01-01": 18000, "2027-01-02": 18000}
    assert nights(database, "1002") == {"2027-01-01": 15310, "2027-01-02": 15310}
    assert discount(database, "1001") == 10
    assert database.data_version != "v4"


def test_a_product_edited_in_the_console_keeps_its_prices(old_file):
    run(old_file, "UPDATE daily_rates SET price=17000 WHERE product_id='1002' AND night='2027-01-02'")
    run(old_file, "UPDATE products SET wire_discount_percent=15 WHERE id='1001'")

    database = Database(old_file, CATALOG_FILE)

    assert nights(database, "1002") == {"2027-01-01": 16000, "2027-01-02": 17000}
    assert nights(database, "1001") == OLD_NIGHTS["1001"]
    assert discount(database, "1001") == 15


def test_an_extra_night_added_in_the_console_keeps_the_prices(old_file):
    run(old_file, "INSERT INTO daily_rates VALUES('1002','2027-01-03',16000,3,'{}')")

    database = Database(old_file, CATALOG_FILE)

    assert nights(database, "1002") == OLD_NIGHTS["1002"] | {"2027-01-03": 16000}


def test_the_correction_runs_only_once(old_file):
    Database(old_file, CATALOG_FILE)
    for night in OLD_NIGHTS["1002"]:
        run(old_file, "UPDATE daily_rates SET price=16000 WHERE product_id='1002' AND night=?", night)

    database = Database(old_file, CATALOG_FILE)

    assert nights(database, "1002") == OLD_NIGHTS["1002"]
