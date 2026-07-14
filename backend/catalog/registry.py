"""四個素材目錄的統一入口。"""

from __future__ import annotations

from backend.catalog.filters import load_filters
from backend.catalog.models import Catalogs
from backend.catalog.stickers import load_stickers
from backend.catalog.templates import load_templates
from backend.catalog.vfx import load_vfx


def all_catalogs() -> Catalogs:
    return Catalogs(
        text_templates=list(load_templates()),
        filters=list(load_filters()),
        stickers=list(load_stickers()),
        vfx=list(load_vfx()),
    )
