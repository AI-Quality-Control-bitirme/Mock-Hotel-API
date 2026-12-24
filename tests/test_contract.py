import json

import pytest

from ota_api.export_openapi import OPENAPI_FILE, render
from ota_api.main import create_app


def test_committed_openapi_matches_the_implementation():
    # On failure, run `python -m ota_api.export_openapi` and commit openapi/v1.json.
    assert OPENAPI_FILE.read_text(encoding="utf-8") == render()


def test_api_has_only_read_endpoints():
    spec = create_app().openapi()
    v1_paths = {
        path: operations
        for path, operations in spec["paths"].items()
        if path == "/health" or path.startswith("/v1/")
    }
    methods = {method for operations in v1_paths.values() for method in operations}
    assert methods == {"get"}


def test_write_requests_are_rejected(client):
    assert client.post("/v1/products/1001", json={}).status_code == 405
    assert client.delete("/v1/products/1001").status_code == 405


@pytest.mark.parametrize(
    "path",
    [
        "/health",
        "/v1/products",
        "/v1/products/1001",
        "/v1/products/1001/availability?arrival_date=2026-12-10&departure_date=2026-12-11",
        "/v1/procedures/enquiry",
        "/v1/hotels/IST",
        "/v1/hotels/NOPE",
        "/v1/products/NOPE",
        "/v1/products/1001/availability?arrival_date=bad&departure_date=2026-12-11",
        "/v1/unknown",
    ],
)
def test_every_response_contains_the_data_version(client, path):
    assert json.loads(client.get(path).content)["data_version"] == "v4"
