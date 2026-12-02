from fastapi import APIRouter

from app.api.routes import (
    dev,
    health,
    instruments,
    lab,
    mobile_compat,
    saved_screeners,
    screener,
    settings,
    stocks,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(instruments.router)
api_router.include_router(stocks.router)
api_router.include_router(screener.router)
api_router.include_router(saved_screeners.router)
api_router.include_router(settings.router)
api_router.include_router(dev.router)
api_router.include_router(lab.router)
api_router.include_router(mobile_compat.router)
