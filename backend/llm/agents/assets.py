"""餵給 Director 的可用素材清單。

只有貼圖與畫面特效 —— 本版不做 BGM（設計 §13）。

特效給 vfx-bloom / vfx-shake / vfx-flash 三支：bloom 對應 Anri prompt 的「不可思議
放 glow」、shake 對應「高能放 shake」，再加 flash（白色閃光）給爆點命中/話題轉折的
瞬間——這是最常用的節奏強調，少了它 AI 幾乎不上特效。catalog 裡另外 4 支（故障雜訊/
馬賽克/掃描線/推鏡衝擊）留給人在剪輯台自己加，AI 不主動用。
"""

from __future__ import annotations

from backend.catalog.stickers import load_stickers

# Anri prompt 的 glow / shake / flash → 我們 catalog 的 id
AI_EFFECTS: dict[str, str] = {
    "vfx-bloom": "畫面提亮光暈（不可思議、奇蹟時刻）",
    "vfx-shake": "畫面震動（高能、爆笑時刻）",
    "vfx-flash": "白色閃光（爆點命中、話題轉折的瞬間，也有轉場感）",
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
