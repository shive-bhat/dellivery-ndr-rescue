import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from app import clock


@pytest.fixture(autouse=True)
def _unfreeze():
    yield
    clock.set_now(None)
