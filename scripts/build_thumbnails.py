"""產生素材縮圖。

  濾鏡（58）：從來源影片抽一幀當樣本，套上該濾鏡的 vf → JPG
  特效（7）  ：同上，intensity=100
  花字（100）：npx hyperframes 把 HTML 模板烤成 GIF（慢，一次性）
  貼圖（12） ：不用產，OpenMoji 的 PNG 本身就是縮圖

用法：
    uv run python scripts/build_thumbnails.py --sample <某支影片.mp4>
    uv run python scripts/build_thumbnails.py --sample ... --skip-templates
    uv run python scripts/build_thumbnails.py --sample ... --only-templates
"""

from __future__ import annotations

import argparse
import html
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from backend.catalog.filters import load_filters
from backend.catalog.templates import load_templates
from backend.catalog.vfx import load_vfx, vfx_vf
from backend.config import get_settings

THUMB_W = 240  # 直式 240x427


def _extract_sample_clip(video: Path, out: Path, at: float = 600.0, dur: float = 0.5) -> None:
    """抽一小段影片當底圖來源。

    刻意不用單張 JPG，有兩個理由：
    1. 原尺寸（1080x1920）要保留 —— 濾鏡的 vf 裡有 crop=1080:1920 這種寫死畫布
       尺寸的表達式，在縮小過的樣本上會超界。
    2. temporal filter（tblend / tmix / lagfun）需要前後幀才有輸出。餵單張圖給
       tblend，它會輸出 0 幀 —— 而且 ffmpeg 仍回傳 0，看起來像成功。
    """
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", str(at), "-i", str(video),
         "-t", str(dur), "-an", "-c:v", "libx264", "-preset", "ultrafast", str(out)],
        check=True,
    )


def _apply_vf(sample: Path, vf: str, out: Path) -> bool:
    """在原尺寸上套 vf，最後才縮成縮圖。

    -update 1 讓每一幀都覆寫同一個輸出檔，跑完後留下的是「最後一幀」——
    這樣 temporal filter 有暖機的時間，鬼影/拖影才看得出效果。
    """
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(sample),
         "-vf", f"{vf},scale={THUMB_W}:-2",
         "-update", "1", "-q:v", "3", str(out)],
        capture_output=True,
    )
    # ffmpeg 對 0 幀輸出仍回傳 0，所以必須自己檢查檔案真的產生了
    return r.returncode == 0 and out.exists()


def _render_template_gif(template_dir: Path, text: str, out: Path) -> bool:
    """用 hyperframes 把 HTML 模板烤成 GIF 縮圖。

    做法照抄 Clark 的 dcut/fxtext.py:44-58：模板目錄複製到暫存區 → 把 index.html
    裡的 __FX_TEXT__ 佔位符換成實際文字 → npx hyperframes render 出 png sequence
    → ffmpeg 合成。

    兩個地方刻意不照抄：
    1. Clark 用 shell=True 配 list args。那是 Windows-ism —— POSIX 上 shell=True
       只會執行 list[0]（npx）並丟掉其餘參數，在 macOS 上根本跑不起來。這裡不用 shell。
    2. 他輸出 qtrle MOV（成品要 alpha），我們要的是縮圖，直接出 GIF。
    """
    if not template_dir.exists():
        return False

    with tempfile.TemporaryDirectory() as td:
        work = Path(td) / "tpl"
        shutil.copytree(template_dir, work)

        idx = work / "index.html"
        idx.write_text(
            idx.read_text(encoding="utf-8").replace("__FX_TEXT__", html.escape(text)),
            encoding="utf-8",
        )

        frames = work / "frames"
        r = subprocess.run(
            ["npx", "hyperframes", "render", ".", "-q", "draft",
             "--format", "png-sequence", "-o", str(frames)],
            cwd=work, capture_output=True,
        )
        if r.returncode != 0 or not any(frames.glob("*.png")):
            return False

        out.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-framerate", "30",
             "-i", str(frames / "frame_%06d.png"),
             "-filter_complex",
             f"scale={THUMB_W}:-2:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse",
             "-loop", "0", str(out)],
            capture_output=True,
        )
        return r.returncode == 0 and out.exists()


def _build_filter_and_vfx_thumbs(sample: Path, thumbs: Path) -> None:
    ok = fail = 0
    for f in load_filters():
        # 縮圖是靜態單幀，時間類的表達式（含 t）在單幀上退化成 t=0，可接受
        if _apply_vf(sample, f.vf, thumbs / "filters" / f"{f.id}.jpg"):
            ok += 1
        else:
            fail += 1
            print(f"  ⚠️  濾鏡縮圖失敗：{f.id}  vf={f.vf[:60]}")
    print(f"✅ 濾鏡縮圖：{ok} 成功 / {fail} 失敗")

    ok = fail = 0
    for v in load_vfx():
        if _apply_vf(sample, vfx_vf(v.id, 100.0), thumbs / "vfx" / f"{v.id}.jpg"):
            ok += 1
        else:
            fail += 1
            print(f"  ⚠️  特效縮圖失敗：{v.id}")
    print(f"✅ 特效縮圖：{ok} 成功 / {fail} 失敗")


def _build_template_thumbs(thumbs: Path, fx_dir: Path) -> None:
    out_dir = thumbs / "templates"
    templates = load_templates()
    ok = fail = skip = 0
    for i, t in enumerate(templates, 1):
        dst = out_dir / f"{t.id}.gif"
        if dst.exists():
            skip += 1
            continue
        print(f"  [{i}/{len(templates)}] {t.id}", flush=True)
        if _render_template_gif(fx_dir / t.id, t.name, dst):
            ok += 1
        else:
            fail += 1
            print(f"  ⚠️  {t.id} 失敗")
    print(f"✅ 花字模板縮圖：{ok} 成功 / {fail} 失敗 / {skip} 已存在 → {out_dir}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=Path, help="拿來當縮圖底圖的來源影片")
    ap.add_argument("--skip-templates", action="store_true", help="跳過花字模板（很慢）")
    ap.add_argument("--only-templates", action="store_true", help="只做花字模板")
    args = ap.parse_args()

    settings = get_settings()
    thumbs = settings.thumbs_dir

    if not args.only_templates:
        if not args.sample or not args.sample.exists():
            sys.exit(f"❌ 需要 --sample <影片>（找不到：{args.sample}）")
        sample = thumbs / "_sample.mp4"
        _extract_sample_clip(args.sample, sample)
        print(f"✅ 樣本片段：{sample}")
        _build_filter_and_vfx_thumbs(sample, thumbs)

    if args.skip_templates:
        print("⏭  跳過花字模板縮圖")
        return

    _build_template_thumbs(thumbs, settings.fx_templates_dir)


if __name__ == "__main__":
    main()
