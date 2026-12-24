# Mock OTA API

An editable SQLite catalog and read-only v1 REST API with the data of a fictional online travel agency (OTA), "Mock OTA" (SoW §6.2 E4, UC06, UC07). The agency sells rooms of several hotels: Adempira İstanbul, Kaz Dağları and Hattuşa Termal. The AI Evaluation Service checks what the agency's representative said against this data. It is not connected to a real agency or hotel and never creates or changes bookings (SoW §6.3).

The service is the Mock OTA API. Callers are customers of an agency, so the data is organised by agency and hotel.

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

- `GET http://127.0.0.1:8003/health` → `200 {"status": "ok", "service": "mock-ota-api", "version": "0.2.0", "data_version": "v4"}`
- Interactive API docs: `http://127.0.0.1:8003/docs`
- Console: `http://127.0.0.1:8003/` ürün ekleme, fiyat takvimi, teklif hesaplama ve ses kaydı yükleme

## Container

```bash
docker build -t mock-ota-api .
docker run --rm -p 127.0.0.1:8003:8003 -v mock_ota_data:/data mock-ota-api
```

The image has a `HEALTHCHECK` on `/health`.

## Endpoints (v1)

The contract is committed in [`openapi/v1.json`](openapi/v1.json). There are only `GET` endpoints.

| Operation | Request | Returns |
|---|---|---|
| `list_products` | `GET /v1/products` | `{"data_version": "v4", "products": [...]}`: every product with `product_id`, `name`, `hotel_id`, `hotel_name`, `room_type`, `room_name`, `rate_plan` and `rate_plan_name`, in seed order. The precheck uses it to map what was discussed to product IDs (SCRUM-90). An empty catalog returns an empty list. |
| `get_product` | `GET /v1/products/{product_id}` | Hotel and region, room type, rate plan, payment rules, breakfast, cancellation and modification terms. |
| `get_availability` | `GET /v1/products/{product_id}/availability?arrival_date=YYYY-MM-DD&departure_date=YYYY-MM-DD` | One entry per night from arrival (inclusive) to departure (exclusive): weekday, weekend flag, price, availability; plus the total for one room. Missing or closed nights make the entire quote unavailable with null totals.
| `calculate_price` | `GET /v1/products/{product_id}/quote?arrival_date=YYYY-MM-DD&departure_date=YYYY-MM-DD` | Same calculation as `get_availability`. | |
| `get_hotel` | `GET /v1/hotels/{hotel_id}` | Hotel name, region and `facilities` (SCRUM-97). A facility that is not listed is unknown, not absent; the list is empty when the agency has no data. The hotel IDs come with the products. |
| `get_procedure` | `GET /v1/procedures/{call_type}` | Mandatory steps for `enquiry`, `booking`, `date_change`, `cancellation` or `complaint`. |

Each catalog write changes `data_version`. The AIP precheck uses `get_availability` with the stay dates and ID. Totals are for one room in TRY. For per-person rates send the adult count and repeat child_ages for each child (e.g. `&adults=2&child_ages=4&child_ages=9`). Check restrictions and confirmation_required before offering a room. The calculator sums all nights except checkout and applies the wire discount once, rounding to kuruş. The minimum remaining inventory across nights limits the stay. See [integration notes](docs/ota-api-for-precheck.md).

## SQLite and the console

The first start imports the seed or existing Docker JSON into SQLite. The JSON stays intact and subsequent starts use the database. Legacy aliases IST-NYE, KAZ-SUP and ANK-HB resolve to 1001, 1002 and 1003. Migration retains prices for explicitly dated inventory and removes conflicting precomputed totals. Unconfigured nights stay closed.

Use **Oteller → Oteli düzenle → Oda ekle** to add rooms within a hotel. **+ Pansiyon** adds a board plan with its own inventory and pricing to a room. Room name, view and capacity are shared across plans. SQLite assigns the next numeric ID inside a write transaction. The public API represents IDs as strings. Enter nightly prices and inventory in **Fiyat girişi**. The date range editor includes both selected nights. Set inventory to zero to close sales. Product settings determine the wire discount and installment options. The console is a local mock with unauthenticated catalog writes. Keep it on loopback. Call upload uses Admin authentication.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `HOST` | `127.0.0.1` | Address to listen on. The container sets `0.0.0.0`. |
| `PORT` | `8003` | Port to listen on (1–65535). |
| `LOG_LEVEL` | `info` | `critical`, `error`, `warning`, `info` or `debug`. |
| `CATALOG_PATH` | `ota_api/data/catalog.json` | Initial seed file. |
| `DATABASE_PATH` | `data/ota.sqlite3` | SQLite file. Docker uses `/data/ota.sqlite3`. |

## Test

```bash
pytest
```

The tests cover every endpoint and its errors, that the listed product IDs are exactly the seeded three, the data version in every response, that v1 is read-only, and that `openapi/v1.json` matches the code. After changing an endpoint or a response model, regenerate the contract and commit it:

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
  catalog.py         catalog snapshots
  database.py        SQLite storage
  pricing.py         nightly quote calculations
  schemas.py         response models (the OpenAPI contract)
  main.py            FastAPI application factory and error format
  export_openapi.py  writes openapi/v1.json
  api/health.py      GET /health
  api/v1.py          GET /v1/... endpoints
  data/catalog.json  seed data (v4)
openapi/v1.json      committed contract
tests/               pytest tests
```

## Çağrı kayıtları ve test kataloğu

[Kayıtlar](http://localhost:8003/#recordings) sayfası şirket yöneticisi ve İK hesaplarıyla açılır. Liste ve ses dosyaları, şirket erişimini kontrol eden Admin Backend üzerinden gelir. Her kayıt için puan kartına veya çağrı durumuna geçilebilir. Yerel WAV kopyalarını `recordings/` altında tutun. Bu klasör Git ve Docker derlemelerine dahil edilmez.

Altı örnek görüşmede kullanılan anonim katalog [six-calls-catalog.json](docs/six-calls-catalog.json) dosyasındadır. Yeni bir yerel test veritabanı oluşturmak için depo kökünde aşağıdaki komutu çalıştırın. Var olan SQLite dosyaları otomatik olarak yeniden doldurulmaz.

```sh
CATALOG_PATH=docs/six-calls-catalog.json DATABASE_PATH=data/six-calls.sqlite3 PORT=8004 python -m ota_api
```
