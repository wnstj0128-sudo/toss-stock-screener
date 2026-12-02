from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.infrastructure.database import engine
from app.infrastructure.database.migrations import run_migrations
from app.infrastructure.database.session import SessionLocal
from shared.baseline import ensure_history_baseline
from shared.operational_bootstrap import ensure_always_on_paper_strategy
from workers.runtime import create_runtime_scheduler


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    run_migrations(engine)
    settings = get_settings()
    with SessionLocal() as db:
        ensure_history_baseline(db, settings.parsed_reset_at)
        if settings.enable_paper_worker:
            ensure_always_on_paper_strategy(db, settings.operational_database_path)
        db.commit()
    scheduler = create_runtime_scheduler(settings)
    if settings.auto_start_workers:
        scheduler.start()
    try:
        yield
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)


configure_logging()
app = FastAPI(title="Stock Screener API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
register_exception_handlers(app)
app.include_router(api_router)

WEB_DIR = Path(__file__).resolve().parents[1] / "web"
if WEB_DIR.exists():
    app.mount("/lab", StaticFiles(directory=WEB_DIR, html=True), name="lab-web")


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {"message": "Stock Screener API", "docs": "/docs"}
