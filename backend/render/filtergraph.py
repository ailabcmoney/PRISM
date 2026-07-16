"""Pass 2：把多軌 Clip 組成單一 filter_complex。純函式。

疊加順序（設計 §5.2，tracks[0] 是最上層 → 由下而上）：
    畫布 → filter 軌 → vfx 軌 → sticker 軌 → 字幕(ASS) → 音訊 loudnorm

時間閘的統一手法：任何「有起訖的 in-place 效果」（vfx、或非全片的濾鏡塊）都用
    [cur]split[keep][fx];[fx]<vf>[fxed];[keep][fxed]overlay=enable='between(t,s,e)'[out]
—— 由 overlay 的 enable 做閘，跟濾鏡本身支不支援 timeline 無關（連 crop/scale 都能閘）。
全片濾鏡則直接鏈進 chain（不需要閘、也省一次 split 的計算）。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from backend.domain.clip import Clip, FilterItem, StickerItem, TextItem, VfxItem
from backend.render.assets import resolve_filter, resolve_vfx

CANVAS_W, CANVAS_H = 1080, 1920


@dataclass(frozen=True)
class StickerInput:
    item: StickerItem
    path: Path


@dataclass(frozen=True)
class FancyTitleInput:
    item: TextItem
    path: Path


def _track(clip: Clip, kind: str):
    """同 kind 的所有軌串接（照 tracks 順序）。多條 filter 軌 = 濾鏡依序疊加。"""
    return [item for t in clip.tracks if t.kind == kind for item in t.items]


def _covers_full_clip(item, total: float) -> bool:
    return item.start <= 0.05 and item.end >= total - 0.05


def build_style_filtergraph(
    clip: Clip,
    canvas_wh: tuple[int, int],
    ass_path: Path | None,
    sticker_inputs: list[StickerInput],
    fancy_inputs: list[FancyTitleInput],
    fonts_dir: Path,
) -> tuple[str, str, str, list[str]]:
    total = clip.program_duration()
    warnings: list[str] = []
    fc: list[str] = []
    n = 0

    def nxt() -> str:
        nonlocal n
        n += 1
        return f"v{n}"

    # ── 1. 畫布 ────────────────────────────────────────────
    sw, sh = canvas_wh
    cur = "0:v"
    if (sw, sh) == (CANVAS_W, CANVAS_H):
        lbl = nxt()
        fc.append(f"[{cur}]setsar=1[{lbl}]")  # 直式來源直接 pass through
        cur = lbl
    else:
        # fit + 模糊補邊（搬 Anri）；非直式來源才走這條
        fit = min(CANVAS_W / sw, CANVAS_H / sh)
        fw, fh = round(sw * fit), round(sh * fit)
        fx0, fy0 = (CANVAS_W - fw) // 2, (CANVAS_H - fh) // 2
        lbl = nxt()
        fc.append(
            f"[{cur}]split=2[bga][fga];"
            f"[bga]scale={CANVAS_W}:{CANVAS_H}:force_original_aspect_ratio=increase,"
            f"crop={CANVAS_W}:{CANVAS_H},gblur=sigma=18[bgb];"
            f"[fga]scale={fw}:{fh}[fgs];"
            f"[bgb][fgs]overlay={fx0}:{fy0},setsar=1[{lbl}]"
        )
        cur = lbl

    def gate(vf: str, start: float, end: float) -> None:
        """時間閘：split → 套 vf → overlay(enable)。"""
        nonlocal cur
        keep, fx, fxed, out = nxt(), nxt(), nxt(), nxt()
        fc.append(
            f"[{cur}]split[{keep}][{fx}];[{fx}]{vf}[{fxed}];"
            f"[{keep}][{fxed}]overlay=enable='between(t,{start},{end})'[{out}]"
        )
        cur = out

    # ── 2. filter 軌 ───────────────────────────────────────
    for item in _track(clip, "filter"):
        assert isinstance(item, FilterItem)
        resolved = resolve_filter(item.filter_id)
        if resolved is None:
            warnings.append(f"未知濾鏡 {item.filter_id}，已略過")
            continue
        vf, _needs_overlay = resolved
        if _covers_full_clip(item, total):
            lbl = nxt()
            fc.append(f"[{cur}]{vf}[{lbl}]")
            cur = lbl
        else:
            gate(vf, item.start, item.end)

    # ── 3. vfx 軌 ──────────────────────────────────────────
    for item in _track(clip, "vfx"):
        assert isinstance(item, VfxItem)
        vf = resolve_vfx(item.effect_id, item.intensity)
        if vf is None:
            warnings.append(f"未知特效 {item.effect_id}，已略過")
            continue
        gate(vf, item.start, item.end)

    # ── 4. sticker 軌（額外輸入 1..N）──────────────────────
    for idx, si in enumerate(sticker_inputs, start=1):
        item = si.item
        st_lbl, out = nxt(), nxt()
        # Match the editor preview's sticker box (PreviewStage: 170px design-space width at
        # scale 100) rather than the PNG's native size — Twemoji is 72px, which would render
        # at ~42% of the previewed size otherwise. Canvas and design space are both 1080 wide.
        w = max(1, round(170 * item.scale / 100))
        # x/y 是 0..100% 的中心點；overlay 錨點換算成左上角
        xexpr = f"{CANVAS_W}*{item.x / 100:.4f}-w/2"
        yexpr = f"{CANVAS_H}*{item.y / 100:.4f}-h/2"
        fc.append(
            f"[{idx}:v]scale={w}:-1[{st_lbl}];"
            f"[{cur}][{st_lbl}]overlay=x={xexpr}:y={yexpr}:eof_action=repeat"
            f":enable='between(t,{item.start},{item.end})'[{out}]"
        )
        cur = out

    # ── 5. 字幕（ASS burn）─────────────────────────────────
    if ass_path is not None:
        lbl = nxt()
        ass = str(ass_path).replace("\\", "/").replace(":", "\\:")
        fonts = str(fonts_dir).replace("\\", "/").replace(":", "\\:")
        fc.append(f"[{cur}]subtitles=filename='{ass}':fontsdir='{fonts}'[{lbl}]")
        cur = lbl

    # ── 5.5 花字標題（額外輸入，接在 sticker 之後；疊在字幕之上）──────────
    for idx, fi in enumerate(fancy_inputs, start=1 + len(sticker_inputs)):
        item = fi.item
        fx_lbl, out = nxt(), nxt()
        w = round(CANVAS_W * item.style.scale / 100)  # 1920×1080 花字縮到直式寬度
        xexpr = f"{CANVAS_W}*{item.x / 100:.4f}-w/2"
        yexpr = f"{CANVAS_H}*{item.y / 100:.4f}-h/2"
        fc.append(
            f"[{idx}:v]scale={w}:-1,setpts=PTS+{item.start}/TB[{fx_lbl}];"
            f"[{cur}][{fx_lbl}]overlay=x={xexpr}:y={yexpr}:eof_action=pass"
            f":enable='between(t,{item.start},{item.end})'[{out}]"
        )
        cur = out

    # ── 6. 音訊 loudnorm（不做 BGM）────────────────────────
    fc.append("[0:a]loudnorm=I=-16:TP=-1.5:LRA=11[aout]")

    return ";".join(fc), cur, "aout", warnings
