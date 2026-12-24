import pytest


def availability(client, product_id, arrival, departure):
    return client.get(
        f"/v1/products/{product_id}/availability",
        params={"arrival_date": arrival, "departure_date": departure},
    )


def test_unpriced_days_have_no_totals(client):
    # Thursday 10 Dec 2026 to Monday 14 Dec 2026.
    response = availability(client, "1001", "2026-12-10", "2026-12-14")

    assert response.status_code == 200
    body = response.json()
    assert body["data_version"] == "v4"
    assert [(n["night_of"], n["weekday"], n["weekend"], n["price"]) for n in body["nights"]] == [
        ("2026-12-10", "Thursday", False, None),
        ("2026-12-11", "Friday", True, None),
        ("2026-12-12", "Saturday", True, None),
        ("2026-12-13", "Sunday", False, None),
    ]
    assert body["total_price_one_room"] is None
    assert body["all_nights_available"] is False
    assert body["currency"] == "TRY"
    assert body["card_total"] is None


def test_new_year_package_and_kaz_stay_use_daily_rates(client):
    istanbul = availability(client, "1001", "2026-12-31", "2027-01-03").json()
    kaz = availability(client, "1002", "2027-01-01", "2027-01-03").json()

    assert istanbul["all_nights_available"] is True
    assert istanbul["total_price_one_room"] == 57000
    assert istanbul["card_total"] == 57000
    assert istanbul["wire_total"] == 50730
    assert istanbul["remaining_rooms"] == 5
    assert istanbul["max_guests"] == 3
    assert kaz["all_nights_available"] is True
    assert kaz["total_price_one_room"] == 32000
    assert kaz["card_total"] == 32000
    assert kaz["wire_total"] == 28800
    assert kaz["remaining_rooms"] == 3


def test_empty_calendar_is_closed(client):
    body = availability(client, "1002", "2026-11-20", "2026-11-23").json()

    assert [(n["night_of"], n["available"]) for n in body["nights"]] == [
        ("2026-11-20", False),
        ("2026-11-21", False),
        ("2026-11-22", False),
    ]
    assert body["all_nights_available"] is False
    assert body["total_price_one_room"] is None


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
    response = availability(client, "1001", arrival, departure)

    assert response.status_code == 422
    assert response.json() == {"detail": message, "data_version": "v4"}


@pytest.mark.parametrize(
    "params",
    [
        {"arrival_date": "2026-13-01", "departure_date": "2026-12-14"},
        {"arrival_date": "tomorrow", "departure_date": "2026-12-14"},
        {"arrival_date": "2026-12-10"},
    ],
)
def test_invalid_or_missing_dates_return_422(client, params):
    response = client.get("/v1/products/1001/availability", params=params)

    assert response.status_code == 422
    body = response.json()
    assert body["data_version"] == "v4"
    assert body["detail"][0]["loc"][0] == "query"
