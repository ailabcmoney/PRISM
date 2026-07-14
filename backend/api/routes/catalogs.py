from fastapi import APIRouter

from backend.catalog.models import Catalogs
from backend.catalog.registry import all_catalogs

router = APIRouter(prefix="/api", tags=["catalogs"])


@router.get("/catalogs", response_model=Catalogs, response_model_by_alias=True)
def get_catalogs() -> Catalogs:
    """剪輯台的四個素材目錄。前端用它取代 web/src/mock/assets.ts。"""
    return all_catalogs()
