from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import BACKEND_DIR, get_settings

settings = get_settings()
database_url = settings.database_url
if database_url.startswith("sqlite:///./"):
    relative = database_url.removeprefix("sqlite:///./")
    database_url = f"sqlite:///{(BACKEND_DIR / relative).as_posix()}"
    Path(BACKEND_DIR / relative).parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(database_url, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
