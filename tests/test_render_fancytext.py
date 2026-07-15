import subprocess
from pathlib import Path

import pytest

from backend.config import get_settings
from backend.render.fancytext import (
    fancy_cache_path,
    fill_template,
    make_fancy_renderer,
    render_fancy_title,
    resolve_template_dir,
)


def test_fill_replaces_every_placeholder_and_escapes():
    html = "<div>__FX_TEXT__</div><span>__FX_TEXT__</span>"
    out = fill_template(html, "南北<粽>大戰")
    assert "__FX_TEXT__" not in out          # 全部換掉（namecard 有兩個）
    assert out.count("南北") == 2
    assert "&lt;粽&gt;" in out                # HTML-escape，避免破壞 DOM


def test_cache_path_is_stable_per_text():
    d = Path("/tmp/fx")
    a = fancy_cache_path(d, "biaoti-01-namecard", "同樣的字")
    b = fancy_cache_path(d, "biaoti-01-namecard", "同樣的字")
    c = fancy_cache_path(d, "biaoti-01-namecard", "不同的字")
    assert a == b and a != c
    assert a.parent == d and a.suffix == ".mov"
    assert a.name.startswith("biaoti-01-namecard-")


def test_resolve_known_template_dir_exists():
    p = resolve_template_dir("biaoti-01-namecard")
    assert p is not None and (p / "index.html").exists()


def test_resolve_unknown_template_returns_none():
    assert resolve_template_dir("fx-does-not-exist") is None


def test_unknown_template_renderer_returns_none_without_browser(monkeypatch):
    """未知模板 → 直接 None，不可呼叫 npx（不開 Chrome）。"""
    def boom(*a, **k):
        raise AssertionError("不該呼叫 subprocess")
    monkeypatch.setattr(subprocess, "run", boom)
    render = make_fancy_renderer(get_settings())
    assert render("fx-nope", "字") is None


def test_cache_hit_skips_render(monkeypatch):
    """快取已有 MOV → 直接回，不呼叫 npx。"""
    settings = get_settings()
    cached = fancy_cache_path(settings.fancy_cache_dir, "biaoti-01-namecard", "快取命中")
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(b"stub")
    try:
        def boom(*a, **k):
            raise AssertionError("快取命中不該 render")
        monkeypatch.setattr(subprocess, "run", boom)
        render = make_fancy_renderer(settings)
        assert render("biaoti-01-namecard", "快取命中") == cached
    finally:
        cached.unlink()


@pytest.mark.hyperframes
def test_real_render_produces_alpha_mov(tmp_path):
    """真跑 HyperFrames：qtrle/argb、90 幀、3s。慢、需 Chrome，預設 deselect。"""
    out = tmp_path / "fx.mov"
    render_fancy_title(resolve_template_dir("biaoti-01-namecard"), "測試花字", out)
    assert out.exists()
    info = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=codec_name,pix_fmt,nb_frames", "-of", "csv=p=0", str(out)],
        capture_output=True, text=True,
    ).stdout.strip()
    assert "qtrle" in info and "argb" in info and "90" in info
