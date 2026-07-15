"""切角：LLM 提案的「這場最值得剪的看法」。style 給選段調性與審核分流，template_id 給包裝。"""
from __future__ import annotations

import uuid

from pydantic import BaseModel

from backend.catalog.ai_templates import load_ai_templates

STYLES = ("funny", "touching", "music", "theme", "hype")
NAME_MAX = 20
BRIEF_MAX = 80
TRANSCRIPT_CHARS = 8000

STYLE_DEFAULT_TEMPLATE = {
    "funny": "meme-boom",
    "touching": "warm-essay",
    "music": "music-ktv",
    "theme": "knowledge-editorial",
    "hype": "highlight-burn",
}


class Angle(BaseModel):
    id: str
    name: str
    brief: str
    style: str
    template_id: str


def _new_id() -> str:
    return f"angle-{uuid.uuid4().hex[:6]}"


def preset_angles() -> list[Angle]:
    """LLM 掛掉時的固定三角（名場面/玩梗/圈粉）。函式而非常數：每次呼叫產新 id。"""
    return [
        Angle(id=_new_id(), name="名場面", style="hype", template_id="highlight-burn",
              brief="挑整場情緒最高、聊天室最炸的完整事件，呈現這場的高光時刻"),
        Angle(id=_new_id(), name="玩梗", style="funny", template_id="meme-boom",
              brief="挑好笑、能做成梗的段落：口誤、吐槽、誇張反應，節奏要快"),
        Angle(id=_new_id(), name="圈粉", style="touching", template_id="creator-brand",
              brief="挑展現主播魅力與真誠的段落：暖心互動、金句、才藝，讓陌生人想追蹤"),
    ]


def parse_angles(result: dict, exclude: set[str] | None = None) -> list[Angle]:
    """LLM 回應 → 驗證/收斂/補齊，恆回 1~3 個合法 Angle（垃圾輸入 → 純預設）。"""
    exclude = exclude or set()
    template_ids = {t.id for t in load_ai_templates()}
    out: list[Angle] = []
    items = result.get("angles")
    for item in items if isinstance(items, list) else []:
        if len(out) >= 3 or not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()[:NAME_MAX]
        brief = str(item.get("brief", "")).strip()[:BRIEF_MAX]
        style = str(item.get("style", "")).strip()
        template_id = str(item.get("template_id", "")).strip()
        if not name or not brief or name in exclude:
            continue
        if style not in STYLES:
            style = "theme"
        if template_id not in template_ids:
            template_id = STYLE_DEFAULT_TEMPLATE[style]
        out.append(Angle(id=_new_id(), name=name, brief=brief, style=style, template_id=template_id))
    for p in preset_angles():  # 不足 3 → 用預設補（跳過 exclude 與同名）
        if len(out) >= 3:
            break
        if p.name in exclude or any(a.name == p.name for a in out):
            continue
        out.append(p)
    return out


def clamp_transcript(text: str) -> str:
    """全稿超過上限 → 取頭尾各半（AngleScout 與 plan_angle 共用的長稿策略）。"""
    if len(text) <= TRANSCRIPT_CHARS:
        return text
    half = TRANSCRIPT_CHARS // 2
    return f"{text[:half]}\n…（中略）…\n{text[-half:]}"
