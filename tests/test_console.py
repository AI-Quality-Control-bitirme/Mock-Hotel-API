import json
from pathlib import Path

from fastapi.testclient import TestClient

from ota_api.catalog import CATALOG_FILE
from ota_api.database import Database
from ota_api.main import create_app


def _client(tmp_path: Path) -> TestClient:
    path = tmp_path / "catalog.json"
    path.write_text(CATALOG_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    return TestClient(create_app(Database(tmp_path / "test.sqlite3", path)))


def test_console_lists_products_with_prices(tmp_path):
    client = _client(tmp_path)
    body = client.get("/console/products").json()
    ids = {item["product_id"] for item in body["products"]}
    assert ids == {"1001", "1002", "1003"}
    kaz = next(item for item in body["products"] if item["product_id"] == "1002")
    seed = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
    seeded = next(item for item in seed["products"] if item["product_id"] == "1002")
    assert kaz["payment"]["wire_discount_percent"] == seeded["payment"]["wire_discount_percent"]


def test_console_updates_one_product_without_changing_the_others(tmp_path):
    client = _client(tmp_path)
    before = client.get("/v1/products/1001").json()
    response = client.put("/console/products/1002", json={
        "board": "Oda Kahvaltı",
        "payment": {"wire_discount_percent": 7, "max_installments": 4},
        "cancellation": "Kaz Dağları için 20 Aralık'a kadar ücretsiz iptal.",
    })
    assert response.status_code == 200
    kaz = client.get("/console/products/1002").json()
    istanbul = client.get("/v1/products/1001").json()
    assert kaz["board"] == "Oda Kahvaltı"
    assert "weekday_price_per_night" not in kaz
    assert kaz["payment"]["wire_discount_percent"] == 7
    assert kaz["cancellation"].startswith("Kaz Dağları")
    assert istanbul["cancellation"] == before["cancellation"]
    reloaded = _client(tmp_path).get("/v1/products/1002").json()
    assert reloaded["board"] == reloaded["rate_plan_name"] == "Oda Kahvaltı"
    assert reloaded["payment"]["wire_discount_percent"] == 7


def test_console_home_serves_the_product_screen(tmp_path):
    client = _client(tmp_path)
    page = client.get("/")
    assert page.status_code == 200
    assert "Oteller ve odalar" in page.text
    assert "Ses kaydı yükle" in page.text
    assert "Toollar" in page.text
    assert "GET /v1/products/{product_id}" in page.text
    assert "get_availability" in page.text


def test_range_quote_is_shared_with_aip_and_survives_restart(tmp_path):
    client = _client(tmp_path)
    url = "/console/products/1002"
    old = client.get(url).json()["data_version"]
    response = client.put(url, json={
        "version": old,
        "daily_rates": {"2026-12-31": {"price": 1000, "rooms": 5}, "2027-01-02": {"price": 2000, "rooms": 4}, "2027-01-01": {"price": 999, "rooms": 2}, "2027-01-03": {"rooms": 0}},
        "payment": {"max_installments": 3, "wire_discount_percent": 7},
    })
    assert response.status_code == 200 and response.json()["data_version"] != old
    assert client.put(url, json={"version": old, "max_guests": 4}).status_code == 422
    client = _client(tmp_path)
    base = "/v1/products/1002/"
    params = {"arrival_date": "2026-12-31", "departure_date": "2027-01-03"}
    q = client.get(base + "quote", params=params).json()
    assert q == client.get(base + "availability", params=params).json()
    assert [n["price"] for n in q["nights"]] == [1000, 999, 2000]
    assert q["all_nights_available"] and q["remaining_rooms"] == 2
    assert q["card_total"] == 3999 and q["wire_total"] == 3719.07
    params["departure_date"] = "2027-01-04"
    assert not client.get(base + "quote", params=params).json()["all_nights_available"]


def test_invalid_updates_leave_no_partial_changes(client):
    url = "/console/products/1001"
    old = client.get(url).json()
    for patch in [{"payment": {"card_total": 100}}, {"stay_quotes": []}, {"rooms": -1},
                  {"daily_rates": {"2026-02-29": {"rooms": 1}}}, {"daily_rates": {"2026-01-02": {}}},
                  {"hotel_name": "Changed", "board": None}, {"hotel_name": "Changed", "view": " "}]:
        assert client.put(url, json=patch).status_code == 422
        assert client.get(url).json() == old


def test_create_with_new_and_existing_hotel(client):
    body = dict(room_name="Aile odası", view="Deniz", hotel_name="Örnek Otel", region="Muğla",
                board="Oda Kahvaltı", cancellation="İadesiz", modification="Yok", max_guests=4,
                payment=dict(max_installments=3, wire_discount_percent=5))
    url = "/console/products"
    assert client.post(url, json={**body, "weekday_price_per_night": 99}).status_code == 422
    response = client.post(url, json=body)
    assert response.status_code == 201, response.text
    product = response.json()
    assert product["product_id"] == "1004"
    assert product["daily_rates"] == {}
    assert client.post(url, json=body).status_code == 422
    new = client.post(url, json={**body, "hotel_id": product["hotel_id"], "hotel_name": "Ignored", "room_name": "Balkonlu oda"})
    assert new.status_code == 201, new.text
    assert new.json()["product_id"] == "1005"
    assert new.json()["hotel_name"] == "Örnek Otel"
    q = "/v1/products/1004/quote?arrival_date=2027-01-01&departure_date=2027-01-02"
    assert client.get(q).json()["card_total"] is None
    client.put(url + "/1004", json={"daily_rates": {"2027-01-01": {"price": 500, "rooms": 1}}})
    assert client.get(q).json()["wire_total"] == 475
    assert client.get(q.replace("1004", "1005")).json()["wire_total"] is None
    assert client.get("/v1/products/IST-NYE").json()["product_id"] == "1001"


def test_recordings_require_company_session(client):
    assert client.get("/console/recordings").status_code == 401
    assert client.get("/console/recordings/12345678-1234-1234-1234-123456789abc/audio").status_code == 401
    assert client.get("/console/recordings/bad-id/audio").status_code == 422
    assert 'data-view="recordings"' in client.get("/").text


def test_recordings_proxy_uses_admin_scope_and_no_cache(client, monkeypatch):
    import httpx

    call = "12345678-1234-1234-1234-123456789abc"
    headers = {"Authorization": "Bearer test-session"}

    def admin_get(url, headers, timeout):
        assert headers == {"Authorization": "Bearer test-session"}
        if url.endswith("/calls"):
            return httpx.Response(200, json=[{"call_id": call, "product_id": "1001",
                                              "representative_name": "private", "overall_score": 0}])
        if url.endswith("/calls/" + call + "/audio"):
            return httpx.Response(200, content=b"RIFF", headers={"content-type": "audio/wav"})
        return httpx.Response(404, json={"detail": "Not found"})

    monkeypatch.setattr("ota_api.api.console.httpx.get", admin_get)
    rows = client.get("/console/recordings", headers=headers)
    assert rows.headers["cache-control"] == "private, no-store"
    assert rows.json()[0]["overall_score"] == 0
    assert "representative_name" not in rows.json()[0]
    audio = client.get(f"/console/recordings/{call}/audio", headers=headers)
    assert audio.content == b"RIFF" and audio.headers["cache-control"] == "private, no-store"
    assert client.get(f"/console/recordings/{call[:-1]}0/audio", headers=headers).status_code == 404
