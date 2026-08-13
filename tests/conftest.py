from __future__ import annotations

import uuid
from collections.abc import Generator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session, sessionmaker

from techshorts.config import Settings
from techshorts.database import Base, create_database_engine


@pytest.fixture
def test_runtime_dir() -> Path:
    directory = (Path("data") / "test-runtime" / uuid.uuid4().hex).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    return directory


@pytest.fixture
def settings(test_runtime_dir: Path) -> Settings:
    root = Path(__file__).resolve().parents[1]
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{(test_runtime_dir / 'test.db').as_posix()}",
        data_dir=test_runtime_dir / "data",
        media_dir=test_runtime_dir / "media",
        export_dir=test_runtime_dir / "exports",
        remotion_public_dir=test_runtime_dir / "remotion-public",
        remotion_render_script=root / "video" / "render.mjs",
        style_bible_path=root / "STYLE BIBLE.txt",
        style_frame_path=root / "Style Frame.png",
        grid_plate_path=root / "Grid Plate.png",
        openai_api_key="test-openai-key",
        app_encryption_key=Fernet.generate_key().decode("ascii"),
    )


@pytest.fixture
def session_factory(settings: Settings) -> sessionmaker[Session]:
    settings.ensure_directories()
    engine = create_database_engine(settings)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    yield factory
    engine.dispose()


@pytest.fixture
def session(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    with session_factory() as database_session:
        yield database_session
