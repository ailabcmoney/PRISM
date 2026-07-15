"""AI 風格模板目錄 API：前端 LeftPanel 的模板清單（取代 web/src/mock/aiTemplates.ts）。"""
from fastapi import APIRouter
from pydantic import BaseModel

from backend.catalog.ai_templates import load_ai_templates

router = APIRouter(prefix="/api", tags=["ai-templates"])


class AiTemplateOut(BaseModel):
    id: str
    name: str
    tagline: str
    angles: list[str]
    thumb: str  # 模板色調的真實樣張——借用 look_filter 的濾鏡縮圖


@router.get("/ai-templates", response_model=list[AiTemplateOut])
def get_ai_templates() -> list[AiTemplateOut]:
    return [
        AiTemplateOut(
            id=t.id, name=t.name, tagline=t.tagline, angles=t.angles,
            thumb=f"/api/assets/thumbs/filters/{t.look_filter}.jpg",
        )
        for t in load_ai_templates()
    ]
