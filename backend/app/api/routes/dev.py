from fastapi import APIRouter

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.infrastructure.database.seed import seed_database

router = APIRouter(prefix="/dev", tags=["development"])


@router.post("/seed")
def seed() -> dict[str, object]:
    if get_settings().app_env not in {"local", "development", "test"}:
        raise AppError("ENV_NOT_CONFIGURED", "개발 환경에서만 사용할 수 있습니다", 404)
    return {"status": "ok", **seed_database()}
