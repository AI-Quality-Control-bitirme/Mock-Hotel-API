def test_get_product_returns_seeded_istanbul_package(client):
    response = client.get("/v1/products/IST-NYE")

    assert response.status_code == 200
    body = response.json()
    assert body["data_version"] == "v3"
    assert body["product_id"] == "IST-NYE"
    assert body["room_name"] == "İstanbul Yılbaşı Paketi"
    assert body["rate_plan_name"] == "Yarım Pansiyon"
    assert body["weekday_price_per_night"] == 16500
    assert body["weekend_price_per_night"] == 16500
    assert body["weekend_nights"] == ["Friday", "Saturday"]
    assert body["currency"] == "TRY"
    assert body["breakfast_included"] is True
    assert body["breakfast_addon_per_person_per_night"] == 0
    assert body["cancellation"].startswith("İstanbul yılbaşı paketinde 30 Aralık")
    assert body["payment"]["card_total"] == 55000
    assert body["payment"]["wire_total"] == 49500
    assert "Kapalı termal havuz" in body["facilities"]
    assert any("Evlilik cüzdanı" in item for item in body["policies"])


def test_get_product_returns_kaz_superior_payment(client):
    body = client.get("/v1/products/KAZ-SUP").json()

    assert body["weekday_price_per_night"] == 13780
    assert body["weekend_price_per_night"] == 13780
    assert body["payment"]["card_total"] == 30620
    assert body["payment"]["wire_total"] == 27560
    assert body["modification"] == "Tarih değişikliği müsaitliğe göre yapılır, fiyat farkı uygulanır."


def test_unknown_product_returns_404_with_message(client):
    response = client.get("/v1/products/FAM-NRF")

    assert response.status_code == 404
    assert response.json() == {"detail": "Unknown product_id: FAM-NRF", "data_version": "v3"}


def test_product_tells_which_hotel_the_agency_sells(client):
    istanbul = client.get("/v1/products/IST-NYE").json()
    kaz = client.get("/v1/products/KAZ-SUP").json()
    ankara = client.get("/v1/products/ANK-HB").json()

    assert (istanbul["hotel_id"], istanbul["hotel_name"], istanbul["region"]) == ("IST", "Adempira İstanbul", "İstanbul")
    assert (kaz["hotel_id"], kaz["hotel_name"], kaz["region"]) == ("KAZ", "Adempira Kaz Dağları", "Kaz Dağları")
    assert (ankara["hotel_id"], ankara["hotel_name"], ankara["region"]) == ("ANK", "Hattuşa Termal", "Ankara")
