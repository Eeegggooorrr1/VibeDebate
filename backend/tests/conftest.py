import os

import pytest
from alembic import command
from alembic.config import Config


@pytest.fixture(scope="module")
def migrate_test_database():
    original = os.environ.get("POSTGRES_DB")
    os.environ["POSTGRES_DB"] = "vibedebate_test"
    try:
        command.upgrade(Config("alembic.ini"), "head")
    finally:
        if original is None:
            os.environ.pop("POSTGRES_DB", None)
        else:
            os.environ["POSTGRES_DB"] = original
