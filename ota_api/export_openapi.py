"""Write the committed contract: `python -m ota_api.export_openapi` (run from the repository root)."""

import json
from pathlib import Path
from typing import Any

from ota_api.main import create_app

OPENAPI_FILE = Path(__file__).parent.parent / "openapi" / "v1.json"


def _refs(node: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            found.add(ref.rsplit("/", 1)[-1])
        for value in node.values():
            found.update(_refs(value))
    elif isinstance(node, list):
        for item in node:
            found.update(_refs(item))
    return found


def render() -> str:
    spec = create_app().openapi()
    spec["paths"] = {
        path: operations
        for path, operations in spec["paths"].items()
        if path == "/health" or path.startswith("/v1/")
    }
    schemas = spec.get("components", {}).get("schemas", {})
    needed = _refs(spec["paths"])
    pending = list(needed)
    while pending:
        name = pending.pop()
        for child in _refs(schemas.get(name, {})):
            if child not in needed:
                needed.add(child)
                pending.append(child)
    if schemas:
        spec["components"]["schemas"] = {name: schemas[name] for name in schemas if name in needed}
    return json.dumps(spec, ensure_ascii=False, indent=2) + "\n"


def main() -> None:
    OPENAPI_FILE.write_text(render(), encoding="utf-8", newline="\n")
    print(f"Wrote {OPENAPI_FILE}")


if __name__ == "__main__":
    main()
