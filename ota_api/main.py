"""FastAPI application for the Mock OTA API."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from ota_api import __version__
from ota_api.api import console, health, v1
from ota_api.catalog import Catalog
from ota_api.database import Database
from ota_api.config import get_settings

STATIC_DIR = Path(__file__).parent / "static"


def create_app(catalog: Catalog | Database | None = None) -> FastAPI:
    # A missing or malformed seed file raises CatalogError here, so the service never starts empty.
    catalog = catalog or Database(get_settings().database_path, get_settings().catalog_path)

    app = FastAPI(
        title="Mock OTA API",
        description=(
            "Read-only data of a fictional online travel agency (OTA) for the AI Evaluation Service: "
            "the hotel rooms it sells, their prices and its call procedures. It never creates or changes bookings. Every response contains `data_version`."
        ),
        version=__version__,
    )
    app.state.catalog = catalog

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            {"detail": exc.detail, "data_version": catalog.data_version},
            status_code=exc.status_code,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            {"detail": jsonable_encoder(exc.errors()), "data_version": catalog.data_version},
            status_code=422,
        )

    app.include_router(health.router)
    app.include_router(v1.router)
    app.include_router(console.router)

    @app.get("/", include_in_schema=False)
    def console_home() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
