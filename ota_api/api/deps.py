from fastapi import Request

from ota_api.catalog import Catalog


def get_catalog(request: Request) -> Catalog:
    return request.app.state.catalog
