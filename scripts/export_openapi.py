"""匯出 OpenAPI 契約（CLI 外殼；實際邏輯在 backend/api/contract.py）。

用法：
    uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
"""

from __future__ import annotations

import sys
from pathlib import Path

from backend.api.contract import export_openapi


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("用法：python scripts/export_openapi.py <輸出路徑>")
    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(export_openapi(), encoding="utf-8")
    print(f"✅ 契約已匯出：{out}")


if __name__ == "__main__":
    main()
