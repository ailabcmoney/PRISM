"""OpenAPI 契約的匯出。

CONTRIBUTING.md 要求 contract-first：改了 API schema 或 route 之後，必須重新
匯出契約並提交。輸出必須是 deterministic 的（排序 + 固定縮排），否則契約測試
每次都會 diff。

放在 backend/ 而不是 scripts/：契約是 API 的一部分，而且測試要 import 得到它
（scripts/ 不是安裝的套件）。scripts/export_openapi.py 只是 CLI 外殼。
"""

from __future__ import annotations

import json

from backend.api.app import create_app


def export_openapi() -> str:
    schema = create_app().openapi()
    return json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
