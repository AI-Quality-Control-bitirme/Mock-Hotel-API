def test_get_product_returns_seeded_istanbul_package(client):
    response = client.get("/v1/products/1001")

    assert response.status_code == 200
    body = response.json()
    assert body["data_version"] == "v4"
    assert body["product_id"] == "1001"
    assert body["room_name"] == "İstanbul Yılbaşı Paketi"
    assert body["rate_plan_name"] == "Yarım Pansiyon"
    assert "weekday_price_per_night" not in body
    assert "weekend_price_per_night" not in body
    assert "stay_quotes" not in body
    assert body["currency"] == "TRY"
    assert body["breakfast_included"] is True
    assert body["breakfast_addon_per_person_per_night"] == 0
    assert body["cancellation"].startswith("İstanbul yılbaşı paketinde 15 Aralık")
    assert "card_total" not in body["payment"]
    assert "wire_total" not in body["payment"]
    assert "Kapalı termal havuz" in body["facilities"]
    assert any("Evlilik cüzdanı" in item for item in body["policies"])


def test_get_product_returns_kaz_superior_payment(client):
    body = client.get("/v1/products/1002").json()

    assert body["board"] == body["rate_plan_name"] == "Yarım Pansiyon"
    assert "İstanbul" not in body["cancellation"]
    assert body["payment"]["wire_discount_percent"] == 10
    assert body["modification"] == "Tarih değişikliği müsaitliğe göre yapılır, fiyat farkı uygulanır."


def test_unknown_product_returns_404_with_message(client):
    response = client.get("/v1/products/FAM-NRF")

    assert response.status_code == 404
    assert response.json() == {"detail": "Unknown product_id: FAM-NRF", "data_version": "v4"}


def test_product_tells_which_hotel_the_agency_sells(client):
    istanbul = client.get("/v1/products/1001").json()
    kaz = client.get("/v1/products/1002").json()
    ankara = client.get("/v1/products/1003").json()

    assert (istanbul["hotel_id"], istanbul["hotel_name"], istanbul["region"]) == ("IST", "Adempira İstanbul", "İstanbul")
    assert (kaz["hotel_id"], kaz["hotel_name"], kaz["region"]) == ("KAZ", "Kaz Dağları", "Kaz Dağları")
    assert (ankara["hotel_id"], ankara["hotel_name"], ankara["region"]) == ("ANK", "Hattuşa Termal", "Ankara")
