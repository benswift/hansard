"""A home folder for each test."""

from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings

from home import Home

settings.register_profile(
    "usual", max_examples=100, deadline=None, suppress_health_check=list(HealthCheck)
)
settings.register_profile("long", settings.get_profile("usual"), max_examples=5000)
settings.load_profile("usual")


@pytest.fixture
def home(tmp_path: Path) -> Home:
    return Home(tmp_path / "home")
