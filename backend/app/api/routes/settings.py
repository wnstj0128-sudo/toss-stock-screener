from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(tags=["settings"])


@router.get("/settings")
def settings() -> dict[str, object]:
    config = get_settings()
    return {
        "app_env": config.app_env,
        "market_data_provider": config.market_data_provider,
        "order_api_enabled": False,
        "toss_credentials_configured": config.toss_credentials_configured,
    }
