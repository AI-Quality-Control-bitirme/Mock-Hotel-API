# Calling the OTA API from the precheck

AIP-Service reads the agency's data through `OtaData` (`app/tools/ota_data.py`). `HttpOtaData` calls this API at the address the company gave for each tool in the panel. `FixtureOtaData` serves the sample catalog in tests.

## Mapping

| `OtaData` method | Request | Notes |
|---|---|---|
| `list_products()` | `GET /v1/products` | Gives `ProductSummary(product_id, hotel_id, hotel_name, room_name, rate_plan_name)`. The first call of every precheck, so `catalog_version` is read from its `data_version`. |
| `get_product(product_id)` | `GET /v1/products/{product_id}` | |
| `get_availability(product_id, arrival, departure)` | `GET /v1/products/{product_id}/availability?arrival_date=...&departure_date=...` | The API also rejects stays over 30 nights, like `GetAvailabilityArgs`. |
| `get_hotel(hotel_id)` | `GET /v1/hotels/{hotel_id}` | Once for each hotel of the matched products. |
| `get_procedure(call_type)` | `GET /v1/procedures/{call_type}` | |
| `company_name` | – | Comes from the company settings of Admin-Backend. |

`HttpOtaData` drops `data_version` from each body, keeping the version for consistency checks. Only the dated availability response provides prices. Check `all_nights_available` before using `card_total` and `wire_total`. These totals are null on incomplete or closed stays. The console uses the equivalent `/quote` endpoint.

## Errors

All error bodies are `{"detail": ..., "data_version": "v4"}`.

- `404` (unknown product ID, hotel ID or call type): `ToolError(detail)`, e.g. `Unknown product_id: FAM-NRF`.
- `422` (invalid input): `ToolError` too, with the `detail` when it is a text.
- Connection errors, timeouts, `5xx` and a `data_version` that changes during the run stop the evaluation.
