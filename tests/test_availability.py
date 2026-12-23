import pytest


def availability(client, product_id, arrival, departure):
    return client.get(
        f"/v1/products/{product_id}/availability",
        params={"arrival_date": arrival, "departure_date": departure},
    )


def test_friday_and_saturday_nights_use_the_weekend_price(client):
    # Thursday 10 Dec 2026 to Monday 14 Dec 2026.
    response = availability(client, "IST-NYE", "2026-12-10", "2026-12-14")

    assert response.status_code == 200
    body = response.json()
    assert body["data_version"] == "v3"
    assert [(n["night_of"], n["weekday"], n["weekend"], n["price"]) for n in body["nights"]] == [
        ("2026-12-10", "Thursday", False, 16500),
        ("2026-12-11", "Friday", True, 16500),
        ("2026-12-12", "Saturday", True, 16500),
        ("2026-12-13", "Sunday", False, 16500),
    ]
    assert body["total_price_one_room"] == 66000
    assert body["all_nights_available"] is True
    assert body["currency"] == "TRY"
    assert body["card_total"] is None


def test_new_year_package_and_kaz_stay_match_the_call_quotes(client):
    istanbul = availability(client, "IST-NYE", "2026-12-31", "2027-01-03").json()
    kaz = availability(client, "KAZ-SUP", "2027-01-01", "2027-01-03").json()

    assert istanbul["all_nights_available"] is True
    assert istanbul["total_price_one_room"] == 49500
    assert istanbul["card_total"] == 55000
    assert istanbul["wire_total"] == 49500
    assert istanbul["remaining_rooms"] == 5
    assert istanbul["quoted_occupancy"] == {"adults": 2, "children": 1}
    assert kaz["all_nights_available"] is True
    assert kaz["total_price_one_room"] == 27560
    assert kaz["card_total"] == 30620
    assert kaz["wire_total"] == 27560
    assert kaz["remaining_rooms"] == 3


def test_sold_out_nights_are_marked_unavailable(client):
    body = availability(client, "KAZ-SUP", "2026-11-20", "2026-11-23").json()

    assert [(n["night_of"], n["available"]) for n in body["nights"]] == [
        ("2026-11-20", True),
        ("2026-11-21", True),
        ("2026-11-22", True),
    ]
    assert body["all_nights_available"] is True
    assert body["total_price_one_room"] == 13780 * 3


def test_unknown_product_returns_404(client):
    response = availability(client, "XYZ", "2026-12-10", "2026-12-11")

    assert response.status_code == 404
    assert response.json()["detail"] == "Unknown product_id: XYZ"


@pytest.mark.parametrize(
    ("arrival", "departure", "message"),
    [
        ("2026-12-10", "2026-12-10", "departure_date must be after arrival_date"),
        ("2026-12-12", "2026-12-10", "departure_date must be after arrival_date"),
        ("2026-12-01", "2027-01-01", "the stay may be at most 30 nights"),
    ],
)
def test_impossible_stay_returns_422_with_message(client, arrival, departure, message):
    response = availability(client, "IST-NYE", arrival, departure)

    assert response.status_code == 422
    assert response.json() == {"detail": message, "data_version": "v3"}


@pytest.mark.parametrize(
    "params",
    [
        {"arrival_date": "2026-13-01", "departure_date": "2026-12-14"},
        {"arrival_date": "tomorrow", "departure_date": "2026-12-14"},
        {"arrival_date": "2026-12-10"},
    ],
)
def test_invalid_or_missing_dates_return_422(client, params):
    response = client.get("/v1/products/IST-NYE/availability", params=params)

    assert response.status_code == 422
    body = response.json()
    assert body["data_version"] == "v3"
    assert body["detail"][0]["loc"][0] == "query"
