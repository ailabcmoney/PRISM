"""7 支畫面特效。

前端 mock 了 12 支，其中：
  4 支從 Clark 的 rhythm 家族 remap（震屏、推鏡衝擊、閃光、故障雜訊）
  3 支用純 ffmpeg filter 自製（光暈、馬賽克、掃描線）
  5 支需要素材疊加，Clark 和 Anri 都沒有 → 不提供
    （速度線、漏光、粒子、彩帶、閃亮碎片）

Clark 的 rhythm vf 寫死 scale=1920:1080（他的來源是橫式側錄畫面）。
我們的來源是 1080x1920 直式，這裡一律改成 1080:1920。

intensity（前端 40..150）代入 vf template；超出範圍夾住。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

from backend.catalog.models import VfxAsset

CANVAS_W, CANVAS_H = 1080, 1920
INTENSITY_MIN, INTENSITY_MAX = 40.0, 150.0


@dataclass(frozen=True)
class _Vfx:
    id: str
    name: str
    category: str
    needs_overlay: bool  # 含 crop/scale → 不支援 timeline enable=，render 要走 split+overlay
    build: Callable[[float], str]  # k = intensity / 100，已夾在 0.4..1.5


def _shake(k: float) -> str:
    """震屏。改自 Clark 的 rhythm-11-shake-hard。"""
    amp = round(30 * k)
    return (
        f"crop=iw-{amp * 2}:ih-{amp * 2}:"
        f"'{amp}+{amp * 0.6:.1f}*sin(2*PI*t*10)':'{amp}+{amp * 0.6:.1f}*cos(2*PI*t*11)',"
        f"scale={CANVAS_W}:{CANVAS_H}"
    )


def _zoompunch(k: float) -> str:
    """推鏡衝擊。改自 Clark 的 rhythm-26-zoom-punch-center。"""
    z = 0.25 * k
    return f"scale='iw*(1+{z:.3f}*min(t\\,1))':-1:eval=frame,crop={CANVAS_W}:{CANVAS_H}"


def _flash(k: float) -> str:
    """閃光。改自 Clark 的 rhythm-14-flash-pulse。純 eq，支援 timeline。"""
    b = 0.5 * k
    return f"eq=brightness='{b:.3f}*max(0\\,sin(2*PI*t*2))':contrast=1.05"


def _glitch(k: float) -> str:
    """故障雜訊。改自 Clark 的 rhythm-19-jitter-rgb。"""
    amp = round(10 * k)
    noise = round(6 * k)
    return (
        f"crop=iw-{amp * 2}:ih-{amp * 2}:'{amp}+{amp * 0.6:.1f}*sin(2*PI*t*20)':'{amp}',"
        f"scale={CANVAS_W}:{CANVAS_H},noise=alls={noise}:allf=t"
    )


def _bloom(k: float) -> str:
    """光暈。自製：柔化 + 提亮 + 加飽和。"""
    return f"gblur=sigma={1.5 * k:.2f},eq=brightness={0.06 * k:.3f}:saturation={1 + 0.15 * k:.3f}"


def _pixelate(k: float) -> str:
    """馬賽克。自製，pixelize 支援 timeline。"""
    n = max(2, round(16 * k))
    return f"pixelize=w={n}:h={n}"


def _scanline(k: float) -> str:
    """掃描線。自製，geq 逐列調亮度。"""
    depth = 0.25 * k
    return (
        f"geq=lum='lum(X,Y)*(1-{depth:.3f}+{depth:.3f}*sin(Y*PI/2))':"
        f"cb='cb(X,Y)':cr='cr(X,Y)'"
    )


_VFX: dict[str, _Vfx] = {
    v.id: v
    for v in (
        _Vfx("vfx-shake", "震屏", "節奏", True, _shake),
        _Vfx("vfx-zoompunch", "推鏡衝擊", "節奏", True, _zoompunch),
        _Vfx("vfx-flash", "閃光", "光效", False, _flash),
        _Vfx("vfx-bloom", "光暈", "光效", False, _bloom),
        _Vfx("vfx-glitch", "故障雜訊", "數位", True, _glitch),
        _Vfx("vfx-pixelate", "馬賽克", "數位", False, _pixelate),
        _Vfx("vfx-scanline", "掃描線", "數位", False, _scanline),
    )
}


def vfx_vf(effect_id: str, intensity: float) -> str:
    """把 intensity（前端 40..150）代入該特效的 vf template。

    未知 id 直接 KeyError —— 由呼叫端決定怎麼降級（render 時應忽略該 item 並回 warning）。
    """
    vfx = _VFX[effect_id]
    clamped = min(max(intensity, INTENSITY_MIN), INTENSITY_MAX)
    return vfx.build(clamped / 100.0)


@lru_cache
def load_vfx() -> tuple[VfxAsset, ...]:
    return tuple(
        VfxAsset(
            id=v.id,
            name=v.name,
            category=v.category,
            thumbnail_url=f"/api/assets/thumbs/vfx/{v.id}.jpg",
            needs_overlay=v.needs_overlay,
        )
        for v in _VFX.values()
    )
