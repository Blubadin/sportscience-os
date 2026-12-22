"""Export FastAPI OpenAPI schema into packages/contracts/openapi.json."""

import json
import sys
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = API_ROOT.parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.main import app  # noqa: E402


def main() -> None:
    out_dir = REPO_ROOT / "packages" / "contracts"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "openapi.json"
    schema = app.openapi()
    out_file.write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Exported OpenAPI schema to {out_file}")


if __name__ == "__main__":
    main()
