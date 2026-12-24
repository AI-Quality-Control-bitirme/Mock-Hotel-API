#!/bin/sh
set -eu
catalog_path="${CATALOG_PATH:-/app/ota_api/data/catalog.json}"
mkdir -p "$(dirname "$catalog_path")"
if [ ! -f "$catalog_path" ]; then
  cp /app/ota_api/data/catalog.json "$catalog_path"
fi
exec python -m ota_api
