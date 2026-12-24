import pytest
from fastapi.testclient import TestClient

from ota_api.database import Database
from ota_api.catalog import CATALOG_FILE
from ota_api.main import create_app


@pytest.fixture
def client(tmp_path) -> TestClient:
    return TestClient(create_app(Database(tmp_path / "ota.sqlite3", CATALOG_FILE)))
