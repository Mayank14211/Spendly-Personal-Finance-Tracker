import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

# Importing app creates and seeds the database, so point it at a
# temporary file first. This keeps the real spendly.db untouched.
import database.db as db

db.DB_PATH = Path(tempfile.mkdtemp()) / "import.db"

from app import app as flask_app


@pytest.fixture
def app(tmp_path, monkeypatch):
    """The Flask app with a fresh, empty database for each test."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()
    flask_app.config["TESTING"] = True
    return flask_app


@pytest.fixture
def client(app):
    return app.test_client()
