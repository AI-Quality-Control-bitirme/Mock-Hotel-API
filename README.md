# Mock OTA API

A read-only REST API with the data of a fictional online travel agency (OTA), "Adempira" (SoW §6.2 E4, UC06, UC07). The agency sells rooms of several hotels, now Adempira İstanbul and Adempira Kaz Dağları. The AI Evaluation Service checks what the agency's representative said against this data. It is not connected to a real agency or hotel and never creates or changes bookings (SoW §6.3).

The SoW calls this service "mock hotel API". It is the same service: the callers are customers of an agency, so the data is organised by agency and hotel.

It is a separate service (SoW E4) with its own dependencies, tests, container and `/health`, so it can be redeployed without the other services (AC12). The code was first reviewed as [AIP-Service PR #7](https://github.com/AI-Quality-Control-bitirme/AIP-Service/pull/7) and moved to this repository unchanged.

## Requirements

- Python 3.12
- No external services.

## Setup and run

Run all commands from the repository root.

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m ota_api
```

Linux / macOS:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m ota_api
```

- `GET http://127.0.0.1:8003/health` → `200 {"status": "ok", "service": "mock-ota-api", "version": "0.2.0", "data_version": "v2"}`
- Interactive API docs: `http://127.0.0.1:8003/docs`

## Container

```bash
docker build -t mock-ota-api .
docker run --rm -p 8003:8003 mock-ota-api
```

The image runs as a non-root user and has a `HEALTHCHECK` on `/health`.

## Endpoints (v1)

The contract is committed in [`openapi/v1.json`](openapi/v1.json). There are only `GET` endpoints.

| Operation | Request | Returns |
|---|---|---|
| `list_products` | `GET /v1/products` | `{"data_version": "v2", "products": [...]}`: every product with `product_id`, `name`, `hotel_id`, `hotel_name`, `room_type`, `room_name`, `rate_plan` and `rate_plan_name`, in seed order. The precheck uses it to map what was discussed to product IDs (SCRUM-90). An empty catalog returns an empty list. |
| `get_product` | `GET /v1/products/{product_id}` | Hotel and region, room type, rate plan, weekday / weekend price per night (rate plan discount applied), breakfast, cancellation and modification terms. |
| `get_availability` | `GET /v1/products/{product_id}/availability?arrival_date=YYYY-MM-DD&departure_date=YYYY-MM-DD` | One entry per night from arrival (inclusive) to departure (exclusive): weekday, weekend flag, price, availability; plus the total for one room. Friday and Saturday nights use the weekend price; sold-out nights have `available: false`. |
| `get_hotel` | `GET /v1/hotels/{hotel_id}` | Hotel name, region and `facilities` (SCRUM-97). A facility that is not listed is unknown, not absent; the list is empty when the agency has no data. The hotel IDs come with the products. |
| `get_procedure` | `GET /v1/procedures/{call_type}` | Mandatory steps for `enquiry`, `booking`, `date_change`, `cancellation` or `complaint`. |

`get_product`, `get_availability` and `get_procedure` are the three SoW operations. `get_hotel` lets the evaluation check what the representative says about a hotel. `list_products` is the list endpoint the precheck needs (SCRUM-77 open question #2). The response fields are the same as `FixtureOtaData` in AIP-Service's `app/tools/ota_data.py` plus `data_version`; see [`docs/ota-api-for-precheck.md`](docs/ota-api-for-precheck.md).

**Data version.** Every response, including errors and `/health`, contains `data_version` (now `v2`), so an evaluation can be traced to the data it was checked against.

**Errors.** The body is `{"detail": ..., "data_version": "v2"}`.

- `404`: unknown product ID, hotel ID or call type, e.g. `"Unknown product_id: FAM-NRF"`.
- `422`: invalid input. A date that is not `YYYY-MM-DD` or a missing date returns the list of validation errors; `departure_date` not after `arrival_date`, or a stay longer than 30 nights, returns a message.

## Seed data

`ota_api/data/catalog.json` has the `agency`, its `hotels`, the `room_types` of each hotel, `rate_plans`, `products` (a room type with a rate plan) and the agency's call `procedures`. Prices, terms and hotel facilities follow the recorded development calls (SCRUM-109, SCRUM-97). No call describes Adempira Kaz Dağları, so its facilities are empty. The product IDs `STD-FLEX`, `STD-NRF`, `DLX-FLEX`, `DLX-NRF` and `FAM-FLEX` are a contract: the SCRUM-28 transcripts and the precheck are written against them. Later versions only add products, fields and dates, and change `data_version`.

`v2` split the single company of `v1` into an agency and its hotels, added `hotel_id`, `hotel_name` and `region` to the products, and renamed the procedure step `greet_with_hotel_and_name` to `greet_with_agency_and_name`. The paths did not change.

If the seed file is missing or malformed, the service stops at start-up with a `CatalogError`; it never serves an empty catalog.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `HOST` | `127.0.0.1` | Address to listen on. The container sets `0.0.0.0`. |
| `PORT` | `8003` | Port to listen on (1–65535). |
| `LOG_LEVEL` | `info` | `critical`, `error`, `warning`, `info` or `debug`. |
| `CATALOG_PATH` | `ota_api/data/catalog.json` | Seed file to serve. |

## Test

```bash
pytest
```

The tests cover every endpoint and its errors, that the listed product IDs are exactly the frozen five, the data version in every response, that there are no write endpoints, and that `openapi/v1.json` matches the code. After changing an endpoint or a response model, regenerate the contract and commit it:

```bash
python -m ota_api.export_openapi
```

CI (`.github/workflows/ci.yml`) runs the tests, builds the image and checks `/health` in the running container.

## Project layout

```
ota_api/
  __init__.py        service version
  __main__.py        `python -m ota_api` entry point
  config.py          settings from environment variables
  catalog.py         seed loading and the read-only lookups
  schemas.py         response models (the OpenAPI contract)
  main.py            FastAPI application factory and error format
  export_openapi.py  writes openapi/v1.json
  api/health.py      GET /health
  api/v1.py          GET /v1/... endpoints
  data/catalog.json  seed data (v2)
openapi/v1.json      committed contract
tests/               pytest tests
```
