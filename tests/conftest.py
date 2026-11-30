from pathlib import Path

import pytest

from geoheat.config import Settings, load_settings


@pytest.fixture
def config_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "configs"


@pytest.fixture
def settings(config_dir: Path) -> Settings:
    return load_settings(config_dir)
