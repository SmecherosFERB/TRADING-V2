import pytest

from app.config import set_overrides


@pytest.fixture(autouse=True)
def _reset_overrides():
    set_overrides({})
    yield
    set_overrides({})
