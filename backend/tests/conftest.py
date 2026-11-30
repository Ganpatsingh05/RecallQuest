import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

TEMP = TemporaryDirectory(prefix="recallquest-tests-")
os.environ["DATABASE_URL"] = os.getenv(
    "RECALLQUEST_TEST_DATABASE_URL", f"sqlite:///{Path(TEMP.name).as_posix()}/tests.db"
)


@pytest.fixture(scope="session", autouse=True)
def schema():
    from alembic import command
    from alembic.config import Config
    from recallquest.content import seed_catalog
    from recallquest.db import SessionLocal, engine

    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
    with SessionLocal() as db:
        seed_catalog(db)
    yield
    engine.dispose()
    TEMP.cleanup()
