from pathlib import Path

from backend.render.fancytext import fancy_cache_path, fill_template, resolve_template_dir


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
