"""Shared pytest fixtures using isolated temporary SQLite DB and local media directory."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import jwt
import pytest
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.db.models import ChannelProfile
from app.db.session import Base, build_engine, get_db
from app.main import create_app
from app.providers.gemini_llm import clear_model_cooldowns


@pytest.fixture(autouse=True)
def _clear_llm_cooldowns_between_tests():
    clear_model_cooldowns()
    yield
    clear_model_cooldowns()

OWNER_ID = UUID("11111111-1111-1111-1111-111111111111")
OTHER_USER_ID = UUID("22222222-2222-2222-2222-222222222222")
TEST_JWT_SECRET = "super-secret-test-jwt-signing-key-32bytes"


def make_jwt(user_id: UUID, secret: str = TEST_JWT_SECRET, expired: bool = False) -> str:
    now = datetime.now(timezone.utc)
    exp = now - timedelta(minutes=5) if expired else now + timedelta(hours=1)
    payload = {
        "sub": str(user_id),
        "email": "owner@ytbat.test",
        "exp": exp,
        "iat": now,
    }
    return jwt.encode(payload, secret, algorithm="HS256")


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test_ytbat.db"
    media_dir = tmp_path / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    return Settings(
        app_env="development",
        database_url=f"sqlite+pysqlite:///{db_file.as_posix()}",
        local_media_directory=str(media_dir),
        supabase_jwt_secret=TEST_JWT_SECRET,
        owner_user_id=str(OWNER_ID),
        dev_auth_bypass=False,
        allow_paid_api_calls=False,
        video_generation_enabled=False,
        image_generation_enabled=False,
        google_cloud_tts_enabled=False,
        token_encryption_key="",
    )


@pytest.fixture()
def db_session(test_settings: Settings, monkeypatch):
    monkeypatch.setenv("LOCAL_MEDIA_DIRECTORY", test_settings.local_media_directory)
    monkeypatch.setenv("DATABASE_URL", test_settings.database_url)
    get_settings.cache_clear()

    engine = build_engine(test_settings)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()
        get_settings.cache_clear()


@pytest.fixture()
def client(test_settings: Settings, db_session, monkeypatch) -> TestClient:
    app = create_app()

    def _override_db():
        yield db_session

    def _override_settings():
        return test_settings

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    return TestClient(app)


@pytest.fixture()
def owner_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt(OWNER_ID)}"}


@pytest.fixture()
def seeded_channel(db_session) -> ChannelProfile:
    ch = ChannelProfile(
        owner_user_id=OWNER_ID,
        channel_name="Engineering Frontiers",
        channel_handle="@EngFrontiers",
        niche="Infrastructure & physics explainers",
        target_audience="Curious engineers and science fans",
        editorial_direction="Primary-source verified explanations without hype.",
        require_storyboard_approval=False,
    )
    db_session.add(ch)
    db_session.commit()
    db_session.refresh(ch)
    return ch
