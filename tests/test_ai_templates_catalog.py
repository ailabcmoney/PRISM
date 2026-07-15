"""dcut 模板目錄 loader：30 支全載、id 對照 filter/fx 目錄驗證與降級。"""
import json

import pytest

from backend.catalog.ai_templates import get_ai_template, load_ai_templates
from backend.catalog.filters import load_filters
from backend.catalog.templates import load_templates
from backend.config import get_settings


@pytest.fixture(autouse=True)
def _fresh_caches():
    """這組測試會動 PRISM_ASSETS_DIR，前後都把 settings/catalog 快取清乾淨。"""

    def clear():
        get_settings.cache_clear()
        for fn in (load_filters, load_templates, load_ai_templates):
            if hasattr(fn, "cache_clear"):
                fn.cache_clear()

    clear()
    yield
    clear()


def test_loads_all_30_templates():
    templates = load_ai_templates()
    assert len(templates) == 30
    ids = {t.id for t in templates}
    assert "reel-clean-lux" in ids and "highlight-burn" in ids


def test_every_id_resolves_against_catalogs():
    filter_ids = {f.id for f in load_filters()}
    fx_ids = {t.id for t in load_templates()}
    for t in load_ai_templates():
        assert t.look_filter in filter_ids, t.id
        assert t.look_rhythm is None or t.look_rhythm in filter_ids, t.id
        assert t.caption.fx_id in fx_ids, t.id


def test_copy_tone_extracted():
    for t in load_ai_templates():
        assert t.copy_tone.strip()
        assert "【" not in t.copy_tone  # 只取【文案語氣】段落內文，不含下一個標記


def test_get_ai_template():
    assert get_ai_template("meme-boom") is not None
    assert get_ai_template("nope") is None


def test_degrades_unknown_ids(tmp_path, monkeypatch):
    """濾鏡缺→filter_alt；節奏全缺→None；fx_id 缺→家族第一支。"""
    real_assets = get_settings().assets_dir
    (tmp_path / "filter_catalog.json").write_text(
        (real_assets / "filter_catalog.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "fx_catalog.json").write_text(
        (real_assets / "fx_catalog.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "template_catalog.json").write_text(
        json.dumps(
            {
                "version": 1,
                "note": "",
                "templates": [
                    {
                        "id": "t1",
                        "name": "測試",
                        "tagline": "tag",
                        "angles": ["高光"],
                        "look": {
                            "filter": "color-99-nope",
                            "filter_alt": ["color-01-vivid"],
                            "rhythm": ["rhythm-24-speed-ramp"],
                            "face": "face-01-bighead",
                        },
                        "caption": {
                            "fx_family": "jinju",
                            "fx_id": "jinju-99-nope",
                            "font": "X",
                            "size": "M",
                            "fill": "#FFFFFF",
                            "stroke": "#000000",
                            "position": "lower-center",
                            "case": "as-is",
                        },
                        "bgm_mood": "",
                        "pacing": "慢",
                        "prompt": "【文案語氣】溫柔。",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("PRISM_ASSETS_DIR", str(tmp_path))
    monkeypatch.setenv("PRISM_TEMPLATE_CATALOG_PATH", str(tmp_path / "template_catalog.json"))
    get_settings.cache_clear()
    load_ai_templates.cache_clear()

    t = load_ai_templates()[0]
    assert t.look_filter == "color-01-vivid"  # filter_alt 降級
    assert t.look_rhythm is None  # rhythm-24 不在目錄（時間軸操作）
    assert t.caption.fx_id == "jinju-01-fade"  # 家族第一支
    assert t.copy_tone == "溫柔。"
