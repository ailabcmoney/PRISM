"""catalog id → render 需要的 vf 字串 / 素材路徑。

一律「未知 id → None」，由呼叫端忽略該 item 並回 warning（設計 §9），
不讓 KeyError 變成 500。
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from backend.catalog.filters import load_filters
from backend.catalog.stickers import load_stickers
from backend.catalog.vfx import vfx_vf
from backend.config import get_settings


@lru_cache
def _filter_index() -> dict[str, tuple[str, bool]]:
    return {f.id: (f.vf, f.needs_overlay) for f in load_filters()}


def resolve_filter(filter_id: str) -> tuple[str, bool] | None:
    """回 (vf, needs_overlay)；未知回 None。"""
    return _filter_index().get(filter_id)


def resolve_vfx(effect_id: str, intensity: float) -> str | None:
    try:
        return vfx_vf(effect_id, intensity)
    except KeyError:
        return None


@lru_cache
def _sticker_index() -> dict[str, str]:
    # StickerAsset.image_url 形如 "/api/assets/<file>"；轉成 assets_dir 下的實體路徑
    return {s.id: s.image_url for s in load_stickers()}


def resolve_sticker_path(asset_id: str) -> Path | None:
    url = _sticker_index().get(asset_id)
    if url is None:
        return None
    settings = get_settings()
    rel = url.removeprefix("/api/assets/")
    path = settings.assets_dir / rel
    return path if path.exists() else None
