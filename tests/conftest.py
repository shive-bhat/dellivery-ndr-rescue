import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from app import clock


@pytest.fixture(autouse=True)
def _unfreeze():
    yield
    clock.set_now(None)


@pytest.fixture
def tmpdb(tmp_path, monkeypatch):
    """A fresh SQLite file per test."""
    from app import db

    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    db.reset_init_cache()
    yield db
    db.reset_init_cache()
