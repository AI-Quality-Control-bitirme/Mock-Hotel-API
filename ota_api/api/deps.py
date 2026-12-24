from fastapi import Request

from ota_api.catalog import Catalog


def get_catalog(request: Request) -> Catalog:
    catalog = request.app.state.catalog
    return catalog.snapshot() if request.method == "GET" else catalog
