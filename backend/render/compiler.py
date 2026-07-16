"""Clip + 來源影片 → 9:16 mp4。

Pass 1（切拼）→ 建 ASS → 解析貼圖輸入 → Pass 2（風格化）。
Pass 2 失敗即以 Pass 1 的 master 作為成品輸出並記 warning —— demo 永遠有片可播（設計 §9）。
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from backend.catalog.templates import load_templates
from backend.config import get_settings
from backend.domain.clip import Clip, StickerItem, TextItem
from backend.render.assets import resolve_sticker_path
from backend.render.concat import V_ARGS, cut_and_concat
from backend.render.fancytext import FancyRenderer, make_fancy_renderer
from backend.render.filtergraph import FancyTitleInput, StickerInput, build_style_filtergraph
from backend.render.models import RenderResult
from backend.render.probe import probe_dimensions
from backend.render.proc import nice_cmd
from backend.render.subtitles_ass import build_ass_text


def _text_items(clip: Clip):
    """所有文字軌的 items（字幕 tr-caption + 標題 tr-headline + 花字 tr-fancy）。
    多軌結構下不能只回第一條 text 軌，否則標題與花字（在後面的軌）永遠不 render。"""
    items = []
    for t in clip.tracks:
        if t.kind == "text":
            items.extend(t.items)
    return items


def _recolor_from_template(item: TextItem, templates: dict) -> TextItem:
    """花字退回 ASS Title 時，把模板的真實配色（字色/描邊）套到純文字上。

    套花字模板只設 style.template_id，沒動 style.color —— 紅/黃等顏色來自模板本身
    （前端預覽也是讀模板色）。fx render 這台機器跑不了（image 只有 ffmpeg，沒有
    node/chrome），一律降級成 ASS Title；若不補配色就會渲成預設白字。找不到模板就原樣回。
    """
    tpl = templates.get(item.style.template_id)
    if tpl is None:
        return item
    style = item.style.model_copy(
        update={"color": tpl.font_color, "stroke_color": tpl.stroke_color, "stroke_width": tpl.stroke_width}
    )
    return item.model_copy(update={"style": style})


def _sticker_inputs(clip: Clip, warnings: list[str]) -> list[StickerInput]:
    out: list[StickerInput] = []
    for t in clip.tracks:
        if t.kind != "sticker":
            continue
        for item in t.items:
            assert isinstance(item, StickerItem)
            path = resolve_sticker_path(item.asset_id)
            if path is None:
                warnings.append(f"未知貼圖 {item.asset_id}，已略過")
                continue
            out.append(StickerInput(item=item, path=path))
    return out


def compile_clip(
    clip: Clip, source_video: Path, out_path: Path, workdir: Path,
    *, fancy_renderer: FancyRenderer | None = None,
) -> RenderResult:
    workdir.mkdir(parents=True, exist_ok=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    settings = get_settings()
    fancy_renderer = fancy_renderer or make_fancy_renderer(settings)
    warnings: list[str] = []

    # Pass 1：切拼
    master, concat_warns = cut_and_concat(str(source_video), clip.segments, workdir)
    warnings += concat_warns

    # 文字軌分流：templateId=null → ASS 字幕；templateId!=null → 花字 overlay（失敗退 ASS）
    templates = {t.id: t for t in load_templates()}
    ass_items, fancy_inputs = [], []
    for it in _text_items(clip):
        if it.style.template_id is None:
            ass_items.append(it)
            continue
        mov = fancy_renderer(it.style.template_id, it.text)
        if mov is None:
            ass_items.append(_recolor_from_template(it, templates))
            warnings.append(f"花字模板 {it.style.template_id} render 失敗，已改用純文字標題（套用模板配色）")
        else:
            fancy_inputs.append(FancyTitleInput(item=it, path=mov))
            if it.spans:
                warnings.append("花字模板整段套用，重點字換色（spans）在此路徑失效")

    # ASS 字幕（只含純文字字幕 + 降級的標題）
    ass_path, ass_warns = build_ass_text(ass_items, workdir / "subs.ass")
    warnings += ass_warns

    # 貼圖輸入
    stickers = _sticker_inputs(clip, warnings)

    # Pass 2：風格化
    canvas = probe_dimensions(master)
    fonts_dir = settings.assets_dir / "fonts"
    fc, vlabel, alabel, fc_warns = build_style_filtergraph(
        clip, canvas, ass_path, stickers, fancy_inputs, fonts_dir
    )
    warnings += fc_warns

    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(master)]
    for si in stickers:
        cmd += ["-i", str(si.path)]
    for fi in fancy_inputs:
        cmd += ["-i", str(fi.path)]
    cmd += ["-filter_complex", fc, "-map", f"[{vlabel}]", "-map", f"[{alabel}]",
            *V_ARGS, "-movflags", "+faststart", str(out_path)]

    try:
        subprocess.run(nice_cmd(cmd), check=True, capture_output=True)
    except subprocess.CalledProcessError as exc:
        # Pass 2 失敗 → 退回 Pass 1 的 master（demo 永遠有片可播，設計 §9）
        stderr = exc.stderr.decode("utf-8", "replace")[-500:] if exc.stderr else ""
        warnings.append(f"風格化（Pass 2）失敗，已輸出未風格化的成品。ffmpeg: {stderr}")
        shutil.copy(master, out_path)

    return RenderResult(output_path=out_path, warnings=warnings)
