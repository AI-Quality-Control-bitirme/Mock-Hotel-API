def test_hotel_rooms_and_board_plans(client):
    hotel = client.post("/console/hotels", json={"hotel_name": "Ada", "region": "Didim"}).json()
    assert hotel in [{**h, "data_version": hotel["data_version"]} for h in client.get("/console/products").json()["hotels"]]
    room = dict(hotel_id=hotel["hotel_id"], room_name="Suit", view="Deniz", max_guests=4,
                board="Sadece Oda", cancellation="İade yok", modification="Ücretsiz",
                payment=dict(wire_discount_percent=10, max_installments=3))
    create = lambda **kw: client.post("/console/products", json={**room, **kw})
    a = create().json()
    b = create(room_name="Standart").json()
    assert a["room_type"] != b["room_type"]
    assert create().status_code == 422
    plan = create(room_type=a["room_type"], board="Oda Kahvaltı").json()
    assert plan["room_type"] == a["room_type"] and plan["product_id"] != a["product_id"]
    assert create(room_type=a["room_type"], board="Oda Kahvaltı").status_code == 422
    assert client.put("/console/products/"+a["product_id"], json={
        "room_name": "Kral Suit", "daily_rates": {"2027-01-01": {"price": 850, "rooms": 4}}
    }).is_success
    assert client.put("/console/hotels/"+hotel["hotel_id"], json={"hotel_name":"Ada", "region":"Aydın"}).is_success
    p = client.get("/console/products/"+plan["product_id"]).json()
    assert (p["region"], p["room_name"], p["daily_rates"]) == ("Aydın", "Kral Suit", {})


def test_person_rates_and_restrictions(client):
    def quote(extra, departure=None, adults=2):
        day = dict(price=2800, rooms=4, reserved=1, basis="person", age_rates={"0-6":0}, **extra)
        rates = {"2027-01-01":day}
        if departure:
            rates["2027-01-02"] = departure
        assert client.put("/console/products/1001", json={"daily_rates":rates, "max_guests":4}).is_success
        params = {"arrival_date":"2027-01-01","departure_date":"2027-01-02"}
        if adults:
            params.update(adults=adults, child_ages=[8, 5])
        return client.get("/v1/products/1001/quote", params=params).json()
    q = quote({"status":"ask"})
    assert q["confirmation_required"] and not q["all_nights_available"]
    assert q["card_total"] == 7000 and q["remaining_rooms"] == 3
    assert quote({}, adults=1)["card_total"] == 5600
    assert quote({"double":5200.25})["card_total"] == 6600.25
    assert quote({}, adults=None)["card_total"] is None
    assert quote({}, adults=3)["card_total"] is None
    assert quote({}, {"ctd":True})["card_total"] is None
    for restriction in ({"cta":True}, {"min_nights":2}, {"status":"closed"}):
        assert quote(restriction)["card_total"] is None
