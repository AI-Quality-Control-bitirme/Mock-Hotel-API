"""Liveness check used by deployment tooling and the other services."""

from fastapi import APIRouter, Depends

from ota_api import __version__
from ota_api.api.deps import get_catalog
from ota_api.catalog import Catalog
from ota_api.schemas import Health

SERVICE_NAME = "mock-ota-api"

router = APIRouter(tags=["health"])


@router.get("/health", response_model=Health)
def health(catalog: Catalog = Depends(get_catalog)) -> Health:
    """Report that the process is up and which data version it serves."""
    return Health(status="ok", service=SERVICE_NAME, version=__version__, data_version=catalog.data_version)
