"""餵給 Director 的可用素材清單。

只有貼圖與畫面特效 —— 本版不做 BGM（設計 §13）。

特效只給 vfx-bloom / vfx-shake 兩支：Anri 的 prompt 規則寫的是「不可思議時刻放
glow、高能時刻放 shake」，這兩支正好對應。catalog 裡另外 5 支（閃光/故障雜訊/
馬賽克/掃描線/推鏡衝擊）留給人在剪輯台自己加，AI 不主動用。
"""

from __future__ import annotations

from backend.catalog.stickers import load_stickers

# Anri prompt 的 glow / shake → 我們 catalog 的 id
AI_EFFECTS: dict[str, str] = {
    "vfx-bloom": "畫面提亮光暈（不可思議、奇蹟時刻）",
    "vfx-shake": "畫面震動（高能、爆笑時刻）",
}


def asset_menu() -> str:
    """格式化成 prompt 用的素材清單。"""
    lines: list[str] = []
    for s in load_stickers():
        lines.append(f"- {s.id}（貼圖，{s.category}）：{s.name}")
    for eid, desc in AI_EFFECTS.items():
        lines.append(f"- {eid}（特效）：{desc}")
    return "\n".join(lines)


def asset_ids() -> set[str]:
    """白名單：Director 只能從這裡選 id，其餘一律被 validate 丟掉。"""
    return {s.id for s in load_stickers()} | set(AI_EFFECTS)
