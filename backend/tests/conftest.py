from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm.fake_provider import RegexExtractor
from app.main import create_app
from app.pipeline import Pipeline
from app.store import Store

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
TODAY = date(2026, 12, 1)


def sample(name: str) -> tuple[str, bytes]:
    path = next(SAMPLES.glob(f"{name}*.pdf"))
    return path.name, path.read_bytes()


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        database_path=str(tmp_path / "t.db"),
        upload_dir=str(tmp_path / "uploads"),
        llm_provider="fake",
        dry_run=True,
    )


@pytest.fixture
def pipeline(settings) -> Pipeline:
    return Pipeline(settings, Store(settings.database_path), RegexExtractor(), today=lambda: TODAY)


@pytest.fixture
def client(settings, pipeline) -> TestClient:
    return TestClient(create_app(settings, pipeline))
