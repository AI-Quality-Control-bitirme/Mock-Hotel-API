def test_get_product_returns_seeded_flexible_rate(client):
    response = client.get("/v1/products/STD-FLEX")

    assert response.status_code == 200
    body = response.json()
    assert body["data_version"] == "v2"
    assert body["product_id"] == "STD-FLEX"
    assert body["room_name"] == "İstanbul Yılbaşı Paketi"
    assert body["rate_plan_name"] == "Yarım Pansiyon Havale"
    assert body["weekday_price_per_night"] == 16500
    assert body["weekend_price_per_night"] == 16500
    assert body["weekend_nights"] == ["Friday", "Saturday"]
    assert body["currency"] == "TRY"
    assert body["breakfast_included"] is True
    assert body["breakfast_addon_per_person_per_night"] == 0
    assert body["cancellation"].startswith("30 Aralık'a kadar")


def test_get_product_applies_the_non_refundable_discount(client):
    body = client.get("/v1/products/DLX-NRF").json()

    assert body["weekday_price_per_night"] == 13780
    assert body["weekend_price_per_night"] == 13780
    assert body["modification"] == "Tarih değişikliği müsaitliğe göre yapılır."


def test_unknown_product_returns_404_with_message(client):
    response = client.get("/v1/products/FAM-NRF")

    assert response.status_code == 404
    assert response.json() == {"detail": "Unknown product_id: FAM-NRF", "data_version": "v2"}


def test_product_tells_which_hotel_the_agency_sells(client):
    istanbul = client.get("/v1/products/STD-FLEX").json()
    kaz = client.get("/v1/products/DLX-FLEX").json()

    assert (istanbul["hotel_id"], istanbul["hotel_name"], istanbul["region"]) == ("IST", "Adempira İstanbul", "İstanbul")
    assert (kaz["hotel_id"], kaz["hotel_name"], kaz["region"]) == ("KAZ", "Adempira Kaz Dağları", "Kaz Dağları")
