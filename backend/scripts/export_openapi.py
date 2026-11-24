"""Write the API's OpenAPI schema (the machine-readable description of every
endpoint and JSON shape) to frontend/openapi.json.

The frontend turns that file into TypeScript types (npm run gen:api), so the
browser code and the Python models can't silently drift apart.
Needs no keys or database: the app is built with the fake AI provider.

Usage (from backend/, venv active):
    python -m scripts.export_openapi
"""

import json
from pathlib import Path

from app.config import Settings
from app.main import create_app

OUT = Path(__file__).resolve().parents[2] / "frontend" / "openapi.json"


def main() -> int:
    settings = Settings(_env_file=None, llm_provider="fake")  # type: ignore[call-arg]
    schema = create_app(settings).openapi()
    OUT.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
