"""SQLAlchemy engine and session management supporting PostgreSQL and local SQLite."""

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import Settings, get_settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def build_engine(settings: Settings | None = None):
    cfg = settings or get_settings()
    url = cfg.database_url
    connect_args: dict = {}
    engine_kwargs: dict = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        # Ensure parent directory exists for SQLite file
        if ":///" in url and ":memory:" not in url:
            db_file = Path(url.split(":///", 1)[1])
            db_file.parent.mkdir(parents=True, exist_ok=True)
    else:
        engine_kwargs.update(
            pool_size=10,
            max_overflow=20,
            pool_recycle=300,
        )

    engine = create_engine(url, connect_args=connect_args, **engine_kwargs)

    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _enable_sqlite_fks(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.close()

    return engine


_engine = None
_SessionLocal = None


def get_engine():
    global _engine
    if _engine is None:
        _engine = build_engine()
    return _engine


def get_session_factory():
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=get_engine(), autoflush=False, autocommit=False, expire_on_commit=False)
    return _SessionLocal


def init_db_for_dev(engine=None) -> None:
    """Create tables automatically when running against local SQLite dev DB."""
    eng = engine or get_engine()
    if eng.dialect.name == "sqlite":
        Base.metadata.create_all(bind=eng)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a transactional database session."""
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()
