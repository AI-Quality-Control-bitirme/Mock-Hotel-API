import json

import pytest

from ota_api.catalog import CATALOG_FILE, Catalog, CatalogError


def test_get_hotel_returns_the_facilities(client):
    response = client.get("/v1/hotels/IST")

    assert response.status_code == 200
    body = response.json()
    assert {key: body[key] for key in ("data_version", "hotel_id", "hotel_name", "region")} == {
        "data_version": "v3", "hotel_id": "IST", "hotel_name": "Adempira İstanbul", "region": "İstanbul",
    }
    assert "Kapalı termal havuz" in body["facilities"]
    assert any("Evlilik cüzdanı" in item for item in body["policies"])


def test_kaz_and_ankara_hotels_are_listed(client):
    kaz = client.get("/v1/hotels/KAZ").json()
    ankara = client.get("/v1/hotels/ANK").json()

    assert kaz["hotel_name"] == "Adempira Kaz Dağları"
    assert "Superior oda" in kaz["facilities"]
    assert ankara["hotel_name"] == "Hattuşa Termal"
    assert "Termal tesis" in ankara["facilities"]


def test_unknown_hotel_returns_404_with_message(client):
    response = client.get("/v1/hotels/NOPE")

    assert response.status_code == 404
    assert response.json() == {"detail": "Unknown hotel_id: NOPE", "data_version": "v3"}


def test_every_listed_product_belongs_to_a_known_hotel(client):
    for product in client.get("/v1/products").json()["products"]:
        assert client.get(f"/v1/hotels/{product['hotel_id']}").json()["hotel_name"] == product["hotel_name"]


@pytest.mark.parametrize("facilities", [None, "havuz", ["havuz", 1]])
def test_a_hotel_without_a_list_of_facilities_stops_start_up(facilities):
    data = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
    data["hotels"]["IST"]["facilities"] = facilities

    with pytest.raises(CatalogError, match="IST: facilities"):
        Catalog(data)
