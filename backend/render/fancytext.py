"""花字標題 render + 快取。搬 Clark dcut/fxtext.py，修正 1-indexed 幀、改走 settings。

templateId != null 的標題 → 複製模板填字 → npx hyperframes render → qtrle alpha MOV。
render 慢（每支約 15s）且需 headless Chrome，故懶 render + 內容快取（設計 §5.1）。
失敗（Chrome 掛/逾時/模板不存在）→ 回 None，由呼叫端降級回 ASS Title。

module header 一次備妥全套 import：shutil/subprocess/tempfile/Settings 由下方 render
函式使用。
"""
from __future__ import annotations

import hashlib
import html as html_mod
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from backend.config import Settings, get_settings

FANCY_FPS = 30
HYPERFRAMES_VERSION = "hyperframes@0.7.37"

FancyRenderer = Callable[[str, str], "Path | None"]


def resolve_template_dir(template_id: str) -> Path | None:
    """assets_dir/fx/<id>；不存在回 None（未知 id 不炸）。"""
    d = get_settings().assets_dir / "fx" / template_id
    return d if (d / "index.html").exists() else None


def fill_template(html: str, text: str) -> str:
    """把所有 __FX_TEXT__ 換成 HTML-escape 後的文字（namecard 有兩處：字 + 光暈）。"""
    return html.replace("__FX_TEXT__", html_mod.escape(text))


def fancy_cache_path(cache_dir: Path, template_id: str, text: str) -> Path:
    h = hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]
    return cache_dir / f"{template_id}-{h}.mov"


def render_fancy_title(template_dir: Path, text: str, out_path: Path, *, fps: int = FANCY_FPS) -> Path:
    """複製模板→temp、填字、npx render → png-seq、ffmpeg qtrle → alpha MOV。失敗丟例外。"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        work = Path(td) / "proj"
        shutil.copytree(template_dir, work)
        idx = work / "index.html"
        idx.write_text(fill_template(idx.read_text(encoding="utf-8"), text), encoding="utf-8")
        frames = work / "frames"
        subprocess.run(
            ["npx", "--yes", HYPERFRAMES_VERSION, "render", ".",
             "-q", "draft", "--format", "png-sequence", "-o", str(frames)],
            cwd=str(work), check=True, capture_output=True,
        )
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-framerate", str(fps), "-start_number", "1",
             "-i", str(frames / "frame_%06d.png"), "-c:v", "qtrle", str(out_path.resolve())],
            check=True, capture_output=True,
        )
    return out_path


def make_fancy_renderer(settings: Settings) -> FancyRenderer:
    """(template_id, text) → 快取 MOV 路徑；未命中就 render 並存快取；任何失敗回 None。"""
    def render(template_id: str, text: str) -> Path | None:
        out = fancy_cache_path(settings.fancy_cache_dir, template_id, text)
        if out.exists():
            return out
        template_dir = resolve_template_dir(template_id)
        if template_dir is None:
            return None
        try:
            return render_fancy_title(template_dir, text, out)
        except (subprocess.CalledProcessError, OSError):
            return None

    return render
