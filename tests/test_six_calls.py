"""Prices expected by the six-call assessment, independent of the language model."""
from pathlib import Path

from fastapi.testclient import TestClient

from ota_api.database import Database
from ota_api.main import create_app


def test_six_calls_fixture(tmp_path):
    path = Path(__file__).parents[1] / "docs" / "six-calls-catalog.json"
    client = TestClient(create_app(Database(tmp_path / "demo.sqlite3", path)))
    for product, arrival, departure, card, wire, count in [
        (1001, "2026-12-31", "2027-01-03", 55000, 49500, 5),
        (1002, "2027-01-01", "2027-01-03", 30620, 29089, 7),
        (1004, "2026-12-24", "2026-12-25", 2400, 2400, 1),
        (1005, "2026-12-24", "2026-12-25", 2000, 2000, 1),
        (1006, "2026-12-25", "2026-12-27", 40000, 36000, 1),
        (1007, "2026-12-25", "2026-12-27", 54000, 48600, 1),
        (1008, "2027-01-02", "2027-01-03", 17500, 15750, 2),
        (1009, "2027-01-02", "2027-01-03", 18000, 16200, 1),
        (1009, "2026-12-31", "2027-01-02", 56000, 50400, 1),
        (1011, "2027-08-10", "2027-08-15", 41290, 37161, 4),
    ]:
        q = client.get(f"/v1/products/{product}/availability", params={
            "arrival_date": arrival, "departure_date": departure,
        }).json()
        assert (q["card_total"], q["wire_total"], q["remaining_rooms"]) == (card, wire, count)
